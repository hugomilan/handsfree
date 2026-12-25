# mouse_wayland_module.py
# ==============================================================================
# Wayland Virtual Mouse Injector (uinput/evdev)
# Bypasses Wayland security restrictions by creating a virtual hardware mouse
# at the Kernel level. Injects coordinates and reads Audio/Facial triggers.
#
# IMPORTANT: the virtual mouse MUST be registered as an "independent pointer"
# (evdev.KEY) or Wayland's server-side layout will swallow the pointer and
# clicks won't reach applications. BTN_TOUCH + BTN_MOUSE emulate a physical
# trackpad so the compositor treats every event as a legitimate user input.
# Without BTN_TOUCH in the declared capabilities, press/release events are
# silently dropped and the hands-free clicks appear to "not work".
# ==============================================================================

import time
import threading
from evdev import UInput, ecodes as e, AbsInfo

# Buttons this virtual device exposes. BTN_TOUCH + BTN_MOUSE are required for
# reliable injection under Wayland (see the header note above).
MOUSE_BUTTONS = [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE, e.BTN_TOUCH, e.BTN_MOUSE]

def build_capabilities(screen_width=1920, screen_height=1080):
    """Return the uinput capability dictionary for the virtual mouse.

    Separated from the worker so tests can verify the device layout
    (in particular that BTN_TOUCH is declared) without opening a real
    /dev/uinput device.
    """
    return {
        e.EV_KEY: list(MOUSE_BUTTONS),
        e.EV_ABS: [
            (e.ABS_X, AbsInfo(value=0, min=0, max=screen_width, fuzz=0, flat=0, resolution=0)),
            (e.ABS_Y, AbsInfo(value=0, min=0, max=screen_height, fuzz=0, flat=0, resolution=0)),
            (e.ABS_MT_POSITION_X, AbsInfo(value=0, min=0, max=screen_width, fuzz=0, flat=0, resolution=0)),
            (e.ABS_MT_POSITION_Y, AbsInfo(value=0, min=0, max=screen_height, fuzz=0, flat=0, resolution=0)),
        ],
        e.EV_REL: [e.REL_WHEEL, e.REL_WHEEL_HI_RES]
    }

def mouse_wayland_worker(shared_data, screen_width=1920, screen_height=1080):
    # Define capabilities of our Virtual Mouse (Buttons + Absolute Coordinates)
    cap = build_capabilities(screen_width, screen_height)

    try:
        ui = UInput(cap, name='HandsFree Virtual Mouse')
    except Exception:
        print("[ERROR] uinput permissions denied. Run with sudo or 'chmod 0666 /dev/uinput'.")
        return

    # Mark this device as an "independent pointer" so Wayland's server-side
    # layout routes the events to the application under the pointer instead of
    # treating them as an unhandled external device. Without this the virtual
    # cursor and clicks are swallowed by the compositor.
    try:
        ui.set_prop(e.EV_PROP_POINTER, 1)
        ui.set_prop(e.EV_PROP_INTEGRATED, 1)
    except Exception:
        pass  # Not all kernels expose pointer-property ioctls; safe to ignore.

    last_x, last_y = -1, -1

    def _press(button, extra_buttons):
        """Press a button + BTN_TOUCH, then release it after a short hold."""
        ui.write(e.EV_KEY, button, 1)
        for b in extra_buttons:
            ui.write(e.EV_KEY, b, 1)
        ui.syn()
        time.sleep(0.05)  # hold the click (Wayland needs press/release apart)
        ui.write(e.EV_KEY, button, 0)
        for b in extra_buttons:
            ui.write(e.EV_KEY, b, 0)
        ui.syn()

    # Left / Right / Middle click -> (1, 2, 3)
    BUTTON_FOR_ID = {
        1: (e.BTN_LEFT, [e.BTN_TOUCH, e.BTN_MOUSE]),
        2: (e.BTN_RIGHT, [e.BTN_TOUCH, e.BTN_MOUSE]),
        3: (e.BTN_MIDDLE, [e.BTN_TOUCH, e.BTN_MOUSE]),
    }

    while shared_data.is_running:
        if shared_data.is_paused:
            time.sleep(0.05)
            continue

        # 1. Update Cursor Position
        tx, ty = int(shared_data.target_cursor_x), int(shared_data.target_cursor_y)
        if tx != last_x or ty != last_y:
            ui.write(e.EV_ABS, e.ABS_X, tx)
            ui.write(e.EV_ABS, e.ABS_Y, ty)
            ui.syn()
            last_x, last_y = tx, ty

        # 2. Read Triggers (Audio has priority over Facial for speed)
        click_id = 0
        if shared_data.clicks_enabled and shared_data.audio_trigger != 0:
            click_id = shared_data.audio_trigger
            shared_data.audio_trigger = 0
        elif shared_data.eye_clicks_enabled and shared_data.ear_mar_trigger != 0:
            click_id = shared_data.ear_mar_trigger
            shared_data.ear_mar_trigger = 0
        else:
            shared_data.audio_trigger = 0
            shared_data.ear_mar_trigger = 0

        # 3. Execute Wayland Clicks
        # Wayland requires a ~20ms delay between PRESS and RELEASE.
        if click_id in BUTTON_FOR_ID:
            button, extra = BUTTON_FOR_ID[click_id]
            _press(button, extra)
            if click_id == 1:
                print("[MOUSE] Left click injected")
            elif click_id == 2:
                print("[MOUSE] Right click injected")
            elif click_id == 3:
                print("[MOUSE] Middle click injected")

        time.sleep(0.01) # Avoid hogging the CPU core