# kinematics_module.py
# ==============================================================================
# Kinematics & Mathematical Smoothing Module
# Implements the 1€ (One Euro) Filter to remove jitter and a Non-Linear
# Joystick-like velocity curve (Deadzone -> Acceleration) for ergonomic head tracking.
# ==============================================================================

import time
import math
import threading
import gi
gi.require_version('Atspi', '2.0')
from gi.repository import Atspi
from config import Config

# Global cache for the coordinates of clickable elements on the screen
magnet_cache = []
cache_lock = threading.Lock()

def magnet_scanner(shared_data):
    """Background Thread: Maps the UI tree to find button coordinates without lagging the mouse."""
    global magnet_cache
    Atspi.init()
    
    # Target roles we want to snap to
    clickable_roles = [
        Atspi.Role.PUSH_BUTTON, Atspi.Role.LINK, 
        Atspi.Role.MENU_ITEM, Atspi.Role.CHECK_BOX, 
        Atspi.Role.RADIO_BUTTON, Atspi.Role.COMBO_BOX
    ]
    
    while shared_data.is_running:
        if shared_data.is_paused or not Config.ENABLE_MAGNETIC_SNAP:
            time.sleep(1)
            continue
            
        try:
            desktop = Atspi.get_desktop(0)
            active_win = None
            
            targets = []
            
            # 1. Find ALL visible windows on the screen (Bypass Wayland active/focus limits)
            for i in range(desktop.get_child_count()):
                app = desktop.get_child_at_index(i)
                if not app: continue
                
                for j in range(app.get_child_count()):
                    win = app.get_child_at_index(j)
                    if not win: continue
                    
                    state_set = win.get_state_set()
                    # 24 is AT-SPI code for VISIBLE. If we can see it, we can snap to it!
                    if state_set.contains(Atspi.StateType.VISIBLE):
                        
                        # 2. Traverse the UI tree of this visible window to find buttons
                        queue = [win]
                        nodes_visited = 0
                        max_nodes = 300 # Limit per window to prevent lagging on huge web pages
                        
                        while queue and nodes_visited < max_nodes:
                            node = queue.pop(0)
                            if not node: continue
                            nodes_visited += 1
                            
                            try:
                                n_state = node.get_state_set()
                                if not n_state.contains(Atspi.StateType.VISIBLE):
                                    continue # Skip hidden menus
                                    
                                if node.get_role() in clickable_roles:
                                    comp = node.get_component()
                                    if comp:
                                        ext = comp.get_extents(Atspi.CoordType.SCREEN)
                                        if ext.width > 0 and ext.height > 0:
                                            cx = ext.x + ext.width / 2.0
                                            cy = ext.y + ext.height / 2.0
                                            targets.append((cx, cy))
                                            
                                # Add children to queue
                                for k in range(node.get_child_count()):
                                    child = node.get_child_at_index(k)
                                    if child: queue.append(child)
                            except Exception:
                                continue
                        
            # Safely update the global cache
            with cache_lock:
                magnet_cache = targets
                
        except Exception:
            pass
            
        time.sleep(1.0) # Map the screen once per second
    Atspi.exit()
    
    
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


def head_to_velocity(delta_yaw, delta_pitch, cfg=None):
    """Map head-angle deltas to (vx, vy) using the deadzone + acceleration curve.

    Pure function mirroring the per-axis velocity calc in ``kinematics_worker``.
    ``cfg`` may be any object exposing thekinematics config attributes
    (DEADBAND_YAW, DEADBAND_PITCH, SENSITIVITY_*, SLOPE_*); defaults to the
    project ``Config`` class when omitted.
    """
    if cfg is None:
        from config import Config
        cfg = Config

    deadband_yaw = cfg.DEADBAND_YAW
    deadband_pitch = cfg.DEADBAND_PITCH
    sens_x, slope_x = cfg.SENSITIVITY_X, cfg.SLOPE_X
    sens_y, slope_y = cfg.SENSITIVITY_Y, cfg.SLOPE_Y

    if abs(delta_yaw) <= deadband_yaw:
        v_x = 0.0
    else:
        sign = math.copysign(1, delta_yaw)
        v_x = sign * sens_x * (abs(delta_yaw) - deadband_yaw) ** slope_x

    if abs(delta_pitch) <= deadband_pitch:
        v_y = 0.0
    else:
        sign = math.copysign(1, delta_pitch)
        v_y = sign * sens_y * (abs(delta_pitch) - deadband_pitch) ** slope_y

    return v_x, v_y

def kinematics_worker(shared_data, screen_width=1920, screen_height=1080):
    # Filters applied directly to head angles to kill camera jitter at the source
    filter_yaw = OneEuroFilter(mincutoff=Config.ONE_EURO_MIN_FREQ, beta=Config.ONE_EURO_BETA)
    filter_pitch = OneEuroFilter(mincutoff=Config.ONE_EURO_MIN_FREQ, beta=Config.ONE_EURO_BETA)
    
    # Final output smoothers
    out_filter_x = OneEuroFilter(mincutoff=5.0, beta=0.01)
    out_filter_y = OneEuroFilter(mincutoff=5.0, beta=0.01)

    # invisible virtual cursor driven by the head
    cursor_x = screen_width / 2.0
    cursor_y = screen_height / 2.0
    
    NEUTRAL_YAW = 0.0
    NEUTRAL_PITCH = 0.0

    print("[KINEMATICS] Non-Linear Joystick Engine Started (Independent X/Y).")
    
    # Start the UI Scanner in the background
    scanner_thread = threading.Thread(target=magnet_scanner, args=(shared_data,), daemon=True)
    scanner_thread.start()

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
        
        # --- MAGNETIC UI SNAPPING LOGIC ---
        # The visible cursor defaults to the virtual cursor
        visible_x = cursor_x
        visible_y = cursor_y
        
        if Config.ENABLE_MAGNETIC_SNAP:
            with cache_lock:
                for cx, cy in magnet_cache:
                    # Calculate distance from head cursor to button center
                    dist = math.hypot(cursor_x - cx, cursor_y - cy)
                    if dist < Config.MAGNETIC_RADIUS_PX:
                        # Magnetic SNAP! Overwrite visible cursor to button center
                        visible_x = cx
                        visible_y = cy
                        break # Snap to the closest/first one found

        # Final smoothing to make the magnetic "pull" feel natural, not jarring
        final_x = out_filter_x(visible_x, current_time)
        final_y = out_filter_y(visible_y, current_time)

        shared_data.target_cursor_x = final_x
        shared_data.target_cursor_y = final_y

        time.sleep(0.005) # Run at ~200Hz for ultra-smooth updates