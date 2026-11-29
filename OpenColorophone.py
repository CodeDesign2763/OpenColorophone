#  Copyright 2026 Alexander Chernokrylov <CodeDesign2763@gmail.com>
# 
# This is a part of OpenColorophone.
# This program is free software: you can redistribute it and/or 
# modify it under the terms of the GNU General Public License as 
# published by the Free Software Foundation, either version 3 of the 
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License#
# along with this program.  
# If not, see <https://www.gnu.org/licenses/>.

from ctypes import CFUNCTYPE, c_char_p, c_int, cdll

# An empty stub function for intercepting ALSA errors
ERROR_HANDLER_FUNC = CFUNCTYPE(None, c_char_p, c_int, c_char_p, 
		c_int, c_char_p)

def py_error_handler(filename, line, function, err, fmt):
	# No output to the console
	pass 

c_error_handler = ERROR_HANDLER_FUNC(py_error_handler)

try:
	asound = cdll.LoadLibrary('libasound.so.2')
	asound.snd_lib_error_set_handler(c_error_handler)
except OSError:
	# In case its run on a system other than Linux
	pass 

# Constants for sound generation
FREQ_RED=260
FREQ_GREEN=FREQ_RED*2
FREQ_BLUE=FREQ_RED*4

SAMPLE_RATE = 22100
CHUNK = 1020

# Color indexes in the tuple
RED = 0
GREEN = 1
BLUE = 2

# Camera noise filtering threshold
VIDEO_NF_THR = 20

import numpy as np

# Precomputing sine arrays to accelerate calculations
# 
# 'float32' is explicitly specified because the Raspberry Pi 1
# has an old 32-bit processor, and it performs calculations
# twice as fast when using 32-bit numbers
t = np.arange(CHUNK)
SIN_RED = np.sin(2 * np.pi * t * FREQ_RED / SAMPLE_RATE).astype(np.float32)
SIN_GREEN = np.sin(2 * np.pi * t * FREQ_GREEN / SAMPLE_RATE).astype(np.float32)
SIN_BLUE = np.sin(2 * np.pi * t * FREQ_BLUE / SAMPLE_RATE).astype(np.float32)

import threading

import time

# Filtering camera noise
def video_nf(val):
	if val > VIDEO_NF_THR:
		res = val - VIDEO_NF_THR +1
	else:
		res = 0
	return res

# Generating a sample based on a color value tuple (RGB)
# An algorithm similar to the one used in the first Colorophone
def cph_alg_fast(color):
	# An algorithm similar to the one used in the first Colorophone
	white = min(color)
	color_new = (video_nf(color[RED] - white),\
			video_nf(color[GREEN] - white),\
			video_nf(color[BLUE] - white))
	white_vol = (white / 128.0) * 0.01
	vol_r, vol_g, vol_b = color_new[RED] / 1024.0,\
			color_new[GREEN] / 1024.0,\
			color_new[BLUE] / 1024.0

	# Vector addition in numpy runs 50 times faster
	# on a Raspberry Pi than a "while" loop
	noise = (np.random.uniform(-1.0, 1.0, CHUNK).astype(np.float32) 
		* white_vol)
	wave = ((SIN_RED * vol_r) + (SIN_GREEN * vol_g) 
			+ (SIN_BLUE * vol_b) + noise)
	# Raspberry Pi sound card handels int16
	# at the hardware level
	return (wave * 32767).clip(-32768, 32767).astype(np.int16).tobytes()

# Protection against reading color data 
# before it has been fully updated
class ColorPipeline:
	def __init__(self, initial_color):
		self.__lock = threading.Lock()
		self.__color = None
		self.set_color(initial_color)

	def get_color(self):
		self.__lock.acquire()
		latest_color = self.__color
		self.__lock.release()
		return latest_color

	def set_color(self, new_color):
		self.__lock.acquire()
		self.__color = new_color
		self.__lock.release()


# If the camera fails to work
# the red color will be sonificated
color_pipeline1 = ColorPipeline((127,0,0))

# Global sonification enablement flag
f_play = 1

import subprocess

# To reduce the buffer size to 4096 bytes
# in order to lower latency
import fcntl

# This is an fcntl() system call operation 
# in Linux that modifies the buffer size (capacity) 
# of a pipe or a named pipe (FIFO) 
# represented by the file descriptor fd
F_SETPIPE_SZ = 1031

# Audio device name
# For RPi1 - "plughw:0,0"
# On the Pi 4, the HDMI output often becomes
# the default (zero) device,
# while the 3.5 mm jack is assigned a number
# like 1.0 or 2.0.
# As for the Pi 5, it lacks a built-in
# 3.5 mm jack entirely—instead, it relies on USB sound cards.
AUDIO_DEVICE = 'plughw:0,0'

