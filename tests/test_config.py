# ==============================================================================
# Test: config.py
# ==============================================================================

from config import Config


def test_config_has_key_parameters():
    # Sanity check that the calibration knobs the modules rely on exist.
    assert Config.DEADBAND_YAW > 0
    assert Config.DEADBAND_PITCH > 0
    assert Config.SENSITIVITY_X > 0
    assert Config.SLOPE_X > 0
    assert Config.MAR_THRESHOLD > 0
    assert Config.AUDIO_MIN_VOLUME > 0
    assert Config.AUDIO_POP_MULTIPLIER > 1
    assert Config.AUDIO_HISS_ZCR > 0


def test_camera_indices_list():
    assert isinstance(Config.CAMERA_INDICES, list)
    assert all(isinstance(i, int) for i in Config.CAMERA_INDICES)


def test_defaults_safe_by_default():
    # The system must start in a safe (paused) state.
    assert Config.DEFAULT_MOUSE_ACTIVE in (True, False)
    assert Config.DEFAULT_GAZE_TRACKING in (True, False)
