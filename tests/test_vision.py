# ==============================================================================
# Test: vision_module.py  (EAR/MAR helper geometry)
#
# FaceLandmarker yields 468 landmarks indexed by fixed integer position, so the
# tests build a full-length dummy list and overwrite only the indices each
# helper reads.
# ==============================================================================

import numpy as np
from vision_module import compute_ear, compute_mar

NUM_LM = 468


class _LM:
    """Minimal landmark with the ``x``/``y`` attrs the helpers read."""
    def __init__(self, x, y):
        self.x = x
        self.y = y

# Index groups used by the module.
LEFT_EYE = [33, 160, 158, 133, 153, 144]
RIGHT_EYE = [362, 385, 387, 263, 373, 380]


def _fake_landmarks(pairs):
    """Build a 468-element landmark list, setting only the (index, x, y) pairs."""
    stack = [_LM(0.0, 0.0) for _ in range(NUM_LM)]
    for idx, x, y in pairs:
        stack[idx] = _LM(x, y)
    return stack


def test_ear_closed_eye_is_zero():
    """Eyelids meeting -> vertical distance ~ 0 -> EAR ~ 0."""
    img_w = img_h = 100.0
    # Six points all on the same horizontal line (eyes fully closed).
    pts = [(20, 50) for _ in range(6)]
    pairs = [(i, x, y) for i, (x, y) in enumerate(pts)]
    stack = _fake_landmarks(pairs)
    ear = compute_ear(LEFT_EYE, stack, img_w, img_h)
    assert abs(ear) < 1e-6


def test_ear_open_eye_is_positive():
    """An open eye yields a strictly positive EAR."""
    img_w = img_h = 100.0
    pts = [
        (10, 45),  # 0
        (20, 40),  # 1
        (30, 45),  # 2
        (20, 55),  # 3
        (10, 60),  # 4
        (20, 55),  # 5
    ]
    pairs = [(idx, x, y) for idx, (x, y) in zip(LEFT_EYE, pts)]
    stack = _fake_landmarks(pairs)
    ear = compute_ear(LEFT_EYE, stack, img_w, img_h)
    assert ear > 0


def test_ear_division_by_zero_returns_zero():
    """Horizontal distance of 0 must not raise ZeroDivisionError."""
    img_w = img_h = 100.0
    # All six points share the same horizontal span -> horizontal dist == 0.
    pts = [(20, 50) for _ in range(6)]
    pairs = [(i, x, y) for i, (x, y) in enumerate(pts)]
    stack = _fake_landmarks(pairs)
    ear = compute_ear(LEFT_EYE, stack, img_w, img_h)
    assert ear == 0


def _mar_stack(x13, y13, x14, y14, x78, y78, x308, y308):
    return _fake_landmarks([
        (13, x13, y13),
        (14, x14, y14),
        (78, x78, y78),
        (308, x308, y308),
    ])


def test_mar_open_mouth_is_larger_than_closed():
    """A vertically wider mouth gives a larger MAR."""
    img_w = img_h = 100.0
    mar_closed = compute_mar(
        _mar_stack(40, 70, 40, 72, 30, 71, 50, 71), img_w, img_h)
    mar_open = compute_mar(
        _mar_stack(40, 60, 40, 80, 30, 70, 50, 70), img_w, img_h)
    assert mar_open > mar_closed


def test_mar_division_by_zero_returns_zero():
    """When left/right lips coincide the horizontal distance is 0 -> MAR 0."""
    img_w = img_h = 100.0
    # x78 == x308 makes the mouth horizontal distance zero.
    mar = compute_mar(
        _mar_stack(40, 60, 40, 80, 45, 70, 45, 70), img_w, img_h)
    assert mar == 0
