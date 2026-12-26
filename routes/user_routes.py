from flask import Blueprint, jsonify

from routes.helpers import get_repo, get_request_data, serve_html

user_bp = Blueprint("users", __name__)


@user_bp.get("/users")
def users_page():
    return serve_html("users.html")


@user_bp.get("/api/users")
def list_users():
    users = get_repo().get_all_users()
    return jsonify({"users": users}), 200


@user_bp.get("/api/users/<int:user_id>")
def get_user(user_id):
    user = get_repo().get_user(user_id)
    return jsonify({"user": user}), 200


@user_bp.post("/api/users")
def register_user():
    data = get_request_data()
    user = get_repo().register_user(data.get("username"), data.get("email"))
    return jsonify({"message": "User registered successfully.", "user": user}), 201
