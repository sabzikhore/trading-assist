"""Entry point to start the Flask dashboard backend.
Run with:
    python dashboard/dashboard.py
"""
from backend import create_app

app = create_app()

if __name__ == "__main__":
    # Development server (auto‑reload). In production you could use gunicorn.
    app.run(host="127.0.0.1", port=5000, debug=True)
