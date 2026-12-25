# probe_camera.py
import cv2

print("Searching for active cameras on this system...")
for i in range(10):
    cap = cv2.VideoCapture(i, cv2.CAP_V4L2)
    if cap.isOpened():
        ret, frame = cap.read()
        if ret:
            print(f"[SUCCESS] Real camera found at INDEX: {i}")
        else:
            print(f"[WARNING] Device {i} opened, but sends no image (Metadata/Dummy).")
        cap.release()
print("Search complete.")