# audio_module.py
# ==============================================================================
# Audio Module (Non-verbal Triggers)
# Detects "Pops" (Tongue clicks) and "Hisses" (Sssss) to emulate mouse clicks
# without straining facial muscles. Uses Dynamic Noise Floor to ignore PC fans.
# ==============================================================================

import time
import numpy as np
import sounddevice as sd
from config import Config

# Trigger ids shared with the vision and mouse modules.
TRIGGER_NONE = 0
TRIGGER_POP_LEFT = 1   # tongue click -> left click
TRIGGER_HISS_RIGHT = 2 # "sss"       -> right click

def detect_trigger(rms, zcr, noise_floor, last_click, now,
                   min_volume=Config.AUDIO_MIN_VOLUME,
                   hiss_zcr=Config.AUDIO_HISS_ZCR,
                   pop_multiplier=Config.AUDIO_POP_MULTIPLIER,
                   min_pop_gap=0.3,
                   min_hiss_gap=0.5,
                   noise_alpha=0.05):
    """Pure trigger detection for one audio frame.

    Returns ``(trigger_id, new_noise_floor, new_last_click)`` where
    ``trigger_id`` is one of ``TRIGGER_*``. Being a pure function lets the
    exact same logic be unit tested without a microphone.

    - A "Hiss" (high zero-crossing rate) acts as a right click.
    - A "Pop" (loud spike vs. the adaptive noise floor) acts as a left click.
    - The noise floor only adapts in the quiet regime so loud transient
      clicks don't corrupt the background model.
    """
    # Adaptive background-noise floor (quiet regime only).
    if rms < noise_floor * 2:
        noise_floor = (1 - noise_alpha) * noise_floor + noise_alpha * rms

    # Hiss (Right Click)
    if rms > min_volume and zcr > hiss_zcr:
        if now - last_click > min_hiss_gap:
            return TRIGGER_HISS_RIGHT, noise_floor, now
        return TRIGGER_NONE, noise_floor, last_click

    # Pop / tongue click (Left Click) — must exceed the noise floor by `pop_multiplier`.
    if rms > min_volume and rms > noise_floor * pop_multiplier:
        if now - last_click > min_pop_gap:
            return TRIGGER_POP_LEFT, noise_floor, now
        return TRIGGER_NONE, noise_floor, last_click

    return TRIGGER_NONE, noise_floor, last_click


def audio_worker(shared_data):
    SAMPLE_RATE = Config.AUDIO_SAMPLE_RATE
    state = {"noise_floor": 0.01, "last_click": 0.0}

    print("[AUDIO] Engine started. Learning background noise...")

    def audio_callback(indata, frames, time_info, status):
        # Do not process audio if mouse is paused or system is shutting down
        if shared_data.is_paused or not shared_data.is_running:
            return

        # 1. Calculate RMS (Volume)
        rms = np.sqrt(np.mean(indata**2))

        # 2. Calculate Zero-Crossing Rate (ZCR) - High ZCR means high frequency (Hiss)
        zero_crossings = np.where(np.diff(np.signbit(indata.flatten())))[0]
        zcr = len(zero_crossings) / len(indata) if len(indata) > 0 else 0

        # 3. Pure trigger detection (shared with tests)
        trigger_id, state["noise_floor"], state["last_click"] = detect_trigger(
            rms, zcr, state["noise_floor"], state["last_click"], time.time()
        )

        # 4. Feed a real trigger into the shared state for the mouse module
        if trigger_id == TRIGGER_HISS_RIGHT:
            shared_data.audio_trigger = TRIGGER_HISS_RIGHT
            print(f"[AUDIO] Hiss detected! ZCR: {zcr:.2f} -> RIGHT CLICK")
        elif trigger_id == TRIGGER_POP_LEFT:
            shared_data.audio_trigger = TRIGGER_POP_LEFT
            print(f"[AUDIO] Pop detected! Vol: {rms:.3f} -> LEFT CLICK")

    try:
        # Opens default Wayland/PipeWire microphone with ultra-low latency blocks
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, blocksize=1024, callback=audio_callback):
            while shared_data.is_running:
                time.sleep(0.1)
    except Exception as e:
        print(f"\n[AUDIO ERROR] Failed to access microphone: {e}")
        # Keep process alive to not crash IPC, even if mic fails
        while shared_data.is_running:
            time.sleep(1)