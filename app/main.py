"""FastAPI backend with WebSocket support for real-time updates."""

import cv2
import asyncio
import json
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path

from . import config
from .video_processor import processor

app = FastAPI(title="Breathing Monitor", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
static_path = Path(__file__).parent / "static"
static_path.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_path)), name="static")


@app.on_event("startup")
async def startup_event():
    """Start video processing on server startup."""
    loop = asyncio.get_event_loop()
    processor.start(loop)


@app.on_event("shutdown")
async def shutdown_event():
    """Stop video processing on server shutdown."""
    processor.stop()


def gen_frames():
    """Generate MJPEG frames from the video stream."""
    cap = cv2.VideoCapture(config.RTSP_URL)
    
    if not cap.isOpened():
        raise RuntimeError("Could not connect to camera.")
    
    while True:
        ret, frame = cap.read()
        
        if not ret or frame is None or frame.size == 0:
            continue
        
        # Process frame to get ROI
        frame_resized = cv2.resize(frame, config.FRAME_SIZE)
        roi = processor.extract_rotated_roi(frame_resized)
        
        # Encode as JPEG
        _, buffer = cv2.imencode('.jpg', roi, [cv2.IMWRITE_JPEG_QUALITY, 80])
        frame_bytes = buffer.tobytes()
        
        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n'
        )


@app.get("/")
async def root():
    """Serve the main dashboard."""
    html_path = Path(__file__).parent / "static" / "index.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text(encoding="utf-8"))
    return {"message": "Breathing Monitor API", "docs": "/docs"}


@app.get("/video_feed")
async def video_feed():
    """Stream video as MJPEG."""
    return StreamingResponse(
        gen_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )


@app.get("/api/movement")
async def get_movement():
    """Get movement data for graphing."""
    return processor.get_movement_data()


@app.get("/api/bpm")
async def get_bpm():
    """Get BPM data for graphing."""
    return processor.get_bpm_data()


@app.get("/api/bpm_history")
async def get_bpm_history():
    """Get historical BPM data."""
    return processor.get_bpm_history()


@app.get("/api/status")
async def get_status():
    """Get current status."""
    return {
        "running": processor.running,
        "current_bpm": processor.get_current_bpm(),
        "data_points": len(processor.movement_history)
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time data streaming."""
    await websocket.accept()
    
    async def send_update(data: dict):
        try:
            await websocket.send_json(data)
        except Exception:
            pass
    
    processor.subscribe(send_update)
    
    try:
        while True:
            # Keep connection alive and handle client messages
            try:
                message = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=30.0
                )
                
                # Handle ping/pong
                if message == "ping":
                    await websocket.send_text("pong")
                    
            except asyncio.TimeoutError:
                # Send heartbeat
                await websocket.send_json({"type": "heartbeat"})
                
    except WebSocketDisconnect:
        pass
    finally:
        processor.unsubscribe(send_update)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.HOST, port=config.PORT)
