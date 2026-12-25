# main.py
# ==============================================================================
# Main Orchestrator
# Manages Inter-Process Communication (IPC) and spawns daemon workers on 
# separate CPU cores to bypass the Python GIL and achieve <15ms latency.
# ==============================================================================

import time
import ctypes
import os
import signal
import multiprocessing as mp
from config import Config
from vision_module import vision_worker
from kinematics_module import kinematics_worker
from mouse_wayland_module import mouse_wayland_worker
from audio_module import audio_worker

# ------------------------------------------------------------------------------
# IPC Memory Structure (Shared between CPU Cores in C format for speed)
# ------------------------------------------------------------------------------
class SharedData(ctypes.Structure):
    _fields_ = [
        ('is_running', ctypes.c_bool),         # Master kill switch
        ('is_paused', ctypes.c_bool),          # Toggle tracking state
        ('clicks_enabled', ctypes.c_bool),     # enable clicks
        ('sound_clicks_enabled', ctypes.c_bool), # enables sound clicks
        ('eye_clicks_enabled', ctypes.c_bool), # enables eyes clicks
        ('gaze_enabled', ctypes.c_bool),       # enables eye mouse movement
        ('raw_gaze_x', ctypes.c_double),       # Eye tracking prep (X)
        ('raw_gaze_y', ctypes.c_double),       # Eye tracking prep (Y)
        ('raw_head_pitch', ctypes.c_double),   # Raw Up/Down head angle
        ('raw_head_yaw', ctypes.c_double),     # Raw Left/Right head angle
        ('ear_mar_trigger', ctypes.c_int),     # Facial trigger ID
        ('audio_trigger', ctypes.c_int),       # Audio trigger ID
        ('target_cursor_x', ctypes.c_double),  # Final smoothed X position
        ('target_cursor_y', ctypes.c_double)   # Final smoothed Y position
    ]
_global_shared_data = None

def handle_shutdown(sig, frame):
    print("\n[SYSTEM] Shutdown signal received. Closing modules gracefully...")
    if _global_shared_data:
        _global_shared_data.is_running = False
        
def run_system():
    global _global_shared_data
    shared_data = mp.Value(SharedData)
    shared_data.is_running = True
    shared_data.is_paused = not Config.DEFAULT_MOUSE_ACTIVE # System starts paused by default for safety
    shared_data.sound_clicks_enabled = Config.DEFAULT_SOUND_CLICKS
    shared_data.eye_clicks_enabled = Config.DEFAULT_EYE_CLICKS
    shared_data.gaze_enabled = Config.DEFAULT_GAZE_TRACKING
    _global_shared_data = shared_data

    # intercepts signals
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    for tmp in ["/tmp/handsfree_trigger.txt", "/tmp/handsfree_click_trigger.txt",
                "/tmp/handsfree_sound_trigger.txt", "/tmp/handsfree_eye_trigger.txt",
                "/tmp/handsfree_gaze_trigger.txt"]:
        if os.path.exists(tmp): os.remove(tmp)

    # Create PID file for the bash script to manage this background daemon
    with open("/tmp/handsfree_mouse.pid", "w") as f:
        f.write(str(os.getpid()))

    # Initialize modules on separate CPU cores
    processes = [
        mp.Process(target=vision_worker, args=(shared_data,), name="Vision"),
        mp.Process(target=audio_worker, args=(shared_data,), name="Audio"),
        mp.Process(target=kinematics_worker, args=(shared_data,), name="Kinematics"),
        mp.Process(target=mouse_wayland_worker, args=(shared_data,), name="Mouse")
    ]

    for p in processes: p.start()
    return shared_data, processes

if __name__ == "__main__":
    print("\n[ HANDS-FREE SYSTEM STARTED IN BACKGROUND ]")
    try:
        shared_data, processes = run_system()
        last_trigger, last_eye_trigger, last_sound_trigger, last_gaze_trigger = "", "", "", ""
        
        # Main loop: Monitors the keyboard shortcut trigger file
        while shared_data.is_running:
            # checking shortcuts
            try:
                with open("/tmp/handsfree_trigger.txt", "r") as f:
                    trigger = f.read().strip()
                
                # If the file content changed (Keyboard shortcut was pressed)
                if trigger and trigger != last_trigger:
                    last_trigger = trigger
                    shared_data.is_paused = not shared_data.is_paused
                    print(f"[SYSTEM] Mouse tracking toggled: {'ACTIVE' if not shared_data.is_paused else 'PAUSED'}")
                    
            except FileNotFoundError:
                pass # File not created yet, everything is fine
                
            # checks shortcuts for on/off
            try:
                with open("/tmp/handsfree_sound_trigger.txt", "r") as f:
                    s_trig = f.read().strip()
                if s_trig and s_trig != last_sound_trigger:
                    last_sound_trigger = s_trig
                    shared_data.sound_clicks_enabled = not shared_data.sound_clicks_enabled
                    print(f"[SYSTEM] Sound clicks: {'ON' if shared_data.sound_clicks_enabled else 'OFF'}")
            except FileNotFoundError: pass

            # 3. Checks eye click
            try:
                with open("/tmp/handsfree_eye_trigger.txt", "r") as f:
                    e_trig = f.read().strip()
                if e_trig and e_trig != last_eye_trigger:
                    last_eye_trigger = e_trig
                    shared_data.eye_clicks_enabled = not shared_data.eye_clicks_enabled
                    print(f"[SYSTEM] Eye clicks: {'ON' if shared_data.eye_clicks_enabled else 'OFF'}")
            except FileNotFoundError: pass
            
            # Checks eye movements
            try:
                with open("/tmp/handsfree_gaze_trigger.txt", "r") as f:
                    g_trig = f.read().strip()
                if g_trig and g_trig != last_gaze_trigger:
                    last_gaze_trigger = g_trig
                    shared_data.gaze_enabled = not shared_data.gaze_enabled
                    print(f"[SYSTEM] Gaze tracking: {'ON' if shared_data.gaze_enabled else 'OFF'}")
            except FileNotFoundError: pass
            
            time.sleep(0.1) # Short sleep to prevent CPU hogging

    except KeyboardInterrupt:
        print("\n[SYSTEM] Releasing resources...")
        shared_data.is_running = False
        for p in processes:
            p.join(timeout=2.0)
            if p.is_alive(): p.terminate()
        for f in ["/tmp/handsfree_mouse.pid", "/tmp/handsfree_trigger.txt", "/tmp/handsfree_click_trigger.txt", "/tmp/handsfree_gaze_trigger.txt"]:
            if os.path.exists(f): os.remove(f)