# mouse_wayland_module.py
# ==============================================================================
# Wayland Virtual Mouse Injector (uinput/evdev)
# Bypasses Wayland security restrictions by creating a virtual hardware mouse
# at the Kernel level. Injects coordinates and reads Audio/Facial triggers.
# ==============================================================================

import time
from evdev import UInput, ecodes as e, AbsInfo

def mouse_wayland_worker(shared_data, screen_width=1920, screen_height=1080):
    # Define capabilities of our Virtual Mouse (Buttons + Absolute Coordinates)
    cap = {
        e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE],
        e.EV_ABS: [
            (e.ABS_X, AbsInfo(value=0, min=0, max=screen_width, fuzz=0, flat=0, resolution=0)),
            (e.ABS_Y, AbsInfo(value=0, min=0, max=screen_height, fuzz=0, flat=0, resolution=0))
        ],
        e.EV_REL: [e.REL_WHEEL]
    }

    try:
        ui = UInput(cap, name='HandsFree Virtual Mouse')
    except Exception:
        print("[ERROR] uinput permissions denied. Run with sudo or 'chmod 0666 /dev/uinput'.")
        return

    last_x, last_y = -1, -1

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
        # Important: Wayland requires a ~20ms delay between PRESS and RELEASE
        if click_id == 1:
            ui.write(e.EV_KEY, e.BTN_LEFT, 1)
            ui.write(e.EV_KEY, e.BTN_TOUCH, 1) # Fallback Touch
            ui.syn()
            time.sleep(0.05) # hold click
            ui.write(e.EV_KEY, e.BTN_LEFT, 0)
            ui.write(e.EV_KEY, e.BTN_TOUCH, 0)
            ui.syn()
        elif click_id == 2:
            ui.write(e.EV_KEY, e.BTN_RIGHT, 1)
            ui.write(e.EV_KEY, e.BTN_TOUCH, 1)
            ui.syn()
            time.sleep(0.05)
            ui.write(e.EV_KEY, e.BTN_RIGHT, 0)
            ui.write(e.EV_KEY, e.BTN_TOUCH, 0)
            ui.syn()
        elif click_id == 3:
            ui.write(e.EV_KEY, e.BTN_MIDDLE, 1)
            ui.syn()
            time.sleep(0.05)
            ui.write(e.EV_KEY, e.BTN_MIDDLE, 0)
            ui.syn()

        time.sleep(0.01) # Avoid hogging the CPU core