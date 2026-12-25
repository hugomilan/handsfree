# handsfree

[![DOI](https://zenodo.org/badge/github/1511697569.svg)](https://doi.org/10.5281/zenodo.25638788)

Hand-free accessibility suite for **Linux / Wayland**: control the desktop cursor,
clicks, and voice dictation using head pose, eye/mouth blinks, and click sounds
(**Pop** = left click, **Hiss** = right click) — no hands, no keyboard. Built for
people with LER/DORT (repetitive strain injury) to avoid strain on the hands,
wrists, and neck.




<div align="left">
  <picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/Linux-FCC624?style=for-the-badge&logo=linux&logoColor=black"><img alt="Linux" src="https://img.shields.io/badge/Linux-FCC624?style=for-the-badge&logo=linux&logoColor=black" width="104"></picture>
  <picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/Wayland-34568C?style=for-the-badge"><img alt="Wayland" src="https://img.shields.io/badge/Wayland-34568C?style=for-the-badge" width="87"></picture>
  <picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" width="108"></picture>
  <picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/Tested-29%20passing-3DDC84?style=for-the-badge"><img alt="29 passing" src="https://img.shields.io/badge/Tested-29%20passing-3DDC84?style=for-the-badge" width="126"></picture>
  <picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/License-CC%20BY%20SA%204.0-orange?style=for-the-badge"><img alt="CC BY-SA 4.0" src="https://img.shields.io/badge/License-CC%20BY%20SA%204.0-orange?style=for-the-badge" width="150"></picture>
</div>

---

## 1. What it does

| Input modality | Action |
|---|---|
| **Head pose** (yaw/pitch) | Move the cursor — independent, smooth X/Y |
| **Blink / mouth open** (eye tracking) | Left / Middle click |
| **"Pop" sound** (tongue click) | Left click |
| **"Hiss" sound** | Right click |
| Voice dictation (+ optional local LLM polish) | Types your text |

A dedicated **uinput** virtual mouse bypasses Wayland's pointer restrictions so
the injected cursor and clicks reach your applications. A small `accessibility.sh`
wrapper launches/stop the daemons and maps keyboard shortcuts to toggle modes.

### Safety by default
The system starts **paused** (mouse inactive). It also starts paused in the
middle of the screen — you are never moving a live cursor by accident. The head
cursor has a configurable **dead zone** around center so breathing or a resting
head doesn't drift the cursor.

---

## 2. Architecture

The suite is a set of **long-lived daemons** that communicate over a shared
`ctypes` memory block (`SharedData`).

```
                         ┌────────────────────────────────────────────┐
                         │                SharedData (IPC)              │
                         │  running / paused / triggers / cursor pos   │
                         └────────────────────────────────────────────┘
   ┌──────────┐     head      ┌──────────────┐     filtered      ┌──────────────────┐
   │  Camera  │──── pose ───▶ │  Vision      │───────────────▶   │  Kinematics      │
   │  (IR/RGB)│               │  (FaceLand-  │  (One-Euro filter │  (deadzone,      │
   │          │               │   marker)    │   + yaw/pitch     │   joystick      │
   │          │◀───────────── │              │                   │   curve)        │
   │          │  EAR/MAR      └──────────────┘                   └────────┬─────────┘
   │          │  blink / open                                     velocity→cursor (x,y)
   └──────────┘  / mouth                                              │
                                                                 ┌──▼──────────────────┐
   ┌──────────┐  pop/hiss   ┌───────────┐  trigger  ┌──────────────┤  Mouse injector  │
   │ Microphone│───────────▶│  Audio    │───────────▶│ (1/2/3)       │  uinput / evdev │
   │          │             │  (Pop/   │             │               │  (virtual mouse)│
   └──────────┘  click      │  Hiss)    │             └────────────────┴───────────────┘
                            └───────────┘                                              │
                                                                                         │
   ┌──────────────────────────┐                                                          │
   │  Voice dictation daemon  │  ── whisper (STT) + optional Ollama LLM ──▶ wl-copy/wtype
   │  (faster-whisper + LLM)  │         pastes text at cursor position
   └──────────────────────────┘
```

### Modules

| File | Responsibility |
|---|---|
| `config.py` | Global calibration (deadzones, sensitivity, thresholds, camera, dictation). **Edit this** to tune. |
| `main.py` | Orchestrator: `SharedData`, starts the four worker processes, manages trigger files & signals. |
| `vision_module.py` | Camera loop + MediaPipe FaceLandmarker: head pose, EAR (blink), MAR (mouth open). |
| `kinematics_module.py` | One-Euro jitter filter + non-linear joystick deadzone/sensitivity (head → cursor). |
| `mouse_wayland_module.py` | **uinput virtual mouse** — injects cursor moves and clicks. |
| `audio_module.py` | Pop / Hiss trigger detection (RMS + zero-crossing + adaptive noise floor). |
| `ditado_daemon.py` | Whisper STT + optional local Ollama LLM refinement; pastes text to the cursor. |
| `accessibility.sh` | Bash launcher/stopper + keyboard-shortcut wiring. |

---

## 3. Requirements (system level — install these first)

```bash
# Ubuntu / Debian
sudo apt-get install -y python3-dev python3-gi gir1.2-atspi-2.0 wayland-protocols
sudo apt-get install -y libgl1 libgl1-mesa-dri libegl1 mesa-utils

# For the virtual mouse (Wayland injection)
sudo modprobe uinput            # load the kernel module (may need to be persistent)
sudo chmod 0666 /dev/uinput     # permissive permissions for your user

# For VRAM to stay awake (so the LLM/Whisper don't cold-start)
sudo nvidia-smi -pm 1           # power management mode = constant
```

> **Why `uinput`?** The mouse injector creates a *virtual* keyboard/mouse device
> at the kernel level, which is the only way to drive input under Wayland's
> security model (a compositor won't let arbitrary apps synthesize input for
> other windows). It requires root/`/dev/uinput` access — hence the `chmod`
> and the fact that starting the system needs `sudo`.

---

## 4. Installation

```bash
cd handsfree
python3 -m venv handsfree_env
source handsfree_env/bin/activate
pip install -r requirements.txt
```

Then (re)generate a virtual environment config for the bash script if your
Python path differs — `accessibility.sh` assumes `handsfree_env/bin/python3`.

---

## 5. Usage

### Start everything (needs sudo — for the uinput device)

```bash
sudo ./accessibility.sh on
```

This starts the **dictation daemon** (Whisper + optional LLM) and the **mouse
tracking daemon** (the four worker processes). Both run as background daemons
managed via PID files in `/tmp`.

### Toggle modes with keyboard shortcuts

Assign these to your Wayland window-manager shortcuts:

```bash
# Without sudo (just sends a trigger file)
./accessibility.sh toggle-mouse      # start / stop head tracking
./accessibility.sh toggle-sound-click  # pop/hiss clicks
./accessibility.sh toggle-eye-click    # blink/open-mouth clicks
./accessibility.sh toggle-gaze         # enable/disable gaze assist (if you built it)
./accessibility.sh toggle-voice        # start/stop dictation recording
```

### Stop everything

```bash
sudo ./accessibility.sh off
```

### Live tests

```bash
handsfree_env/bin/python tests/probe_camera.py       # find a working camera index
handsfree_env/bin/python tests/test_audio.py         # calibrate pop/hiss triggers
handsfree_env/bin/python tests/test_kinematics.py    # visually verify head tracking
handsfree_env/bin/python tests/test_magnet.py        # read the UI tree (AT-SPI)
```

---

## 6. Tuning

Everything is in **`config.py`**. The most impactful knobs:

- `DEADBAND_YAW` / `DEADBAND_PITCH` — dead zone size (deg). Larger = less jitter
  but less control. Start wide and shrink.
- `SENSITIVITY_X` / `SENSITIVITY_Y` — cursor speed.
- `SLOPE_X` / `SLOPE_Y` — acceleration curve (1 = linear, >1 = exponential).
- `CAMERA_INDICES` — camera indices to try in order (IR first if available).
- `THRESHOLD` values — blink/mouth/pop/hiss sensitivities.
- `ENABLE_MAGNETIC_SNAP` — UI snapping (documented but currently not implemented).

> The config module exposes `Config.DEFAULT_SCREEN_WIDTH` /
> `DEFAULT_SCREEN_HEIGHT` as the cursor's bounds (defaults 1920×1080).

---

## 7. Testing

Unit tests cover the **pure logic** of the pipeline — no camera, microphone, or
accessibility bus required. A `conftest.py` stubs the Linux `gi` (AT-SPI) import
so tests run anywhere.

```bash
handsfree_env/bin/python -m pytest -q
```

| Test file | What it verifies |
|---|---|
| `tests/conftest.py` | Platform stubs + `SharedData`/mock-`UInput` helpers |
| `tests/test_config.py` | Config sanity (bounds, defaults) |
| `tests/test_audio.py` | Pop/Hiss trigger detection incl. cooldown |
| `tests/test_vision.py` | EAR (blink) & MAR (mouth) geometry |
| `tests/test_kinematics.py` | One-Euro filter + deadzone/velocity curve |
| `tests/test_mouse.py` | uinput capability layout (BTN_TOUCH declared) + click injection |

The injection test uses a mock `UInput` so it asserts the right `evdev` events
are emitted **without** opening `/dev/uinput`.

---

## 8. Security & safety notes

- **No secrets in code.** Dictation is local (Whisper + optional local Ollama).
  No telemetry. No credentials are handled by the mouse/kinematics modules.
- **Local only.** The only outbound path is optional Ollama refinement to a
  local endpoint (`http://localhost:11434`). Disable with
  `Config.USE_LLM_REFINEMENT = False`.
- **uinput = power.** The virtual mouse can inject input into other windows. The
  system defaults to *paused* and *centered* so it can't move the cursor by
  accident. Never toggle head tracking while pointing the mouse at something
  fragile.
- **IR camera recommended.** IR is immune to room lighting changes and works in
  the dark.
- **`chmod 0666 /dev/uinput`** and `sudo` are required by design — there is no
  way to inject kernel-level input without elevated privileges.

---

## 9. Project layout

```
handsfree/
├── accessibility.sh         # launcher / keyboard shortcuts / stop
├── config.py                # calibration (edit me)
├── main.py                  # orchestrator + IPC (SharedData)
├── ditado_daemon.py         # whisper STT + optional LLM
├── vision_module.py         # camera + face landmarks
├── kinematics_module.py     # head pose → cursor (One-Euro + deadzone)
├── mouse_wayland_module.py  # uinput virtual mouse
├── audio_module.py          # pop/hiss detection
├── requirements.txt
├── tests/                   # pytest suite + platform stubs
└── README.md
```

---

## 10. Known limitations & roadmap

- **Magnetic UI snapping** (`ENABLE_MAGNETIC_SNAP`) is not yet functional.
- **Gaze assist** (`toggle-gaze`) is a planned future feature.
- Performance depends on GPU VRAM headroom (Whisper/LLM) and camera quality.
- Under Wayland, the virtual mouse must have `/dev/uinput` accessible to the
  daemon process (hence the `sudo`/`chmod` requirement).

---

## License

Distributed under **Creative Commons Attribution – ShareAlike 4.0 (CC BY-SA 4.0)**.
You are free to copy, modify, and distribute the work, provided you give
appropriate credit and license any derivatives under the same terms. See
[`LICENSE`](LICENSE).

---

## Acknowledgments

Built on MediaPipe FaceLandmarker, OpenCV, faster-whisper, evdev/uinput, and the
GObject-Introspection (AT-SPI) accessibility stack.
