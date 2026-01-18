"""Run the Breathing Monitor application."""

import uvicorn
from app import config

if __name__ == "__main__":
    print(f"""
    ╔═══════════════════════════════════════════════════════════╗
    ║           🫁 Breathing Monitor v1.0                       ║
    ╠═══════════════════════════════════════════════════════════╣
    ║  Starting server at: http://{config.HOST}:{config.PORT}              ║
    ║  Dashboard:          http://localhost:{config.PORT}                ║
    ║  API Docs:           http://localhost:{config.PORT}/docs           ║
    ╚═══════════════════════════════════════════════════════════╝
    """)
    
    uvicorn.run(
        "app.main:app",
        host=config.HOST,
        port=config.PORT,
        reload=True,
        log_level="info"
    )
