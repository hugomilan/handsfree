#!/bin/bash

# ==============================================================================
# Hands-Free Accessibility Suite (Wayland Compatible)
# Description: Unified launcher for Head Tracking, Audio Clicks, and Dictation.
# ==============================================================================

REAL_USER="${SUDO_USER:-$USER}"
REAL_UID=$(id -u "$REAL_USER")
USER_HOME=$(getent passwd "$REAL_USER" | cut -d: -f6)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# UNIFIED Virtual Environment & Daemons
PYTHON_EXEC="$SCRIPT_DIR/handsfree_env/bin/python3"
DAEMON_MOUSE="$SCRIPT_DIR/main.py"
DAEMON_DICTATION="$SCRIPT_DIR/ditado_daemon.py"

# State & PID Files
PID_MOUSE="/tmp/handsfree_mouse.pid"
PID_DICTATION="/tmp/handsfree_dictation.pid"
TRIGGER_FILE="/tmp/handsfree_trigger.txt"
CLICK_TRIGGER_FILE="/tmp/handsfree_click_trigger.txt"
STATE_FILE="/tmp/handsfree.state"
LOG_FILE="$SCRIPT_DIR/handsfree_system.log"

# NVIDIA CUDA PATHS
SITE_PACKAGES="$SCRIPT_DIR/handsfree_env/lib/python3.12/site-packages"
export LD_LIBRARY_PATH="$SITE_PACKAGES/nvidia/cublas/lib:$SITE_PACKAGES/nvidia/cudnn/lib:$LD_LIBRARY_PATH"

# ==============================================================================
# SECTION A: TOGGLE COMMANDS (Triggered via Keyboard Shortcuts WITHOUT Sudo)
# ==============================================================================

# toggle handsfree mouse
if [ "$1" == "toggle-mouse" ]; then
    if [ -f "$PID_MOUSE" ]; then
        date +%s%N > "$TRIGGER_FILE"
        sleep 0.15 
        
        STATE=$(cut -d'|' -f1 "$STATE_FILE" 2>/dev/null)
        if [ "$STATE" == "ACTIVE" ]; then
            notify-send -u low "🟢 Hands-Free Mouse" "Tracking Activated"
        else
            notify-send -u low "🛑 Hands-Free Mouse" "Tracking Paused"
        fi
    else
        notify-send -u low "⚠️ Error" "Mouse daemon is not running."
    fi
    exit 0
fi

# --- 2. Toggle Sound Clicks ---
if [ "$1" == "toggle-sound-click" ]; then
    if [ -f "$PID_MOUSE" ]; then
        date +%s%N > "/tmp/handsfree_sound_trigger.txt"
        sleep 0.15 
        CLICK_STATE=$(cut -d'|' -f2 "$STATE_FILE" 2>/dev/null)
        if [ "$CLICK_STATE" == "ON" ]; then
            notify-send -u low "🔊 Sound Clicks" "ENABLED (Pop/Hiss active)"
        else
            notify-send -u low "🔇 Sound Clicks" "DISABLED"
        fi
    fi
    exit 0
fi

# --- 3. Toggle Eye Clicks ---
if [ "$1" == "toggle-eye-click" ]; then
    if [ -f "$PID_MOUSE" ]; then
        date +%s%N > "/tmp/handsfree_eye_trigger.txt"
        sleep 0.15 
        EYE_STATE=$(cut -d'|' -f3 "$STATE_FILE" 2>/dev/null)
        if [ "$EYE_STATE" == "ON" ]; then
            notify-send -u low "👁️ Eye Clicks" "ENABLED (Blink to click)"
        else
            notify-send -u low "🚫 Eye Clicks" "DISABLED"
        fi
    fi
    exit 0
fi

# 4. toggle voice dictation
if [ "$1" == "toggle-voice" ]; then
    if pgrep -u "$USER" -f "$DAEMON_DICTATION" > /dev/null; then
        pkill -u "$USER" -SIGUSR1 -f "$DAEMON_DICTATION"
    else
        notify-send -u low "⚠️ Error" "Dictation daemon is not running."
    fi
    exit 0
fi

# --- 5. Toggle Gaze Tracking ---
if [ "$1" == "toggle-gaze" ]; then
    if [ -f "$PID_MOUSE" ]; then
        date +%s%N > "/tmp/handsfree_gaze_trigger.txt"
        sleep 0.15 
        GAZE_STATE=$(cut -d'|' -f4 "$STATE_FILE" 2>/dev/null)
        if [ "$GAZE_STATE" == "ON" ]; then
            notify-send -u low "👀 Gaze Tracking" "ENABLED (Cursor will jump)"
        else
            notify-send -u low "🚫 Gaze Tracking" "DISABLED (Head only)"
        fi
    fi
    exit 0
