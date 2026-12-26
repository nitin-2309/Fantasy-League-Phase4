from pathlib import Path
from flask import current_app, jsonify, request, send_from_directory

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


def get_repo():
    return current_app.extensions["fantasy_repo"]


def serve_html(filename):
    return send_from_directory(TEMPLATES_DIR, filename)


def get_request_data():
    if request.is_json:
        data = request.get_json(silent=True)
        return data if data is not None else {}
    return request.form.to_dict()


def json_error(message, status_code):
    return jsonify({"error": message, "status": status_code}), status_code
