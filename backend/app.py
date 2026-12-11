
from flask import Flask, jsonify, render_template, send_from_directory
from pathlib import Path
import os
from flask import request
from cache import invalidate_prefix
from config import SECRET_KEY
from database import init_db
from routes.auth import auth_bp
from routes.admin import admin_bp
from routes.portal import portal_bp

app = Flask(__name__)
app.jinja_env.variable_start_string = "[["
app.jinja_env.variable_end_string = "]]"
app.template_folder = str(Path(__file__).resolve().parent.parent / "frontend")
app.static_folder = str(Path(__file__).resolve().parent.parent / "frontend")

app.register_blueprint(auth_bp, url_prefix="/api/auth")
app.register_blueprint(admin_bp, url_prefix="/api/admin")
app.register_blueprint(portal_bp, url_prefix="/api")
app.config["SECRET_KEY"] = SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False
app.config["JSON_SORT_KEYS"] = False

init_db()


@app.before_request
def invalidate_mutated_data_cache():
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.path.startswith("/api/"):
        invalidate_prefix("examinations:")
        invalidate_prefix("rubrics:")
        invalidate_prefix("schedule:")


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/<path:asset>")
def frontend_asset(asset):
    if asset.startswith(("css/", "js/", "vendor/")):
        return send_from_directory(app.static_folder, asset)
    return jsonify({"error": "Not found"}), 404


@app.route("/api/health")
def health():
    return jsonify({
        "status": "healthy",
        "application": "EMP"
    })


if __name__ == "__main__":
    app.run(
        debug=os.environ.get("EMP_DEBUG", "0") == "1",
        port=int(os.environ.get("EMP_PORT", "5000")),
        use_reloader=False,
    )
