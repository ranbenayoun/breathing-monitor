# Web Breath App

A modern web application for real-time breathing monitoring using a live camera feed.

## Features
- Live display of cropped/rotated ROI video (no on-video annotation)
- Interactive movement and breaths-per-minute (BPM) graphs
- 12-hour BPM summary below the graphs
- Slick, interactive UI (Dash)

## Quick Start

1. Clone this repo and install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Run the app:
   ```bash
   uvicorn main:app --reload
   ```
3. Open your browser at http://localhost:8000

## Project Structure
- `main.py`: FastAPI backend serving video and data
- `dashboard.py`: Dash frontend for UI
- `requirements.txt`: Python dependencies

## Deployment
- Deployable on any server supporting FastAPI and Dash

## License
MIT
