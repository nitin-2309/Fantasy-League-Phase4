import os
from pathlib import Path
from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from config import Config
from database.connection import DatabaseError
from database.repository import (
    ConflictError,
    FantasyRepository,
    NotFoundError,
    ValidationError,
)
from routes import register_blueprints


BASE_DIR = Path(__file__).resolve().parent


def create_app(db_name=None, init_db=True, seed_sample_players=None, client=None):
    app = Flask(
        __name__,
        static_folder=str(BASE_DIR / "public"),
        static_url_path="/public",
    )
    app.config.from_object(Config)

    repo = FantasyRepository(db_name=db_name, client=client)
    if init_db:
        repo.initialize(seed_sample_players=seed_sample_players)

    app.extensions["fantasy_repo"] = repo
    register_blueprints(app)
    register_error_handlers(app)
    return app


def register_error_handlers(app):
    @app.errorhandler(ValidationError)
    def handle_validation_error(err):
        return jsonify({"error": str(err), "status": 400}), 400

    @app.errorhandler(NotFoundError)
    def handle_not_found_error(err):
        return jsonify({"error": str(err), "status": 404}), 404

    @app.errorhandler(ConflictError)
    def handle_conflict_error(err):
        return jsonify({"error": str(err), "status": 409}), 409

    @app.errorhandler(DatabaseError)
    def handle_database_error(err):
        return jsonify({"error": str(err), "status": 500}), 500

    @app.errorhandler(HTTPException)
    def handle_http_exception(err):
        return jsonify({"error": err.description, "status": err.code}), err.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(err):
        return jsonify({"error": f"Internal server error: {err}", "status": 500}), 500


if __name__ == "__main__":
    application = create_app()
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    application.run(host="0.0.0.0", port=port, debug=debug)
