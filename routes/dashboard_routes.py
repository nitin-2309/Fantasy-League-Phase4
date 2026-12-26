from flask import Blueprint, jsonify

from routes.helpers import get_repo, serve_html

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/")
def index_page():
    return serve_html("index.html")


@dashboard_bp.get("/api/dashboard")
def get_dashboard():
    summary = get_repo().get_dashboard_summary()
    return jsonify(summary), 200


@dashboard_bp.get("/api/health")
def health_check():
    get_repo().get_rounds()
    return jsonify({"status": "ok", "database": "connected"}), 200
