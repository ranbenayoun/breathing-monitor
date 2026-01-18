
import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import time
import threading
from collections import deque

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ROI and camera params
ROI_BOX = (180, 240, 350, 490)
FRAME_SIZE = (840, 840)
ROT_ANGLE = 30
rtsp_url = "rtsp://admin:Flach2020@192.168.1.246:554/cam/realmonitor?channel=1&subtype=0"

# Data buffers
MAX_HISTORY = 600
movement_history = deque(maxlen=MAX_HISTORY)
time_history = deque(maxlen=MAX_HISTORY)
bpm_history = deque(maxlen=12*60)  # 12 hours, 1/minute
bpm_time_history = deque(maxlen=12*60)
lock = threading.Lock()

def extract_rotated_roi(image, roi, angle):
    x, y, w, h = roi
    center = (x + w // 2, y + h // 2)
    rot_mat = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(image, rot_mat, (image.shape[1], image.shape[0]))
    roi_rotated = rotated[y:y+h, x:x+w]
    return roi_rotated

def video_processing_thread():
    cap = cv2.VideoCapture(rtsp_url)
    if not cap.isOpened():
        print("Error: Could not connect to camera.")
        return
    prev_roi = None
    last_breath_time = 0
    BREATH_WINDOW = 4  # seconds
    MOVEMENT_THRESHOLD = 5
    while True:
        ret, frame = cap.read()
        if not ret or frame is None or frame.size == 0:
            time.sleep(0.1)
            continue
        frame_resized = cv2.resize(frame, FRAME_SIZE)
        roi = extract_rotated_roi(frame_resized, ROI_BOX, ROT_ANGLE)
        roi_gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        movement = 0
        if prev_roi is not None:
            diff = cv2.absdiff(roi_gray, prev_roi)
            movement = float(np.mean(diff))
        prev_roi = roi_gray.copy()
        now = time.time()
        with lock:
            movement_history.append(movement)
            time_history.append(now)
        # Simple breath detection: count a breath if movement above threshold and at least BREATH_WINDOW since last
        if movement > MOVEMENT_THRESHOLD and (now - last_breath_time) > BREATH_WINDOW:
            with lock:
                bpm_history.append(1)
                bpm_time_history.append(now)
            last_breath_time = now
        else:
            with lock:
                bpm_history.append(0)
                bpm_time_history.append(now)
        time.sleep(0.1)

# Start background thread
threading.Thread(target=video_processing_thread, daemon=True).start()

def gen_frames():
    cap = cv2.VideoCapture(rtsp_url)
    if not cap.isOpened():
        raise RuntimeError("Could not connect to camera.")
    while True:
        ret, frame = cap.read()
        if not ret or frame is None or frame.size == 0:
            continue
        frame_resized = cv2.resize(frame, FRAME_SIZE)
        roi = extract_rotated_roi(frame_resized, ROI_BOX, ROT_ANGLE)
        _, buffer = cv2.imencode('.jpg', roi)
        frame_bytes = buffer.tobytes()
        yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

@app.get("/video_feed")
def video_feed():
    return StreamingResponse(gen_frames(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/api/movement")
def get_movement():
    with lock:
        t = list(time_history)
        m = list(movement_history)
    # Convert times to seconds since start
    if t:
        t0 = t[0]
        t = [x - t0 for x in t]
    print(f"/api/movement: {len(t)} points, sample: {t[:3]}, {m[:3]}")
    return JSONResponse({"time": t, "movement": m})

@app.get("/api/bpm")
def get_bpm():
    # Calculate BPM over a sliding window (e.g., last 60s)
    window = 60  # seconds
    with lock:
        t = list(bpm_time_history)
        b = list(bpm_history)
    if not t:
        print("/api/bpm: no data")
        return JSONResponse({"time": [], "bpm": []})
    now = time.time()
    times = []
    bpms = []
    for i in range(len(t)):
        t0 = t[i]
        # Count breaths in the window
        count = sum(b[j] for j in range(i, len(t)) if t[j] <= t0 + window)
        bpm_val = count * (60 / window)
        times.append(t0)
        bpms.append(bpm_val)
    # Convert times to seconds since start
    t0 = t[0]
    times = [x - t0 for x in times]
    print(f"/api/bpm: {len(times)} points, sample: {times[:3]}, {bpms[:3]}")
    return JSONResponse({"time": times, "bpm": bpms})

@app.get("/api/bpm_history")
def get_bpm_history():
    # Return BPM per minute for last 12 hours
    with lock:
        t = list(bpm_time_history)
        b = list(bpm_history)
    if not t:
        print("/api/bpm_history: no data")
        return JSONResponse({"time": [], "bpm": []})
    # Bin into 1-minute intervals
    import math
    bins = {}
    for ti, bi in zip(t, b):
        minute = int(ti // 60)
        bins.setdefault(minute, []).append(bi)
    times = []
    bpms = []
    for minute in sorted(bins.keys()):
        times.append(minute * 60)
        bpms.append(sum(bins[minute]))
    print(f"/api/bpm_history: {len(times)} points, sample: {times[:3]}, {bpms[:3]}")
    return JSONResponse({"time": times, "bpm": bpms})
