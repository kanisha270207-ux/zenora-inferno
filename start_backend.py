"""Simple backend starter to avoid import issues."""
import sys
import os

# Set working directory
os.chdir(os.path.join(os.path.dirname(__file__), 'backend'))
sys.path.insert(0, os.getcwd())

# Start uvicorn
import uvicorn

if __name__ == "__main__":
    print("Starting ZENORA INFERNO backend...")
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        log_level="info"
    )
