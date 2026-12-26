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
    get_repo().ping()
    return jsonify({"status": "ok", "database": "connected"}), 200


@dashboard_bp.post("/api/demo/setup")
def setup_demo():
    result = get_repo().setup_demo_league()
    archived = result.get("archived_season")
    msg = (
        f"5 rounds completed! Season #{archived['season_number']} archived and reset to Round 0."
        if result.get("season_completed") and archived
        else f"Matchday ready! Simulated {result['round_name']} for {result['players_simulated']} players."
    )
    return jsonify({"message": msg, **result}), 201
