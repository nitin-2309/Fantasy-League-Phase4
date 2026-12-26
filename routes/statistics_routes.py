from flask import Blueprint, jsonify, request

from routes.helpers import get_repo, get_request_data, serve_html

statistics_bp = Blueprint("statistics", __name__)


@statistics_bp.get("/statistics")
def statistics_page():
    return serve_html("statistics.html")


@statistics_bp.get("/points")
def points_page():
    return serve_html("points.html")


@statistics_bp.get("/api/rounds")
def list_rounds():
    rounds = get_repo().get_rounds()
    return jsonify({"rounds": rounds}), 200


@statistics_bp.get("/api/statistics")
def list_statistics():
    round_name = request.args.get("round")
    stats = get_repo().get_round_statistics(round_name=round_name)
    return jsonify({"statistics": stats}), 200


@statistics_bp.post("/api/statistics")
def record_statistics():
    data = get_request_data()
    round_name = data.get("round_name")
    player_id = data.get("player_id")
    raw_stats = data.get("stats") if isinstance(data.get("stats"), dict) else data
    result = get_repo().record_player_stats(round_name, player_id, raw_stats)
    return jsonify({"message": "Player statistics recorded.", "result": result}), 201


@statistics_bp.post("/api/rounds/simulate")
def simulate_round():
    data = get_request_data()
    repo = get_repo()
    results = repo.simulate_round(data.get("round_name"))
    archived = repo.pop_last_archived_season()
    return (
        jsonify(
            {
                "message": (
                    f"5 rounds completed! Season #{archived['season_number']} archived and reset to Round 0."
                    if archived
                    else "Round simulated successfully."
                ),
                "round_name": data.get("round_name"),
                "results": results,
                "season_completed": archived is not None,
                "archived_season": archived,
            }
        ),
        201,
    )


@statistics_bp.post("/api/points/calculate")
def calculate_points():
    data = get_request_data()
    raw_stats = data.get("stats") if isinstance(data.get("stats"), dict) else data
    result = get_repo().calculate_points_preview(raw_stats)
    return jsonify(result), 200


@statistics_bp.get("/api/scoring-rules")
def get_scoring_rules():
    engine = get_repo().load_engine()
    return jsonify({"rules": engine.scoring_rule.rules}), 200
