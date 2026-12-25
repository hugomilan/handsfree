# ==============================================================================
# Test: mouse_wayland_module.py  (capability layout + injection logic)
# ==============================================================================

import types

import pytest
from evdev import ecodes as e, AbsInfo

import mouse_wayland_module as mwm


def test_btn_touch_is_declared():
    """The core Wayland fix: BTN_TOUCH must be in the declared EV_KEY buttons
    so press/release events are not silently dropped."""
    cap = mwm.build_capabilities()
    buttons = cap[e.EV_KEY]
    assert e.BTN_TOUCH in buttons
    assert e.BTN_MOUSE in buttons
    for name in ("BTN_LEFT", "BTN_RIGHT", "BTN_MIDDLE"):
        assert getattr(e, name) in buttons


def test_capabilities_have_abs_and_wheel():
    cap = mwm.build_capabilities(1920, 1080)
    # Absolute axes present.
    abs_axes = {name for (name, _info) in cap[e.EV_ABS]}
    assert e.ABS_X in abs_axes
    assert e.ABS_Y in abs_axes
    # Wheel present.
    assert e.REL_WHEEL in cap[e.EV_REL]


def test_capabilities_respect_screen_size():
    cap = mwm.build_capabilities(3840, 2160)
    info_x = dict(cap[e.EV_ABS])[e.ABS_X]
    assert info_x.max == 3840
    assert info_x.min == 0
    info_y = dict(cap[e.EV_ABS])[e.ABS_Y]
    assert info_y.max == 2160


class MockUInput:
    """Records emitted events instead of opening /dev/uinput."""

    def __init__(self, *args, **kwargs):
        self.events = []
        self.set_props = []
        self.name = kwargs.get("name")

    def write(self, etype, code, value):
        self.events.append((etype, code, value))

    def syn(self):
        self.events.append(("SYN", 0, 0))

    def set_prop(self, prop, value):
        self.set_props.append((prop, value))

    def close(self):
        pass


def test_worker_injects_left_click():
    """A left click (id 1) must emit BTN_LEFT + BTN_TOUCH press, then release."""
    import threading as _threading
    import time as _time
    from config import Config
    from main import SharedData
    import multiprocessing as mp
    from audio_module import TRIGGER_POP_LEFT

    shared = mp.Value(SharedData)
    shared.is_running = True
    shared.is_paused = False
    shared.clicks_enabled = True
    shared.audio_trigger = TRIGGER_POP_LEFT  # == 1, left click
    shared.eye_clicks_enabled = False
    shared.ear_mar_trigger = 0
    shared.target_cursor_x = Config.DEFAULT_SCREEN_WIDTH
    shared.target_cursor_y = Config.DEFAULT_SCREEN_HEIGHT

    ui = MockUInput()
    mwm.UInput = lambda *a, **k: ui  # patch the module global

    t = _threading.Thread(
        target=mwm.mouse_wayland_worker,
        args=(shared, Config.DEFAULT_SCREEN_WIDTH, Config.DEFAULT_SCREEN_HEIGHT))
    t.start()
    _time.sleep(0.35)
    shared.is_running = False
    t.join(timeout=3)

    # Decode events into press/release pairs per button.
    btn_left = [ev[2] for ev in ui.events if ev[1] == e.BTN_LEFT]
    btn_touch = [ev[2] for ev in ui.events if ev[1] == e.BTN_TOUCH]
    # A left-click injection emits BTN_LEFT press/release AND BTN_TOUCH press.
    assert any(v == 1 for v in btn_left), "BTN_LEFT should have been pressed"
    assert any(v == 1 for v in btn_touch), "BTN_TOUCH should be pressed for Wayland"
