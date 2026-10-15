# config.py
# ==============================================================================
# Global Configuration File
# Adjust these parameters to calibrate the system to your ergonomic needs.
# ==============================================================================

class Config:
    # initialization defaults
    DEFAULT_MOUSE_ACTIVE = False    # mouse starts on/off?
    DEFAULT_SOUND_CLICKS = False    # sound click on/off?
    DEFAULT_EYE_CLICKS = False       # eye clicks on/off?
    
    # --- CAMERA & VISION ---
    # The system will try to open cameras in this order. 
    # Example: [2, 0] prioritizes the Infrared (IR) camera (2), then fallbacks to RGB (0).
    # IR cameras are highly recommended as they are immune to room lighting changes.
    CAMERA_INDICES = [0, 2] # for my laptop, 0: RGB, 2: IR
    FPS_TARGET = 60
    
    # --- ONE EURO FILTER (Smoothness & Jitter Removal) ---
    # Mathematical filters to remove natural body tremors without adding latency.
    ONE_EURO_MIN_FREQ = 10.0     # Hz (Eliminates static jitter when head is still)
    ONE_EURO_BETA = 0.007        # Reduces lag during fast head movements
    
    # --- KINEMATICS & DEADZONE (Joystick Mode) ---
    # Deadzone is the "safe box" around the center where the mouse won't move.
    # It prevents unintended cursor drift from breathing or heartbeat.
    DEADBAND_YAW = 15.0          # Horizontal deadzone (degrees) - wider for comfort
    DEADBAND_PITCH = 5.0         # Vertical deadzone (degrees) - smaller for precision
    SENSITIVITY_X = 0.5          # Horizontal speed
    SLOPE_X = 1.2                # Horizontal mouse exponential acceleration
    SENSITIVITY_Y = 0.5          # Vertical speed
    SLOPE_Y = 1.2                # Vertical mouse exponential acceleration
    
    # --- FACIAL TRIGGERS (Blink & Mouth) ---
    BLINK_DIFF_THRESHOLD = 0.08
    MAR_THRESHOLD = 0.6          # Mouth Aspect Ratio (above this = mouth open)
    
    # --- AUDIO TRIGGERS (Pop & Hiss) ---
    # Designed to ignore steady background noise (like a PC cooler) using Dynamic Noise Floor.
    AUDIO_SAMPLE_RATE = 48000
    AUDIO_MIN_VOLUME = 0.10      # Minimum RMS volume to activate the trigger
    AUDIO_POP_MULTIPLIER = 3.5   # A "Pop" sound must be n times louder than the background noise
    AUDIO_HISS_ZCR = 0.35        # Zero-Crossing Rate threshold for high-frequency sounds ("Sssss")
    
    # --- DICTATION & LLM SETTINGS ---
    # Whisper Settings
    WHISPER_MODEL_SIZE = "large-v3-turbo"
    DICTATION_SAMPLE_RATE = 48000
    
    # LLM Refinement Settings
    # If False, does not run LLM (only whisper)
    USE_LLM_REFINEMENT = True           
    OLLAMA_URL = "http://localhost:11434/api/generate"
    OLLAMA_MODEL = "qwen2.5:14b-instruct-q3_K_M"
    OLLAMA_KEEP_ALIVE = "2h"