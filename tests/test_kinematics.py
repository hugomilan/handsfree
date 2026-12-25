# ==============================================================================
# Test: kinematics_module.py  (One Euro filter + head-to-velocity curve)
# ==============================================================================

import math

import pytest

from kinematics_module import (
    OneEuroFilter,
    normalize_pitch,
    head_to_velocity,
)


def test_normalize_pitch_returns_mid_range():
    """normalize_pitch folds angles just past the poles back into (-90, 90]."""
    for raw in [0.0, 45.0, -45.0, 120.0, -120.0, 179.0, 90.0, 91.0, -91.0]:
        folded = normalize_pitch(raw)
        assert -90.0 < folded <= 90.0, f"{raw} -> {folded}"


def test_normalize_pitch_positive_flip():
    assert normalize_pitch(100.0) == pytest.approx(-80.0)


def test_normalize_pitch_negative_flip():
    assert normalize_pitch(-100.0) == pytest.approx(80.0)


def test_one_europe_first_call_is_passthrough():
    """The first sample seeds the filter and returns the raw value."""
    f = OneEuroFilter()
    out = f(12.0, t=1.0)
    assert out == 12.0


def test_one_europe_damps_step_change():
    """A sudden jump is smoothed, not passed through verbatim."""
    f = OneEuroFilter(mincutoff=0.5, beta=0.1, dcutoff=0.5)
    f(0.0, t=0.0)   # seed
    out = f(100.0, t=0.1)
    # Smoothing factor a in (0, 1) -> output strictly between prev and sample.
    assert 0.0 < out < 100.0


def test_one_europe_stable_when_constant():
    """A constant input converges toward that value."""
    f = OneEuroFilter(mincutoff=0.5, beta=0.1, dcutoff=0.5)
    f(5.0, t=0.0)
    last = 5.0
    for i in range(1, 21):
        last = f(5.0, t=i * 0.01)
    assert last == pytest.approx(5.0, abs=0.01)


def test_head_to_velocity_deadzone_is_zero():
    """Inside the deadzone, no movement is produced."""
    v_x, v_y = head_to_velocity(delta_yaw=2.0, delta_pitch=1.0)
    assert v_x == 0.0
    assert v_y == 0.0


def test_head_to_velocity_sign():
    """Positive yaw moves cursor one way, negative the other."""
    vx_pos, _ = head_to_velocity(delta_yaw=30.0, delta_pitch=0.0)
    vx_neg, _ = head_to_velocity(delta_yaw=-30.0, delta_pitch=0.0)
    assert vx_pos > 0.0 > vx_neg


def test_head_to_velocity_is_asymmetric_x_y():
    """X and Y use independent, possibly different parameters."""
    # Use a tiny custom config to control the curve deterministically.
    class Cfg:
        DEADBAND_YAW = 10.0
        DEADBAND_PITCH = 10.0
        SENSITIVITY_X = 1.0
        SLOPE_X = 1.0
        SENSITIVITY_Y = 1.0
        SLOPE_Y = 2.0

    vx, vy = head_to_velocity(delta_yaw=20.0, delta_pitch=20.0, cfg=Cfg)
    # X is linear (slope 1): (20-10)*1 = 10.
    assert vx == pytest.approx(10.0)
    # Y is quadratic (slope 2): (20-10)^2 = 100.
    assert vy == pytest.approx(100.0)


def test_head_to_velocity_accepts_default_config():
    """head_to_velocity() with cfg=None must use Config without raising."""
    vx, vy = head_to_velocity(delta_yaw=100.0, delta_pitch=50.0)
    # Should produce finite numbers with the project defaults.
    assert math.isfinite(vx) and math.isfinite(vy)