fi

# ==============================================================================
# SECTION B: SERVICE MANAGEMENT (ON / OFF) - REQUIRES SUDO
# ==============================================================================
if [ "$EUID" -ne 0 ]; then
    echo "❌ Error: To turn the system on or off, please use sudo: sudo ./accessibility.sh <on|off>"
    exit 1
fi

notify_user() {
    sudo -u "$REAL_USER" \
        DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$REAL_UID/bus" \
        XDG_RUNTIME_DIR="/run/user/$REAL_UID" \
        notify-send -u low -t 2000 "$1" "$2"
}

case "$1" in
    on)
        echo "🚀 Starting Hands-Free Accessibility Suite..."
        echo "--- NEW SESSION: $(date) ---" > "$LOG_FILE"
        
        # permission to virtual mouse
        if [ -c /dev/uinput ]; then
            chmod 0666 /dev/uinput
        fi
        # --- 0. Wake up NVIDIA GPU (Fix if GPU is sleeping) ---
        echo "⚡ Waking up GPU..."
        nvidia-smi -pm 1 > /dev/null 2>&1
        
        # --- 1. Start LLM Environment (Ollama) ---
        echo "🧠 [1/3] Booting Local LLM Environment..."
        # Check if Ollama is responding on port 11434
        if curl -s http://localhost:11434/ > /dev/null; then
            echo "ℹ️ Ollama is already running."
        else
            echo "⚙️ Starting Ollama service..."
            # Using systemctl if available, otherwise fallback to standard command
            if systemctl list-unit-files | grep -q ollama.service; then
                systemctl start ollama
            else
                sudo -u "$REAL_USER" nohup ollama serve >  "$LOG_FILE" 2>&1 &
                sleep 3 # Give it time to boot
            fi
        fi

        # --- 2. Start Dictation Daemon (Whisper) ---
        echo "🎙️ [2/3] Booting Dictation Daemon..."
        if pgrep -f "$DAEMON_DICTATION" > /dev/null; then
            echo "ℹ️ Dictation is already running."
        else
            SITE_PACKAGES="$SCRIPT_DIR/handsfree_env/lib/python3.12/site-packages"
            CUDA_LIBS="$SITE_PACKAGES/nvidia/cublas/lib:$SITE_PACKAGES/nvidia/cudnn/lib"
            sudo -u "$REAL_USER" \
                XDG_RUNTIME_DIR="/run/user/$REAL_UID" \
                DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$REAL_UID/bus" \
                nohup env PYTHONUNBUFFERED=1 LD_LIBRARY_PATH="$CUDA_LIBS:$LD_LIBRARY_PATH" "$PYTHON_EXEC" "$DAEMON_DICTATION" >> "$LOG_FILE" 2>&1 &
        fi

        # --- 3. Start Head Tracking & Mouse Daemon ---
        echo "🖱️ [3/3] Booting Head Tracking Mouse..."
        if [ -f "$PID_MOUSE" ] && pgrep -F "$PID_MOUSE" > /dev/null; then
            echo "ℹ️ Mouse daemon is already running."
        else
            sudo -u "$REAL_USER" \
                XDG_RUNTIME_DIR="/run/user/$REAL_UID" \
                DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$REAL_UID/bus" \
                nohup env PYTHONUNBUFFERED=1 "$PYTHON_EXEC" "$DAEMON_MOUSE" >> "$LOG_FILE" 2>&1 &
        fi

        echo "✅ All systems go! Running in background. Logs at $LOG_FILE"
        notify_user "🚀 Accessibility Suite" "System Started. Use shortcuts to activate tracking/voice."
        ;;

    off)
        echo "🛑 Shutting down Accessibility Suite..."
        
        if [ -f "$PID_MOUSE" ]; then
            kill -SIGINT $(cat "$PID_MOUSE")
            echo "✅ Mouse tracking stopped."
        fi

        if pgrep -f "$DAEMON_DICTATION" > /dev/null; then
            pkill -f "$DAEMON_DICTATION"
            echo "✅ Dictation stopped (GPU VRAM freed)."
        fi
        
        notify_user "🛑 Accessibility Suite" "All services stopped."
        echo "💡 Note: Ollama remains active to avoid slow reloads on other apps."
        ;;

    *)
        echo "Invalid argument. Usage:"
        echo "  sudo ./accessibility.sh on            # Starts everything"
        echo "  sudo ./accessibility.sh off           # Stops everything"
        echo "  ./accessibility.sh toggle-mouse       # Keyboard Shortcut: Mouse"
        echo "  ./accessibility.sh toggle-voice       # Keyboard Shortcut: Dictation"
        exit 1
        ;;
esac