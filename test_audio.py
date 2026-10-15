# test_audio.py
import time
import numpy as np
import sounddevice as sd
from config import Config

def test_microphone():
    SAMPLE_RATE = 16000
    state = {"noise_floor": 0.01, "last_click": 0.0}

    print("\n[SMART AUDIO CALIBRATOR]")
    print("1. Stay silent so the system learns your background noise (e.g. PC fans).")
    print("2. Make a 'Pop/Tsk' sound to test LEFT CLICK.")
    print("3. Make a 'Sssss' sound to test RIGHT CLICK.\n")

    def audio_callback(indata, frames, time_info, status):
        rms = np.sqrt(np.mean(indata**2))
        zero_crossings = np.where(np.diff(np.signbit(indata.flatten())))[0]
        zcr = len(zero_crossings) / len(indata) if len(indata) > 0 else 0
        
        # Adaptive Background Noise Floor
        if rms < state["noise_floor"] * 2:
            state["noise_floor"] = 0.95 * state["noise_floor"] + 0.05 * rms

        current_time = time.time()
        
        if rms > Config.AUDIO_MIN_VOLUME and zcr > Config.AUDIO_HISS_ZCR:
            if (current_time - state["last_click"]) > 0.5:
                print(f"\n---> [ HISS DETECTED! ] ZCR: {zcr:.2f} (Right Click) <---")
                state["last_click"] = current_time
                
        elif rms > Config.AUDIO_MIN_VOLUME and rms > (state["noise_floor"] * Config.AUDIO_POP_MULTIPLIER):
            if (current_time - state["last_click"]) > 0.3:
                print(f"\n---> [ POP DETECTADO! ] Vol: {rms:.3f} (Left Click) <---")
                state["last_click"] = current_time
        else:
            bar_len = 40
            vol_visual = int((rms / 0.5) * bar_len)
            vol_visual = max(0, min(bar_len, vol_visual))
            barra = "|" * vol_visual + "-" * (bar_len - vol_visual)
            print(f"[{barra}] Floor: {state['noise_floor']:.3f} | ZCR: {zcr:.2f}", end='\r')

    try:
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, blocksize=512, callback=audio_callback):
            while True:
                time.sleep(0.1)
    except KeyboardInterrupt:
        print("\n[TEST] Complete.")

if __name__ == "__main__":
    test_microphone()