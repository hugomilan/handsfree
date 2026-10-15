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
        
        # 3. Dynamic Noise Floor: Slowly adapts to continuous sounds (like AC or CPU fan)
        if rms < state["noise_floor"] * 2:
            state["noise_floor"] = 0.95 * state["noise_floor"] + 0.05 * rms

        current_time = time.time()
        
        # Logic 1: HISS (Sssss) -> Right Click
        if rms > Config.AUDIO_MIN_VOLUME and zcr > Config.AUDIO_HISS_ZCR:
            if (current_time - state["last_click"]) > 0.5:
                shared_data.audio_trigger = 2 # 2 = Right Click
                state["last_click"] = current_time
                print(f"[AUDIO] Hiss detected! ZCR: {zcr:.2f} -> RIGHT CLICK")
                
        # Logic 2 2: POP (Tongue Click) -> Left Click
        # Must be N times louder than the current ambient noise floor
        elif rms > Config.AUDIO_MIN_VOLUME and rms > (state["noise_floor"] * Config.AUDIO_POP_MULTIPLIER):
            if (current_time - state["last_click"]) > 0.3:
                shared_data.audio_trigger = 1 # 1 = Left Click
                state["last_click"] = current_time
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