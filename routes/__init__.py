from routes.dashboard_routes import dashboard_bp
from routes.leaderboard_routes import leaderboard_bp
from routes.player_routes import player_bp
from routes.statistics_routes import statistics_bp
from routes.team_routes import team_bp
from routes.user_routes import user_bp


def register_blueprints(app):
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(player_bp)
    app.register_blueprint(team_bp)
    app.register_blueprint(statistics_bp)
    app.register_blueprint(leaderboard_bp)
