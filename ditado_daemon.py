# ditado_daemon.py
# ==============================================================================
# Voice Dictation & LLM Refinement Daemon
# Uses faster-whisper (STT) and a local Ollama LLM to refine text.
# ==============================================================================

import os
import site
import ctypes

# 1. LOAD CUDA LIBRARIES (Must be at the top)
try:
    site_pkg = site.getsitepackages()[0]
    for folder in ["cublas", "cudnn"]:
        lib_dir = os.path.join(site_pkg, "nvidia", folder, "lib")
        if os.path.exists(lib_dir):
            for file in os.listdir(lib_dir):
                if ".so" in file:
                    try:
                        ctypes.CDLL(os.path.join(lib_dir, file), mode=ctypes.RTLD_GLOBAL)
                    except Exception:
                        pass
except Exception as e:
    print(f"CUDA Warning: {e}")
    
    
import time
import signal
import threading
import subprocess
import tempfile
import requests
import numpy as np
import sounddevice as sd
import scipy.io.wavfile as wav
from faster_whisper import WhisperModel
from config import Config

# CONFIGURATIONS
AUDIO_FILE = os.path.join(tempfile.gettempdir(), "dictation_temp.wav")
model = None
is_ready = False
is_recording = False
audio_data = []
stream = None

SYSTEM_PROMPT = """You are an expert assistant specialized in editing voice-dictated text.
Your task is to adjust the raw transcription:
1. Correct grammar, syntax, and punctuation errors.
2. Eliminate filler words and hesitation markers (e.g., 'né', 'tipo assim', 'éee', 'então', 'uhm').
3. Keep technical terms, variable names, and code syntax intact (R, Python, etc.).
4. Return ONLY the final corrected text. Do not add introductions, greetings, or explanations.
5. Maintain the original language of the text. Note that the text may contain words or phrases in Portuguese, English, or a mix of both. Preserve this seamlessly.
6. When there are words indicating punctuation (e.g., comma, parenthesis, colon, semicolon), replace the word with the actual punctuation mark.
7. If present, remove quotes (") from the very beginning and the very end of the text."""

def notify_user(title, message):
    try:
        # Urgency 'low' prevents focus stealing in Wayland
        subprocess.run(["notify-send", "-u", "low", "-t", "1500", title, message], check=False)
    except Exception:
        pass

def paste_text(text):
    try:
        # Short pause to ensure focus on the active window
        time.sleep(0.1)
        
        # Copy to Wayland clipboard
        process = subprocess.Popen(['wl-copy'], stdin=subprocess.PIPE)
        process.communicate(input=text.encode('utf-8'))
        time.sleep(0.05)
        
        # Simulate Ctrl+V via wtype
        subprocess.run(["wtype", "-M", "ctrl", "v", "-m", "ctrl"], check=True)
    except Exception:
        try:
            # X11 Fallback
            process = subprocess.Popen(['xclip', '-selection', 'clipboard'], stdin=subprocess.PIPE)
            process.communicate(input=text.encode('utf-8'))
            time.sleep(0.1)
            subprocess.run(["xdotool", "key", "--clearmodifiers", "ctrl+v"], check=True)
        except Exception as e:
            print(f"Error pasting text: {e}")

# --- TOGGLE RECORDING
def toggle_recording(signum, frame):
    global is_recording, audio_data, stream, is_ready
    if not is_ready:
        notify_user("⏳ Please Wait", "The AI models are still loading into the GPU...")
        return
        
    if not is_recording:
        is_recording = True
        audio_data = []
        notify_user("🎙️ Dictation Started", "Speak now...")
        
        def callback(indata, frames, time_info, status):
            if status: print(f"[AUDIO WARNING] {status}")
            if is_recording: audio_data.append(indata.copy())

        stream = sd.InputStream(samplerate=Config.DICTATION_SAMPLE_RATE, channels=1, callback=callback)
        stream.start()
    else:
        is_recording = False
        if stream:
            stream.stop()
            stream.close()
            stream = None
        
        audio_copy = list(audio_data)
        audio_data = []
        threading.Thread(target=process_audio, args=(audio_copy,)).start()


def graceful_shutdown(signum, frame):
    global model
    print("\n🛑 Shutting down dictation daemon and freeing VRAM...")
    try:
        del model
    except Exception:
        pass
    os._exit(0)

