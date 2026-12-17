import os
import sys
from flask import Flask

# Ensure project root is importable when running `python dashboard/dashboard.py`
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from .database import init_db, get_db
from .routes import api_bp

def create_app():
    """Factory that creates and configures the Flask app.
    Serves the React build (frontend/build) as static files.
    """
    base_dir = os.path.abspath(os.path.dirname(__file__))
    static_folder = os.path.abspath(os.path.join(base_dir, "..", "frontend"))
    app = Flask(__name__, static_folder=static_folder, static_url_path="")
    app.config["DATABASE"] = os.path.abspath(os.path.join(base_dir, "..", "data", "dashboard.db"))
    init_db(app)
    app.register_blueprint(api_bp, url_prefix="/api")
    @app.route('/')
    def serve_root():
        return app.send_static_file('index.html')
    return app
