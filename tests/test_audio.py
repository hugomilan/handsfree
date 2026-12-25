# ==============================================================================
# Test: audio_module.py  (trigger detection)
# ==============================================================================

import numpy as np
import pytest

import audio_module
from audio_module import (
    TRIGGER_NONE,
    TRIGGER_POP_LEFT,
    TRIGGER_HISS_RIGHT,
    detect_trigger,
)


def test_no_triggers_in_silence():
    tr, nf, lc = detect_trigger(rms=0.001, zcr=0.0, noise_floor=0.01,
                                last_click=0.0, now=0.5)
    assert tr == TRIGGER_NONE


def test_pop_triggers_left_click():
    """Loud low-frequency spike above the noise floor -> left click."""
    tr, nf, lc = detect_trigger(rms=0.5, zcr=0.1, noise_floor=0.001,
                                last_click=0.0, now=1.0)
    assert tr == TRIGGER_POP_LEFT
    assert lc == 1.0  # last_click updated to now


def test_hiss_triggers_right_click():
    """Quiet-but-loud high-frequency signal (high ZCR) -> right click."""
    tr, nf, lc = detect_trigger(rms=0.15, zcr=0.6, noise_floor=0.01,
                                last_click=0.0, now=1.0)
    assert tr == TRIGGER_HISS_RIGHT


def test_repeat_click_within_gap_is_ignored():
    """Second pop within the cooldown period is suppressed."""
    first, nf, lc = detect_trigger(rms=0.5, zcr=0.1, noise_floor=0.001,
                                 last_click=0.0, now=1.0)
    assert first == TRIGGER_POP_LEFT
    # Same loud pop 0.1s later (< min_pop_gap of 0.3), feeding back `lc`
    # (the last_click recorded by the first call) -> suppressed.
    second, nf2, lc2 = detect_trigger(rms=0.5, zcr=0.1, noise_floor=nf,
                                      last_click=lc, now=1.1)
    assert second == TRIGGER_NONE
    assert lc2 == 1.0  # last_click NOT re-updated


def test_noise_floor_adapts_in_quiet_regime():
    """The noise floor decays down when the signal is quiet."""
    tr, nf, _ = detect_trigger(rms=0.0005, zcr=0.0, noise_floor=0.5,
                               last_click=0.0, now=1.0)
    assert nf < 0.5  # decayed toward the quiet rms


def test_rms_between_min_volume_and_noise_is_ignored():
    """Signal louder than the absolute minimum but not above noise floor: no click."""
    # noise_floor high enough that pop_multiplier threshold isn't crossed.
    tr, _, _ = detect_trigger(rms=0.11, zcr=0.1, noise_floor=0.2,
                              last_click=0.0, now=1.0)
    assert tr == TRIGGER_NONE


def test_detects_match_config():
    """The pure function honors the project's config thresholds."""
    tr, _, _ = detect_trigger(rms=0.5, zcr=0.1, noise_floor=0.001,
                              last_click=0.0, now=1.0)
    # Using default config values, this should be a pop -> left click.
    assert tr == audio_module.TRIGGER_POP_LEFT
