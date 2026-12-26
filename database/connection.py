from pymongo import ASCENDING, MongoClient
from pymongo.errors import PyMongoError

from config import Config


class DatabaseError(Exception):
    """Raised when a MongoDB connection or query error occurs."""


_CLIENT_CACHE = {}


def get_client(uri=None):
    target_uri = uri or Config.MONGO_URI
    if target_uri not in _CLIENT_CACHE:
        try:
            _CLIENT_CACHE[target_uri] = MongoClient(
                target_uri,
                serverSelectionTimeoutMS=5000,
            )
        except PyMongoError as exc:
            raise DatabaseError(f"Failed to initialize MongoDB client: {exc}") from exc
    return _CLIENT_CACHE[target_uri]


def get_database(uri=None, db_name=None, client=None):
    target_db = db_name or Config.MONGO_DB_NAME
    active_client = client or get_client(uri=uri)
    return active_client[target_db]


def ping_database(uri=None, db_name=None, client=None):
    try:
        db = get_database(uri=uri, db_name=db_name, client=client)
        db.command("ping")
        return True
    except PyMongoError as exc:
        raise DatabaseError(f"Failed to connect to MongoDB: {exc}") from exc


def init_indexes(uri=None, db_name=None, client=None):
    try:
        db = get_database(uri=uri, db_name=db_name, client=client)
        db.users.create_index([("user_id", ASCENDING)], unique=True)
        db.users.create_index([("username_lower", ASCENDING)], unique=True)
        db.users.create_index([("email_lower", ASCENDING)], unique=True)

        db.players.create_index([("player_id", ASCENDING)], unique=True)

        db.fantasy_teams.create_index([("team_id", ASCENDING)], unique=True)
        db.fantasy_teams.create_index([("user_id", ASCENDING)], unique=True)
        db.fantasy_teams.create_index([("team_name_lower", ASCENDING)], unique=True)

        db.rounds.create_index([("round_id", ASCENDING)], unique=True)
        db.rounds.create_index([("round_name_lower", ASCENDING)], unique=True)

        db.player_statistics.create_index(
            [("player_id", ASCENDING), ("round_name_lower", ASCENDING)],
            unique=True,
        )

        db.scoring_rules.create_index([("event_name", ASCENDING)], unique=True)
        db.season_history.create_index([("season_number", ASCENDING)], unique=True)
    except PyMongoError as exc:
        raise DatabaseError(f"Failed to initialize MongoDB indexes: {exc}") from exc
