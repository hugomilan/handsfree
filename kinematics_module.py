# kinematics_module.py
# ==============================================================================
# Kinematics & Mathematical Smoothing Module
# Implements the 1€ (One Euro) Filter to remove jitter and a Non-Linear
# Joystick-like velocity curve (Deadzone -> Acceleration) for ergonomic head tracking.
# ==============================================================================

import time
import math
from config import Config

class OneEuroFilter:
    def __init__(self, mincutoff=1.0, beta=0.005, dcutoff=1.0):
        self.mincutoff = mincutoff
        self.beta = beta
        self.dcutoff = dcutoff
        self.x_prev = None
        self.dx_prev = 0.0
        self.t_prev = None

    def __call__(self, x, t):
        if self.t_prev is None:
            self.x_prev = x
            self.t_prev = t
            return x
        te = t - self.t_prev
        if te <= 0.0:
            return self.x_prev
        ad = self.smoothing_factor(te, self.dcutoff)
        dx = (x - self.x_prev) / te
        dx_hat = self.exponential_smoothing(ad, dx, self.dx_prev)
        cutoff = self.mincutoff + self.beta * abs(dx_hat)
        a = self.smoothing_factor(te, cutoff)
        x_hat = self.exponential_smoothing(a, x, self.x_prev)
        self.x_prev = x_hat
        self.dx_prev = dx_hat
        self.t_prev = t
        return x_hat

    def smoothing_factor(self, te, cutoff):
        r = 2 * math.pi * cutoff * te
        return r / (r + 1)

    def exponential_smoothing(self, a, x, x_prev):
        return a * x + (1 - a) * x_prev

def normalize_pitch(pitch):
    """Fixes the 180-degree flip bug caused by OpenCV's Z-axis depth assumptions."""
    if pitch > 90: return pitch - 180
    elif pitch < -90: return pitch + 180
    return pitch

def kinematics_worker(shared_data, screen_width=1920, screen_height=1080):
    # Filters applied directly to head angles to kill camera jitter at the source
    filter_yaw = OneEuroFilter(mincutoff=Config.ONE_EURO_MIN_FREQ, beta=Config.ONE_EURO_BETA)
    filter_pitch = OneEuroFilter(mincutoff=Config.ONE_EURO_MIN_FREQ, beta=Config.ONE_EURO_BETA)

    cursor_x = screen_width / 2.0
    cursor_y = screen_height / 2.0
    
    NEUTRAL_YAW = 0.0
    NEUTRAL_PITCH = 0.0

    print("[KINEMATICS] Non-Linear Joystick Engine Started (Independent X/Y).")

    last_time = time.time()

    while shared_data.is_running:
        if shared_data.is_paused:
            time.sleep(0.01)
            last_time = time.time()
            continue

        current_time = time.time()
        dt = current_time - last_time
        last_time = current_time
        if dt <= 0: dt = 0.01

        raw_yaw = shared_data.raw_head_yaw
        raw_pitch = normalize_pitch(shared_data.raw_head_pitch)

        smooth_yaw = filter_yaw(raw_yaw, current_time)
        smooth_pitch = filter_pitch(raw_pitch, current_time)

        # Delta from center (0,0)
        delta_yaw = (smooth_yaw - NEUTRAL_YAW)
        delta_pitch = (smooth_pitch - NEUTRAL_PITCH)

        # X-Axis Velocity Calculation
        if abs(delta_yaw) <= Config.DEADBAND_YAW:
            v_x = 0.0
        else:
            sign = math.copysign(1, delta_yaw)
            v_x = sign * Config.SENSITIVITY_X * (abs(delta_yaw) - Config.DEADBAND_YAW)**Config.SLOPE_X

        # Y-Axis Velocity Calculation
        if abs(delta_pitch) <= Config.DEADBAND_PITCH:
            v_y = 0.0
        else:
            sign = math.copysign(1, delta_pitch)
            v_y = sign * Config.SENSITIVITY_Y * (abs(delta_pitch) - Config.DEADBAND_PITCH)**Config.SLOPE_Y

        # Update cursor position based on velocity and time delta (framerate independent)
        cursor_x += v_x * dt * 60 
        cursor_y += v_y * dt * 60

        # Boundary locks
        cursor_x = max(0, min(screen_width, cursor_x))
        cursor_y = max(0, min(screen_height, cursor_y))

        # Output to shared memory
        shared_data.target_cursor_x = cursor_x
        shared_data.target_cursor_y = cursor_y

        time.sleep(0.005) # Run at ~200Hz for ultra-smooth updates