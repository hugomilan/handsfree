# test_kinematics.py
import time
import multiprocessing as mp
from main import SharedData
from vision_module import vision_worker
from kinematics_module import kinematics_worker

def test_head_to_pixels():
    shared_data = mp.Value(SharedData)
    shared_data.is_running = True
    shared_data.is_paused = False

    p_vision = mp.Process(target=vision_worker, args=(shared_data,))
    p_kinematics = mp.Process(target=kinematics_worker, args=(shared_data, 1920, 1080))
    p_vision.start()
    p_kinematics.start()

    print("\n[TEST] Move your head to move the Virtual Cursor.")
    print("Press Ctrl+C to exit.\n")

    try:
        while True:
            x = shared_data.target_cursor_x
            y = shared_data.target_cursor_y
            
            bar_len = 40
            pos = int((x / 1920.0) * bar_len)
            pos = max(0, min(bar_len - 1, pos))
            barra = ["-"] * bar_len
            barra[pos] = "O"
            barra_str = "".join(barra)

            print(f"Screen [ {barra_str} ]  X: {x:6.1f} | Y: {y:6.1f}", end='\r')
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        shared_data.is_running = False
        p_vision.join(timeout=1)
        p_kinematics.join(timeout=1)
        print("\n[TEST] Complete.")

if __name__ == "__main__":
    test_head_to_pixels()