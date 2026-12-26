from flask import Blueprint, jsonify, request

from routes.helpers import get_repo, serve_html

leaderboard_bp = Blueprint("leaderboard", __name__)


@leaderboard_bp.get("/leaderboard")
def leaderboard_page():
    return serve_html("leaderboard.html")


@leaderboard_bp.get("/api/leaderboard")
def get_leaderboard():
    round_name = request.args.get("round")
    repo = get_repo()
    standings = repo.get_leaderboard(round_name=round_name)
    rounds = repo.get_rounds()
    season_history = repo.get_season_history()
    return (
        jsonify(
            {
                "round": round_name or "Overall",
                "rounds": rounds,
                "leaderboard": standings,
                "season_history": season_history,
            }
        ),
        200,
    )


@leaderboard_bp.get("/api/seasons/history")
def get_season_history():
    seasons = get_repo().get_season_history()
    return jsonify({"seasons": seasons}), 200
