from flask import Blueprint, jsonify, request

from database.repository import ValidationError
from routes.helpers import get_repo, get_request_data, serve_html

team_bp = Blueprint("teams", __name__)


@team_bp.get("/teams")
def teams_page():
    return serve_html("teams.html")


@team_bp.get("/create-team")
def create_team_page():
    return serve_html("create_team.html")


@team_bp.get("/team-details")
def team_details_page():
    return serve_html("team_details.html")


@team_bp.get("/api/teams")
def list_teams():
    teams = get_repo().get_all_teams()
    return jsonify({"teams": teams}), 200


@team_bp.get("/api/teams/<int:team_id>")
def get_team(team_id):
    team = get_repo().get_team_details(team_id)
    return jsonify({"team": team}), 200


@team_bp.post("/api/teams")
def create_team():
    if request.is_json:
        data = request.get_json(silent=True) or {}
        raw_user_id = data.get("user_id")
        team_name = data.get("team_name")
        player_ids = data.get("player_ids")
    else:
        raw_user_id = request.form.get("user_id")
        team_name = request.form.get("team_name")
        player_ids = request.form.getlist("player_ids")
        if not player_ids and request.form.get("player_ids_csv"):
            player_ids = [
                pid.strip()
                for pid in request.form.get("player_ids_csv", "").split(",")
                if pid.strip()
            ]

    try:
        user_id = int(raw_user_id)
    except (TypeError, ValueError) as exc:
        raise ValidationError("A valid user_id is required.") from exc

    team = get_repo().create_team(user_id, team_name, player_ids=player_ids)
    return jsonify({"message": "Fantasy team created successfully.", "team": team}), 201


@team_bp.post("/api/teams/<int:team_id>/players")
def add_player_to_team(team_id):
    data = get_request_data()
    team = get_repo().add_player_to_team(team_id, data.get("player_id"))
    return jsonify({"message": "Player added to fantasy team.", "team": team}), 200


@team_bp.delete("/api/teams/<int:team_id>/players/<player_id>")
@team_bp.post("/api/teams/<int:team_id>/players/<player_id>/delete")
def remove_player_from_team(team_id, player_id):
    team = get_repo().remove_player_from_team(team_id, player_id)
    return jsonify({"message": "Player removed from fantasy team.", "team": team}), 200
