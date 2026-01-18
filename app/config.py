"""Configuration settings for the breathing monitor app."""

# Camera settings
RTSP_URL = "rtsp://admin:Flach2020@192.168.1.246:554/cam/realmonitor?channel=1&subtype=0"

# ROI and processing settings
ROI_BOX = (180, 240, 350, 490)  # (x, y, width, height)
FRAME_SIZE = (840, 840)
ROT_ANGLE = 30

# Breathing detection settings
BREATH_WINDOW = 4  # seconds between breaths
MOVEMENT_THRESHOLD = 2  # movement threshold for breath detection (lower = more sensitive)

# Data buffer settings
MAX_MOVEMENT_HISTORY = 600  # ~60 seconds at 10 FPS
MAX_BPM_HISTORY = 12 * 60  # 12 hours, 1 sample per minute

# Server settings
HOST = "0.0.0.0"
PORT = 8000
