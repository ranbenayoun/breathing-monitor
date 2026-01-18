"""Video processing module for breathing detection."""

import cv2
import numpy as np
import time
import threading
import asyncio
from collections import deque
from typing import Callable, Optional
from . import config


class VideoProcessor:
    """Processes RTSP video stream for breathing detection."""
    
    def __init__(self):
        self.movement_history = deque(maxlen=config.MAX_MOVEMENT_HISTORY)
        self.time_history = deque(maxlen=config.MAX_MOVEMENT_HISTORY)
        self.bpm_history = deque(maxlen=config.MAX_BPM_HISTORY)
        self.bpm_time_history = deque(maxlen=config.MAX_BPM_HISTORY)
        self.breath_events = deque(maxlen=config.MAX_BPM_HISTORY)
        self.breath_event_times = deque(maxlen=config.MAX_BPM_HISTORY)
        
        self.lock = threading.Lock()
        self.running = False
        self.cap = None
        self.prev_roi = None
        self.last_breath_time = 0
        self.start_time = None
        
        # WebSocket subscribers
        self.subscribers = set()
        self.loop = None
        
    def extract_rotated_roi(self, image: np.ndarray) -> np.ndarray:
        """Extract and rotate the region of interest from the frame."""
        x, y, w, h = config.ROI_BOX
        center = (x + w // 2, y + h // 2)
        rot_mat = cv2.getRotationMatrix2D(center, config.ROT_ANGLE, 1.0)
        rotated = cv2.warpAffine(image, rot_mat, (image.shape[1], image.shape[0]))
        roi_rotated = rotated[y:y+h, x:x+w]
        # Rotate 90 degrees for display
        roi_rotated = cv2.rotate(roi_rotated, cv2.ROTATE_90_CLOCKWISE)
        return roi_rotated
    
    def calculate_movement(self, roi_gray: np.ndarray) -> float:
        """Calculate movement from frame difference."""
        if self.prev_roi is None:
            self.prev_roi = roi_gray.copy()
            return 0.0
        
        diff = cv2.absdiff(roi_gray, self.prev_roi)
        movement = float(np.mean(diff))
        self.prev_roi = roi_gray.copy()
        return movement
    
    def detect_breath(self, movement: float, timestamp: float) -> bool:
        """Detect if a breath occurred based on movement."""
        if (movement > config.MOVEMENT_THRESHOLD and 
            (timestamp - self.last_breath_time) > config.BREATH_WINDOW):
            self.last_breath_time = timestamp
            return True
        return False
    
    def get_current_bpm(self, window_seconds: float = 60.0) -> float:
        """Calculate current BPM over a sliding window."""
        with self.lock:
            if not self.breath_event_times:
                return 0.0
            
            now = time.time()
            window_start = now - window_seconds
            
            # Count breaths in window
            breath_count = sum(
                1 for t in self.breath_event_times
                if t >= window_start
            )
            
            return breath_count * (60.0 / window_seconds)
    
    def get_movement_data(self) -> dict:
        """Get movement data for graphing."""
        with self.lock:
            times = list(self.time_history)
            movements = list(self.movement_history)
        
        if times and self.start_time:
            times = [t - self.start_time for t in times]
        
        return {"time": times, "movement": movements}
    
    def get_bpm_data(self) -> dict:
        """Get BPM data for graphing."""
        with self.lock:
            if not self.time_history:
                return {"time": [], "bpm": []}
            
            times = list(self.time_history)
            
        # Calculate rolling BPM for each point
        bpms = []
        window = 60  # 60 second window
        
        with self.lock:
            breath_times = list(self.breath_event_times)
        
        for t in times:
            window_start = t - window
            count = sum(1 for bt in breath_times if window_start <= bt <= t)
            bpm = count * (60.0 / window)
            bpms.append(bpm)
        
        if times and self.start_time:
            times = [t - self.start_time for t in times]
        
        return {"time": times, "bpm": bpms}
    
    def get_bpm_history(self) -> dict:
        """Get historical BPM data (per minute for last 12 hours)."""
        with self.lock:
            breath_times = list(self.breath_event_times)
        
        if not breath_times:
            return {"time": [], "bpm": []}
        
        # Bin into 1-minute intervals
        bins = {}
        for t in breath_times:
            minute = int(t // 60)
            bins[minute] = bins.get(minute, 0) + 1
        
        times = []
        bpms = []
        for minute in sorted(bins.keys()):
            times.append(minute * 60)
            bpms.append(bins[minute])
        
        return {"time": times, "bpm": bpms}
    
    async def notify_subscribers(self, data: dict):
        """Send data to all WebSocket subscribers."""
        if not self.subscribers:
            return
        
        dead = set()
        for callback in self.subscribers:
            try:
                await callback(data)
            except Exception:
                dead.add(callback)
        
        self.subscribers -= dead
    
    def subscribe(self, callback: Callable):
        """Subscribe to real-time updates."""
        self.subscribers.add(callback)
    
    def unsubscribe(self, callback: Callable):
        """Unsubscribe from real-time updates."""
        self.subscribers.discard(callback)
    
    def process_frame(self, frame: np.ndarray) -> tuple:
        """Process a single frame and return (roi, movement, is_breath)."""
        frame_resized = cv2.resize(frame, config.FRAME_SIZE)
        roi = self.extract_rotated_roi(frame_resized)
        roi_gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        
        movement = self.calculate_movement(roi_gray)
        now = time.time()
        
        if self.start_time is None:
            self.start_time = now
        
        is_breath = self.detect_breath(movement, now)
        
        with self.lock:
            self.movement_history.append(movement)
            self.time_history.append(now)
            
            if is_breath:
                self.breath_event_times.append(now)
        
        return roi, movement, is_breath
    
    def start(self, loop: Optional[asyncio.AbstractEventLoop] = None):
        """Start the video processing thread."""
        self.loop = loop
        self.running = True
        self.thread = threading.Thread(target=self._processing_loop, daemon=True)
        self.thread.start()
    
    def stop(self):
        """Stop the video processing thread."""
        self.running = False
        if self.cap:
            self.cap.release()
    
    def _processing_loop(self):
        """Main processing loop running in a separate thread."""
        self.cap = cv2.VideoCapture(config.RTSP_URL)
        
        if not self.cap.isOpened():
            print("Error: Could not connect to camera.")
            return
        
        print("Video processing started.")
        
        while self.running:
            ret, frame = self.cap.read()
            
            if not ret or frame is None or frame.size == 0:
                time.sleep(0.1)
                continue
            
            roi, movement, is_breath = self.process_frame(frame)
            
            # Notify WebSocket subscribers
            if self.loop and self.subscribers:
                data = {
                    "movement": movement,
                    "bpm": self.get_current_bpm(),
                    "timestamp": time.time() - (self.start_time or time.time()),
                    "is_breath": is_breath
                }
                asyncio.run_coroutine_threadsafe(
                    self.notify_subscribers(data),
                    self.loop
                )
            
            time.sleep(0.1)  # ~10 FPS
        
        self.cap.release()
        print("Video processing stopped.")


# Global processor instance
processor = VideoProcessor()
