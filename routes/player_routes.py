from flask import Blueprint, jsonify

from routes.helpers import get_repo, get_request_data, serve_html

player_bp = Blueprint("players", __name__)


@player_bp.get("/players")
def players_page():
    return serve_html("players.html")


@player_bp.get("/api/players")
def list_players():
    players = get_repo().get_all_players()
    return jsonify({"players": players}), 200


@player_bp.get("/api/players/<player_id>")
def get_player(player_id):
    player = get_repo().get_player(player_id)
    return jsonify({"player": player}), 200


@player_bp.get("/api/players/<player_id>/history")
def get_player_history(player_id):
    data = get_repo().get_player_history(player_id)
    return jsonify(data), 200


@player_bp.post("/api/players")
def add_player():
    data = get_request_data()
    player = get_repo().add_player(data)
    return jsonify({"message": "Player added successfully.", "player": player}), 201


@player_bp.delete("/api/players/<player_id>")
@player_bp.post("/api/players/<player_id>/delete")
def remove_player(player_id):
    get_repo().remove_player(player_id)
    return jsonify({"message": f"Player '{player_id.upper()}' removed successfully."}), 200
