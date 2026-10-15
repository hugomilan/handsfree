# vision_module.py
# ==============================================================================
# Vision Module (MediaPipe Tasks API)
# Extracts 3D facial landmarks, Head Pose (PnP), and Facial Expressions.
# Supports automatic fallback from IR to RGB cameras.
# ==============================================================================

import time
import cv2
import numpy as np
import os
import urllib.request
from config import Config
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3' # Suppress TensorFlow warnings

def compute_ear(eye_points, landmarks, img_w, img_h):
    """Calculates Eye Aspect Ratio (EAR)"""
    v1 = np.array([landmarks[eye_points[1]].x * img_w, landmarks[eye_points[1]].y * img_h])
    v2 = np.array([landmarks[eye_points[5]].x * img_w, landmarks[eye_points[5]].y * img_h])
    v3 = np.array([landmarks[eye_points[2]].x * img_w, landmarks[eye_points[2]].y * img_h])
    v4 = np.array([landmarks[eye_points[4]].x * img_w, landmarks[eye_points[4]].y * img_h])
    h1 = np.array([landmarks[eye_points[0]].x * img_w, landmarks[eye_points[0]].y * img_h])
    h2 = np.array([landmarks[eye_points[3]].x * img_w, landmarks[eye_points[3]].y * img_h])
    dist_v = (np.linalg.norm(v1 - v2) + np.linalg.norm(v3 - v4)) / 2.0
    dist_h = np.linalg.norm(h1 - h2)
    return dist_v / dist_h if dist_h > 0 else 0

def compute_mar(landmarks, img_w, img_h):
    """Calculates Mouth Aspect Ratio (MAR)"""
    top = np.array([landmarks[13].x * img_w, landmarks[13].y * img_h])
    bottom = np.array([landmarks[14].x * img_w, landmarks[14].y * img_h])
    left = np.array([landmarks[78].x * img_w, landmarks[78].y * img_h])
    right = np.array([landmarks[308].x * img_w, landmarks[308].y * img_h])
    dist_v = np.linalg.norm(top - bottom)
    dist_h = np.linalg.norm(left - right)
    return dist_v / dist_h if dist_h > 0 else 0

def vision_worker(shared_data):
    # 1. Download MediaPipe Model if missing
    model_path = 'face_landmarker.task'
    if not os.path.exists(model_path):
        print("[VISION] Downloading MediaPipe model...")
        url = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
        urllib.request.urlretrieve(url, model_path)

    base_options = python.BaseOptions(model_asset_path=model_path)
    options = vision.FaceLandmarkerOptions(base_options=base_options, num_faces=1)
    detector = vision.FaceLandmarker.create_from_options(options)

    # 2. Robust Camera Initialization (IR fallback to RGB)
    cap = None
    active_cam_idx = -1
    for idx in Config.CAMERA_INDICES:
        print(f"[VISION] Attempting to open camera at index {idx}...")
        temp_cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
        if temp_cap.isOpened():
            ret, _ = temp_cap.read()
            if ret:
                cap = temp_cap
                active_cam_idx = idx
                print(f"[VISION] SUCCESS! Camera {idx} initialized.")
                break
        temp_cap.release()

    if cap is None or not cap.isOpened():
        print("[ERROR] Could not open any of the configured cameras.")
        shared_data.is_running = False
        return

    cap.set(cv2.CAP_PROP_FPS, Config.FPS_TARGET)
    
    # 3D Reference points for PnP (Nose, Chin, Eyes, Mouth)
    pts_2d_indices = [1, 152, 33, 263, 61, 291]
    face_3d = np.array([[0,0,0], [0,-330,-65], [-225,170,-135], [225,170,-135], [-150,-150,-125], [150,-150,-125]], dtype=np.float64)
    left_eye_idx = [33, 160, 158, 133, 153, 144]
    right_eye_idx = [362, 385, 387, 263, 373, 380]
    
    click_locked = False

    try:
        while shared_data.is_running:
            success, image = cap.read()
            if not success or shared_data.is_paused:
                time.sleep(0.01)
                continue

            img_h, img_w, _ = image.shape
            image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image_rgb)
            detection_result = detector.detect(mp_image)

            if detection_result.face_landmarks:
                face_landmarks = detection_result.face_landmarks[0]
            
                # --- HEAD POSE ESTIMATION ---
                face_2d = np.array([[int(face_landmarks[i].x * img_w), int(face_landmarks[i].y * img_h)] for i in pts_2d_indices], dtype=np.float64)
                cam_matrix = np.array([[img_w, 0, img_w/2], [0, img_w, img_h/2], [0, 0, 1]], dtype=np.float64)
                success_pnp, rot_vec, _ = cv2.solvePnP(face_3d, face_2d, cam_matrix, np.zeros((4, 1), dtype=np.float64))
            
                if success_pnp:
                    rmat, _ = cv2.Rodrigues(rot_vec)
                    angles, _, _, _, _, _ = cv2.RQDecomp3x3(rmat)
                    shared_data.raw_head_pitch = angles[0]
                    shared_data.raw_head_yaw = angles[1]

                # --- FACIAL TRIGGERS (EAR / MAR) ---
                if Config.DEFAULT_EYE_CLICKS:
                    ear_left = compute_ear(left_eye_idx, face_landmarks, img_w, img_h)
                    ear_right = compute_ear(right_eye_idx, face_landmarks, img_w, img_h)
                    mar = compute_mar(face_landmarks, img_w, img_h)

                    eye_diff = ear_right - ear_left

                    if eye_diff > Config.BLINK_DIFF_THRESHOLD:
                        trigger = 2 # Left Blink
                    elif eye_diff < -Config.BLINK_DIFF_THRESHOLD:
                        trigger = 1 # Right Blink
                    elif mar > Config.MAR_THRESHOLD:
                        trigger = 3 # Mouth Open. Middle button (scroll)
                    else:
                        trigger = 0

                    if trigger != 0 and not click_locked:
                        shared_data.ear_mar_trigger = trigger
                        click_locked = True
                        print(f"[VISION] Eye/Mouth Click Detected! Trigger ID: {trigger}")
                    elif trigger == 0:
                        shared_data.ear_mar_trigger = 0
                        click_locked = False
    finally:
        cap.release()
        print("[VISION] Camera released safely.")