# Handle pkill (SIGTERM), Ctrl+C (SIGINT), and Toggle (SIGUSR1)
signal.signal(signal.SIGTERM, graceful_shutdown)
signal.signal(signal.SIGINT, graceful_shutdown)
signal.signal(signal.SIGUSR1, toggle_recording)


def process_audio(audio_chunks):
    try:
        if not audio_chunks:
            print("[ERROR] No audio captured. Mic might be locked.")
            notify_user("⚠️ Dictation Error", "No audio captured. Mic might be locked.")
            return

        full_audio = np.concatenate(audio_chunks, axis=0)
        wav.write(AUDIO_FILE, Config.DICTATION_SAMPLE_RATE, (full_audio * 32767).astype(np.int16))

        notify_user("🤖 Dictation", "Transcribing...")
        t0 = time.time()
    
        segments, _ = model.transcribe(
            AUDIO_FILE,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500, threshold=0.5),
            condition_on_previous_text=False
        )
        raw_text = " ".join([s.text for s in segments]).strip()
        print(f"⏱️ Whisper Transcription: {time.time() - t0:.2f}s")

        if os.path.exists(AUDIO_FILE):
            os.remove(AUDIO_FILE)

        if not raw_text:
            notify_user("⚠️ Dictation", "No text identified.")
            return

        # Refinement via Ollama
        if Config.USE_LLM_REFINEMENT:
            payload = {
                "model": Config.OLLAMA_MODEL,
                "prompt": f"{SYSTEM_PROMPT}\n\nDictated text:\n\"{raw_text}\"\n\nCorrected text:",
                "stream": False,
                "keep_alive": Config.OLLAMA_KEEP_ALIVE
            }

            try:
                t1 = time.time()
                response = requests.post(Config.OLLAMA_URL, json=payload, timeout=30)
                final_text = response.json().get("response", "").strip()
                print(f"⏱️ LLM Refinement: {time.time() - t1:.2f}s")
            except Exception as e:
                print(f"Ollama Warning (using raw text): {e}")
                final_text = raw_text
        else:
            final_text = raw_text
            
        # PASTE TEXT FIRST (in the window where the cursor is)
        paste_text(final_text)
    
        # NOTIFY AFTERWARDS (so it doesn't steal keyboard focus)
        notify_user("✨ Dictation Complete", "Text inserted!")

    except Exception as e:
        print(f"\n[CRITICAL ERROR IN DICTATION]: {e}")
        import traceback
        traceback.print_exc()
        notify_user("⚠️ Error in Dictation", "Verify log file!")


# --- INITIALIZATION & VRAM WARMUP ---
print("📌 Daemon active. Protected against shortcut signals.")
notify_user("🤖 Dictation", "Warming up models in VRAM...")

# 2. Load Whisper into GPU
print(f"🚀 [1/2] Loading WhisperModel ({Config.WHISPER_MODEL_SIZE}) into GPU VRAM...")
model = WhisperModel(Config.WHISPER_MODEL_SIZE, device="cuda", compute_type="float16")
print("✅ Whisper ready in VRAM!")

time.sleep(3)

# 2. Load and warm up Ollama (LLM) in GPU
if Config.USE_LLM_REFINEMENT:
    print(f"🧠 [2/2] Warming up LLM ({Config.OLLAMA_MODEL}) in Ollama VRAM...")
    try:
        response = requests.post(
            Config.OLLAMA_URL,
            json={"model": Config.OLLAMA_MODEL, "prompt": "ok", "keep_alive": Config.OLLAMA_KEEP_ALIVE},
            timeout=120
        )
        if response.status_code == 200:
            print("✅ LLM ready in VRAM!")
        else:
            print(f"❌ Erro in Ollama while warming: {response.text}")
            
    except Exception as e:
        print(f"⚠️ Ollama warmup warning: {e}")
else:
    print("🧠 [2/2] LLM Refinement is DISABLED in config. Skipping Ollama.")
    
is_ready = True
notify_user("✨ Dictation Ready", "Whisper and LLM warmed up! Ready for voice.")

while True:
    try:
        signal.pause()
    except AttributeError:
        time.sleep(1)