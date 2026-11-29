# OpenColorophone

**OpenColorophone** is an open-source, low-cost sensory substitution device that translates real-time visual color information from a USB camera into sound. 

Inspired by the [Colorophone sensory substitution device (version 1.0) developed by Dominik Osiński and Dag Roar Hjelme](https://www.researchgate.net/publication/326269764_A_Sensory_Substitution_Device_Inspired_by_the_Human_Visual_System) [1], this project is specifically engineered and optimized to run smoothly on ultra-low-budget hardware — including the original **Raspberry Pi 1** (single-core ARMv6, 512 MB RAM) — without overheating or audio dropouts.

![View](Pictures/P1.jpg)

---

## Motivation 

**OpenColorophone** is primarily intended for blind people, as well as for certain groups of visually impaired individuals such as people with severe color vision deficiencies (e.g., achromatopsia or color blindness).

Worldwide, the number of blind people increased from 33.4 million in 2000 to 43.3 million in 2020 [2]. 

Color vision provides organisms with important sensory information about the environment that increases their chances of survival, by supporting object identification and enhancing the ability for object-ground segmentation [3]. Color information is a critical factor for attracting visual attention [4].

A blind person can haptically access information about the shape or distance to the object. However, there is no natural way to access color information via other sensory modalities [3].

As noted by prominent sensory substitution researcher **Giles Hamilton-Fletcher** (together with **Jamie Ward**), devices that encode even a single point of color can aid in recognizing familiar objects (such as a yellow banana) or facilitate communication with sighted people regarding clothing [5].

---

## License

![GNU GPL V3 logo](Pictures/GPLv3.png)

This project is licensed under the **GNU General Public License v3.0 (GPL-3.0)** — see the [LICENSE](LICENSE) file for details.

---

## How It Works (Sonification Algorithm)

The device captures a live video stream, extracts a central `10×10` pixel Region of Interest (ROI), computes its average RGB color, and synthesizes a continuous audio stream in real time:

1. **White Component Extraction:** The minimum value among the R, G, and B channels (`min(R, G, B)`) is extracted as the **white (achromatic) component** and mapped to the amplitude of **white noise**.
2. **Noise Floor Filtering:** Subtracting the white component leaves pure chromatic values, which are passed through a noise floor threshold (`VIDEO_NF_THR`) to eliminate camera sensor jitter in dark environments.
3. **Harmonic Sine Wave Synthesis:** The remaining Red, Green, and Blue intensities modulate the amplitudes of three octave-related sine waves:
   * **Red:** `260 Hz`
   * **Green:** `520 Hz`
   * **Blue:** `1040 Hz`
4. **Low-Latency Audio Pipeline:** Pre-computed NumPy wave tables and a Linux pipe buffer shrunk to `4096 bytes` via `fcntl` allow native `aplay` output with minimal latency (~90–120 ms) and near-zero CPU overhead.

*Note: Osiński and Hjelme used 1600 Hz, 550 Hz and 150 Hz for respectively coding red, green and blue color components [1].*

---

## Hardware Architecture

The entire device can be assembled from off-the-shelf components without custom PCBs or soldering:

* **Single-Board Computer:** Raspberry Pi 1 Model B / B+ (also fully compatible with Raspberry Pi 2, 3, 4, 5, and Zero 2 W)
* **Camera:** Standard USB Webcam (UVC / V4L2 compatible, MJPG support recommended)
* **Audio Output:** Wired headphones or speaker via the 3.5 mm TRS audio jack
* **Power Supply:** Portable USB Power Bank (e.g., 2000 mAh provides ~1.5–2 hours of continuous operation)

### Structural diagram

GOST 2.702-2011 Structural diagram

![GOST 2.702-2011 Structural diagram](Pictures/StrDiagram.png)

---

## Software Architecture & Data Flow

The application is written in Python using a multi-threaded Producer–Consumer architecture:
* **Thread 1 (`camera_processing`):** Captures `320×240` MJPG frames via V4L2, calculates the ROI average RGB tuple, and updates the shared buffer.
* **Thread-Safe Buffer (`ColorPipeline`):** Synchronizes access to the latest RGB tuple using `threading.Lock()`.
* **Thread 2 (`play_sound` & `cph_alg_fast`):** Synthesizes `int16` PCM audio chunks (`22100 Hz`, `CHUNK = 1020`, aligned to integer wave periods to prevent phase-discontinuity clicks) and pipes them directly to `aplay`.

Data flow diagram (GOST 19.701-90 / ISO 5807)
![GOST 19.701-90 Software data flow diagram](Pictures/DFD.png)


---

## Installation & Setup (Raspberry Pi OS)

### 1. Install System Dependencies
On ARMv6 (Raspberry Pi 1), compiling OpenCV via `pip` takes hours and runs out of RAM. Install pre-built system packages via `apt` instead:

```bash
sudo apt update
sudo apt install -y python3-opencv python3-numpy alsa-utils
```

### 2. Clone the Repository & Create a Virtual Environment
Create a virtual environment with `--system-site-packages` so it can access the system-installed `cv2` and `numpy`:

```bash
git clone https://github.com/CodeDesign2763/OpenColorophone
cd OpenColorophone
python3 -m venv --system-site-packages OpenColorophone
source OpenColorophone/bin/activate
```

### 3. Verify Your Audio Device
Check your ALSA playback device number:

```bash
aplay -l
```

By default, the script outputs to `plughw:0,0` (the 3.5 mm headphone jack on Raspberry Pi 1). If your audio output has a different card/device index (common on Raspberry Pi 4/5 or USB sound cards), update the `aplay` command in `OpenColorophone.py`.

### 4. Run Manually
```bash
python3 OpenColorophone.py
```

*(Optional)* To run with a visual debug window on a desktop environment, set `F_ENABLE_DEB_VIS = 1` in `OpenColorophone.py` and install `pygame` (`sudo apt install -y python3-pygame`).

---

## Autonomous Operation (Headless & Power-Cut Safe)

To use OpenColorophone as a standalone wearable device powered by a power bank:

### 1. Enable Autostart via `systemd`
Create a service file `/etc/systemd/system/colorophone.service`:

```ini
[Unit]
Description=OpenColorophone Sensory Substitution Service
After=sound.target multi-user.target

[Service]
Type=simple
User=pi
SupplementaryGroups=audio video
WorkingDirectory=/home/pi/OpenColorophone
ExecStart=/home/pi/OpenColorophone/OpenColorophone/bin/python3 /home/pi/OpenColorophone/OpenColorophone.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

*(Replace `pi` and paths with your actual username and directory).*

Enable and start the service:

```bash
sudo systemctl daemon-reload
sudo systemctl enable colorophone.service
sudo systemctl start colorophone.service
```

### 2. Protect the SD Card with Overlay File System
Because portable devices are turned off by unplugging the power bank, enable a read-only root filesystem to prevent SD card corruption:

1. Run `sudo raspi-config`.
2. Navigate to **Performance Options → Overlay File System**.
3. Select **Yes** to enable the overlay filesystem and **Yes** to write-protect the boot partition.
4. Reboot the Raspberry Pi (`sudo reboot`).

*(Note: Temporarily disable the Overlay File System in `raspi-config` whenever you need to modify the code or system settings).*

---

## Roadmap & Future Improvements

- [ ] **Non-harmonic frequency profile:** Optional preset matching Osiński's original RGBW frequencies (`150 Hz` Blue, `550 Hz` Green, `1600 Hz` Red) to reduce octave masking.
- [ ] **Implementation of Stevens' power law**
- [ ] **Distance Sonification:** Integration of an ultrasonic (`US-100` / `HC-SR04`) or ToF (`VL53L0X`) distance sensor to modulate pulse rate based on object proximity.
- [ ] **Spatial Stereo Mode:** Horizontal scanning mapped to left/right stereo channels for peripheral obstacle awareness.


---

## Demo

### First outdoor test

First outdoor test of the OpenColorophone.

Frequencies: red - 260 hz, green - 520 hz, blue - 1040 hz. 

Camera noise-filtering threshold - 20.

Sound output: Sony SRS-XB01 speaker.

Sound was recorded on a phone using its built-in microphone.

[![Outdoor test #1 preview](Pictures/Preview1.jpg)](https://www.youtube.com/watch?v=4Qcbo6hQEsU)

Click the preview image above to watch the video on YouTube.

---

## References

1. Osinski, Dominik & Hjelme, Dag. (2018). A Sensory Substitution Device Inspired by the Human Visual System. 10.1109/HSI.2018.8431078. 
2. Ying, Gui-Shuang. "The global burden of blindness and visual impairment: progress and challenges." Ophthalmic Epidemiology 33.1 (2026): iii-v.
3. Osiński D, Łukowska M, Hjelme DR, Wierzchoń M. Colorophone 2.0: A Wearable Color Sonification Device Generating Live Stereo-Soundscapes—Design, Implementation, and Usability Audit. Sensors. 2021; 21(21):7351. https://doi.org/10.3390/s21217351
4. Ancuti, Codruta Orniana, Cosmin Ancuti, and Philippe Bekaert. "ColEnViSon: Color Enhanced Visual Sonifier-A Polyphonic Audio Texture and Salient Scene Analysis." International Conference on Computer Vision Theory and Applications. Vol. 1. SCITEPRESS, 2009.
5. Hamilton-Fletcher G, Ward J. Representing colour through hearing and touch in sensory substitution devices. Multisens Res. 2013;26(6):503-32. doi: 10.1163/22134808-00002434. PMID: 24800410.