def play_sound():
	global f_play
	# Launching the system aplay: 16-bit (S16_LE), 
	# 22100 Hz, mono (-c 1)
	# 
	# aplay is a native ultra-light linux tool
	# that interacts directly with the sound card
	# driver, without using the PortAudio library
	process = subprocess.Popen(
		['aplay', '-q', '-D', AUDIO_DEVICE, 
			'-f', 'S16_LE', '-r', str(SAMPLE_RATE), 
			'-c', '1', '--buffer-time=100000'],	
		stdin=subprocess.PIPE,
		bufsize=0)
	# Reducing the pipe buffer from 64 KB to 4 KB 
	# (~92 ms instead of 1.5 seconds!)
	fcntl.fcntl(process.stdin, F_SETPIPE_SZ, 4096)

	try:
		while f_play == 1:
			color = color_pipeline1.get_color()
			output_sound_data = cph_alg_fast(color)
			process.stdin.write(output_sound_data)
	except BrokenPipeError:
		pass
	finally:
		process.stdin.close()
		process.wait()

# Global camera processing flag
f_camera = 1

# Half the side length of the sonification zone square
SONIF_R = 5

def camera_processing():
	global f_camera
	global f_play
	global f_deb_vis

	import cv2

	print("1. Opening the camera via V4L2...", flush=True)
	cap = cv2.VideoCapture(0, cv2.CAP_V4L2)
    	
	# We require the camera to output data
	# in a compressed MJPG-format
	# This is significantly less demanding for the RPi 1
	# USB bus
	cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
	cap.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
	cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 240)
	cap.set(cv2.CAP_PROP_FPS, 30)

	if not cap.isOpened():
		print("Error! Camera failed to open!", flush=True)
		# "sys.exit()" cannot be used there
		# In a background thread "sys.exit()" terminates
		# only that specific thread, not the entire program
		f_camera = 0
		f_play = 0
		f_deb_vis = 0
		return

	print("2. The camera has been opened successfully!\n" 
		+ "Attempting to read the first frame...", flush=True)
	printed_info = False

	while f_camera == 1:
		ret, frame = cap.read()
		if ret:
			h, w, _ = frame.shape
			if not printed_info:
				print("Success! Frames are coming "
					+ "through! Resolution:  (w, h) ", 
					w, h,
					flush=True)
				printed_info = True
			# Calculating the average color value 
			# of a square area with a side length of X 
			# at the center of the frame
			cy, cx = h // 2, w // 2
			region = frame[cy-SONIF_R:cy+SONIF_R, 
				cx-SONIF_R:cx+SONIF_R]
			avg_color = region.mean(axis=(0, 1)).astype(int)
			color_blue, color_green, color_red = avg_color

			color_pipeline1.set_color((color_red, 
				color_green, color_blue))
		else:
			print("Warning: ret=False", flush=True)
			time.sleep(0.1)

		time.sleep(0.03)

	cap.release()

# Visualization of color data from a video camera
# using "pygame" for debugging purposes

# Enable visualization
F_ENABLE_DEB_VIS = 0

# Global debug visualization flag
f_deb_vis=1

def debug_visualization():
	global f_deb_vis
	global f_camera
	global f_play
	
	import pygame
	pygame.init()
	screen=pygame.display.set_mode((0, 0), pygame.FULLSCREEN)

	font = pygame.font.Font(None, 36)
	while f_deb_vis==1:
		color = color_pipeline1.get_color()
		# Drawing a filled square:
		# (surface, color, (x, y, width, height))
		pygame.draw.rect(screen, color, (100, 100, 200, 200))

		text_surface = font.render(str(color), True, (255, 255, 255))

		pygame.draw.rect(screen, (0,0,0) , (400, 0, 500, 200))
		screen.blit(text_surface, (400, 50))

		# Refreshing the screen
		pygame.display.flip()

		for event in pygame.event.get():
			if event.type == pygame.KEYDOWN:
				keys = pygame.key.get_pressed()
				if keys[pygame.K_ESCAPE]:
					f_deb_vis=0
					f_camera=0
					f_play=0

	pygame.quit()


audio_thread = threading.Thread(target = play_sound, daemon=True)
video_thread = threading.Thread(target = camera_processing, daemon=True)

audio_thread.start()
video_thread.start()

if F_ENABLE_DEB_VIS==1:
	deb_vis_thread = threading.Thread(
		target = debug_visualization, 
		daemon = True)
	deb_vis_thread.start()

audio_thread.join()
video_thread.join()

if F_ENABLE_DEB_VIS==1:
	deb_vis_thread.join()

