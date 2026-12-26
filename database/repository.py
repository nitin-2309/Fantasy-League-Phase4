from datetime import datetime, timezone
import re
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError

from config import Config
from database.connection import DatabaseError, get_database, init_indexes, ping_database
from fantasy_team.fantasy_team import FantasyTeam
from league_engine.league_engine import LeagueEngine
from player_catalog.player import Player
from player_catalog.player_catalog import PlayerCatalog
from player_catalog.sample_players import sample_players
from points_calculation.points_calculation import PointsCalculator
from points_calculation.scoring_rule import ScoringRule


class ValidationError(ValueError):
    """Raised when request data fails validation."""


class NotFoundError(LookupError):
    """Raised when a requested resource does not exist."""


class ConflictError(ValueError):
    """Raised when a resource already exists or conflicts with existing state."""


EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STAT_FIELDS = ("runs", "fours", "sixes", "wickets", "catches", "stumpings", "run_outs")


def validate_stats_payload(raw_stats):
    if not isinstance(raw_stats, dict):
        raise ValidationError("Statistics payload must be a JSON object.")

    cleaned = {}
    for field in STAT_FIELDS:
        val = raw_stats.get(field, 0)
        if val is None or val == "":
            val = 0
        if isinstance(val, (bool, float)):
            raise ValidationError(f"Invalid value for '{field}': must be a whole number.")
        try:
            int_val = int(val)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"Invalid integer value for '{field}'.") from exc
        if int_val < 0:
            raise ValidationError(f"'{field}' cannot be negative.")
        cleaned[field] = int_val

    played_raw = raw_stats.get("played", True)
    if isinstance(played_raw, bool):
        cleaned["played"] = played_raw
    elif isinstance(played_raw, str):
        cleaned["played"] = played_raw.strip().lower() in ("true", "1", "yes", "on")
    else:
        cleaned["played"] = bool(played_raw)

    return cleaned


class FantasyRepository:
    MAX_SEASON_ROUNDS = 5

    def __init__(self, uri=None, db_name=None, client=None):
        self.uri = uri
        self.db_name = db_name
        self.client = client

    def _db(self):
        return get_database(uri=self.uri, db_name=self.db_name, client=self.client)

    def ping(self):
        return ping_database(uri=self.uri, db_name=self.db_name, client=self.client)

    def _next_sequence(self, name):
        doc = self._db().counters.find_one_and_update(
            {"_id": name},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return int(doc["seq"])

    def initialize(self, seed_sample_players=None):
        init_indexes(uri=self.uri, db_name=self.db_name, client=self.client)
        should_seed = (
            Config.AUTO_SEED_SAMPLE_PLAYERS
            if seed_sample_players is None
            else seed_sample_players
        )
        db = self._db()
        try:
            if db.scoring_rules.count_documents({}) == 0:
                db.scoring_rules.insert_many(
                    [
                        {"event_name": event_name, "points": pts}
                        for event_name, pts in ScoringRule.DEFAULT_POINTS.items()
                    ]
                )

            if should_seed and db.players.count_documents({}) == 0:
                db.players.insert_many([p.to_dict() for p in sample_players])
        except PyMongoError as exc:
            raise DatabaseError(f"Database error during initialization: {exc}") from exc

    def load_engine(self):
        try:
            db = self._db()

            rule_docs = list(db.scoring_rules.find({}, {"_id": 0}))
            rules_dict = (
                {r["event_name"]: r["points"] for r in rule_docs}
                if rule_docs
                else dict(ScoringRule.DEFAULT_POINTS)
            )
            scoring_rule = ScoringRule(rules_dict)

            catalog = PlayerCatalog()
            for row in db.players.find({}, {"_id": 0}).sort("player_id", 1):
                catalog.add_player(
                    Player(
                        row["player_id"],
                        row["name"],
                        row["country"],
                        row["team"],
                        row["role"],
                        row["batting_style"],
                        row["bowling_style"],
                        row["status"],
                    )
                )

            calculator = PointsCalculator(scoring_rule)
            round_order = {
                r["round_name_lower"]: r["round_id"]
                for r in db.rounds.find({}, {"_id": 0})
            }
            stat_docs = list(db.player_statistics.find({}, {"_id": 0}))
            stat_docs.sort(key=lambda d: round_order.get(d["round_name_lower"], 0))
            for row in stat_docs:
                stats = {
                    "runs": row["runs"],
                    "fours": row["fours"],
                    "sixes": row["sixes"],
                    "wickets": row["wickets"],
                    "catches": row["catches"],
                    "stumpings": row["stumpings"],
                    "run_outs": row["run_outs"],
                    "played": row["played"],
                }
                calculator.record_round_player(row["round_name"], row["player_id"], stats)

            engine = LeagueEngine(catalog, scoring_rule, calculator)
            users_by_id = {
                u["user_id"]: u["username"]
                for u in db.users.find({}, {"_id": 0, "user_id": 1, "username": 1})
            }
            for row in db.fantasy_teams.find({}, {"_id": 0}).sort("team_id", 1):
                username = users_by_id.get(row["user_id"])
                if not username:
                    continue
                team_obj = engine.register_team(row["team_name"], username)
                for pid in row.get("player_ids", []):
                    player_obj = catalog.get_player(pid)
                    if player_obj is not None:
                        team_obj.add_player(player_obj)

            return engine
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while loading league engine: {exc}") from exc

    # ------------------------------------------------------------------
    # USERS
    # ------------------------------------------------------------------

    def register_user(self, username, email):
        username = (username or "").strip()
        email = (email or "").strip()

        if not username:
            raise ValidationError("Username cannot be empty.")
        if len(username) < 2 or len(username) > 100:
            raise ValidationError("Username must be between 2 and 100 characters.")
        if not email or not EMAIL_REGEX.match(email):
            raise ValidationError("A valid email address is required.")

        db = self._db()
        try:
            existing = db.users.find_one(
                {
                    "$or": [
                        {"username_lower": username.lower()},
                        {"email_lower": email.lower()},
                    ]
                }
            )
            if existing:
                if existing["username_lower"] == username.lower():
                    raise ConflictError(f"Username '{username}' is already registered.")
                raise ConflictError(f"Email '{email}' is already registered.")

            user_id = self._next_sequence("users")
            now_iso = datetime.now(timezone.utc).isoformat()
            doc = {
                "user_id": user_id,
                "username": username,
                "username_lower": username.lower(),
                "email": email,
                "email_lower": email.lower(),
                "created_at": now_iso,
            }
            db.users.insert_one(doc)
            return self._serialize_user(doc)
        except DuplicateKeyError as exc:
            raise ConflictError("Username or email is already registered.") from exc
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while registering user: {exc}") from exc

    def get_all_users(self):
        try:
            db = self._db()
            teams_by_user = {
                t["user_id"]: t
                for t in db.fantasy_teams.find({}, {"_id": 0, "user_id": 1, "team_id": 1, "team_name": 1})
            }
            users = list(db.users.find({}, {"_id": 0}).sort("user_id", 1))
            return [self._serialize_user(u, teams_by_user.get(u["user_id"])) for u in users]
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while fetching users: {exc}") from exc

    def get_user(self, user_id):
        try:
            db = self._db()
            user = db.users.find_one({"user_id": int(user_id)}, {"_id": 0})
            if user is None:
                raise NotFoundError(f"User ID {user_id} not found.")
            team = db.fantasy_teams.find_one(
                {"user_id": user["user_id"]}, {"_id": 0, "team_id": 1, "team_name": 1}
            )
            return self._serialize_user(user, team)
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while fetching user: {exc}") from exc

    @staticmethod
    def _serialize_user(row, team=None):
        return {
            "user_id": row["user_id"],
            "username": row["username"],
            "email": row["email"],
            "created_at": row.get("created_at"),
            "team_id": team["team_id"] if team else None,
            "team_name": team["team_name"] if team else None,
        }

    # ------------------------------------------------------------------
    # PLAYERS (connected to Player & PlayerCatalog)
    # ------------------------------------------------------------------

    def get_all_players(self):
        engine = self.load_engine()
        return [p.to_dict() for p in engine.catalog.get_all_players()]

    def get_player(self, player_id):
        clean_id = (player_id or "").strip().upper()
        if not clean_id:
            raise ValidationError("Player ID cannot be empty.")
        engine = self.load_engine()
        player = engine.catalog.get_player(clean_id)
        if player is None:
            raise NotFoundError(f"Player ID '{clean_id}' not found.")
        return player.to_dict()

    def add_player(self, data):
        if not isinstance(data, dict):
            raise ValidationError("Player payload must be a JSON object.")

        player_id = (data.get("player_id") or "").strip().upper()
        name = (data.get("name") or "").strip()
        country = (data.get("country") or "").strip()
        team = (data.get("team") or "").strip()
        role = (data.get("role") or "").strip()
        batting_style = (data.get("batting_style") or "").strip()
        bowling_style = (data.get("bowling_style") or "None").strip() or "None"
        status = (data.get("status") or "Active").strip() or "Active"

        if not player_id or not re.match(r"^[A-Z0-9_-]{2,20}$", player_id):
            raise ValidationError(
                "Player ID must be 2-20 alphanumeric characters (e.g. P031)."
            )
        if not name or not country or not team or not role or not batting_style:
            raise ValidationError(
                "Name, country, team, role, and batting style are required."
            )

        engine = self.load_engine()
        player = Player(
            player_id, name, country, team, role, batting_style, bowling_style, status
        )
        try:
            engine.catalog.add_player(player)
        except ValueError as exc:
            raise ConflictError(str(exc)) from exc

        try:
            self._db().players.insert_one(player.to_dict())
            return player.to_dict()
        except DuplicateKeyError as exc:
            raise ConflictError("Player ID already exists.") from exc
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while adding player: {exc}") from exc

    def remove_player(self, player_id):
        clean_id = (player_id or "").strip().upper()
        if not clean_id:
            raise ValidationError("Player ID cannot be empty.")

        engine = self.load_engine()
        if engine.catalog.get_player(clean_id) is None:
            raise NotFoundError(f"Player ID '{clean_id}' not found.")

        db = self._db()
        try:
            if db.fantasy_teams.count_documents({"player_ids": clean_id}) > 0:
                raise ConflictError(
                    f"Cannot remove player '{clean_id}' because they are selected in a fantasy team."
                )
            db.players.delete_one({"player_id": clean_id})
            engine.catalog.remove_player(clean_id)
            return True
        except ConflictError:
            raise
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while removing player: {exc}") from exc

    # ------------------------------------------------------------------
    # FANTASY TEAMS (connected to FantasyTeam & LeagueEngine)
    # ------------------------------------------------------------------

    def get_all_teams(self):
        engine = self.load_engine()
        db = self._db()
        users_by_id = {
            u["user_id"]: u["username"]
            for u in db.users.find({}, {"_id": 0, "user_id": 1, "username": 1})
        }
        rows = list(db.fantasy_teams.find({}, {"_id": 0}).sort("team_id", 1))

        result = []
        for row in rows:
            username = users_by_id.get(row["user_id"], "")
            team_obj = engine.get_team(username)
            total_points = engine.calculate_team_points(team_obj) if team_obj else 0
            players = [p.to_dict() for p in team_obj.get_players()] if team_obj else []
            result.append(
                {
                    "team_id": row["team_id"],
                    "team_name": row["team_name"],
                    "user_id": row["user_id"],
                    "username": username,
                    "player_count": len(players),
                    "max_players": FantasyTeam.MAX_PLAYERS,
                    "total_points": total_points,
                    "players": players,
                }
            )
        return result

    def get_team_details(self, team_id):
        db = self._db()
        try:
            row = db.fantasy_teams.find_one({"team_id": int(team_id)}, {"_id": 0})
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while fetching team: {exc}") from exc

        if row is None:
            raise NotFoundError(f"Fantasy team ID {team_id} not found.")

        user = self.get_user(row["user_id"])
        engine = self.load_engine()
        team_obj = engine.get_team(user["username"])
        rounds = engine.points_calculator.get_rounds()
        players_detail = []
        for player in team_obj.get_players():
            round_pts = {
                r: engine.points_calculator.get_player_round_points(r, player.player_id)
                for r in rounds
            }
            p_dict = player.to_dict()
            p_dict["total_points"] = engine.points_calculator.get_player_total_points(
                player.player_id
            )
            p_dict["round_points"] = round_pts
            players_detail.append(p_dict)

        return {
            "team_id": row["team_id"],
            "team_name": row["team_name"],
            "user_id": row["user_id"],
            "username": user["username"],
            "player_count": team_obj.get_team_size(),
            "max_players": FantasyTeam.MAX_PLAYERS,
            "total_points": engine.calculate_team_points(team_obj),
            "players": players_detail,
            "rounds": rounds,
        }

    def create_team(self, user_id, team_name, player_ids=None):
        team_name = (team_name or "").strip()
        if not team_name:
            raise ValidationError("Team name cannot be empty.")

        user = self.get_user(user_id)
        engine = self.load_engine()

        if player_ids is not None:
            if not isinstance(player_ids, list):
                raise ValidationError("player_ids must be a list.")
            if len(player_ids) == 0:
                raise ValidationError(
                    f"Select at least 1 player (maximum {FantasyTeam.MAX_PLAYERS})."
                )
            if len(player_ids) > FantasyTeam.MAX_PLAYERS:
                raise ValidationError(
                    f"Fantasy team cannot have more than {FantasyTeam.MAX_PLAYERS} players."
                )

        try:
            engine.register_team(team_name, user["username"])
        except ValueError as exc:
            msg = str(exc)
            if "already" in msg.lower():
                raise ConflictError(msg) from exc
            raise ValidationError(msg) from exc

        cleaned_ids = []
        if player_ids:
            for pid in player_ids:
                clean_pid = str(pid).strip().upper()
                if not clean_pid:
                    raise ValidationError("Player ID cannot be empty.")
                try:
                    engine.add_player_to_team(user["username"], clean_pid)
                except ValueError as exc:
                    msg = str(exc)
                    if "already selected" in msg.lower():
                        raise ValidationError(msg) from exc
                    if "does not exist" in msg.lower():
                        raise NotFoundError(msg) from exc
                    raise ValidationError(msg) from exc
                cleaned_ids.append(clean_pid)

        db = self._db()
        try:
            team_id = self._next_sequence("fantasy_teams")
            db.fantasy_teams.insert_one(
                {
                    "team_id": team_id,
                    "user_id": user["user_id"],
                    "team_name": team_name,
                    "team_name_lower": team_name.lower(),
                    "player_ids": cleaned_ids,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            return self.get_team_details(team_id)
        except DuplicateKeyError as exc:
            raise ConflictError("User already has a team or team name is taken.") from exc
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while creating team: {exc}") from exc

    def add_player_to_team(self, team_id, player_id):
        clean_pid = (player_id or "").strip().upper()
        if not clean_pid:
            raise ValidationError("Player ID cannot be empty.")

        details = self.get_team_details(team_id)
        engine = self.load_engine()

        try:
            engine.add_player_to_team(details["username"], clean_pid)
        except ValueError as exc:
            msg = str(exc)
            if "does not exist" in msg.lower():
                raise NotFoundError(msg) from exc
            raise ValidationError(msg) from exc

        try:
            self._db().fantasy_teams.update_one(
                {"team_id": int(team_id)},
                {"$addToSet": {"player_ids": clean_pid}},
            )
            return self.get_team_details(team_id)
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while adding player to team: {exc}") from exc

    def remove_player_from_team(self, team_id, player_id):
        clean_pid = (player_id or "").strip().upper()
        if not clean_pid:
            raise ValidationError("Player ID cannot be empty.")

        details = self.get_team_details(team_id)
        engine = self.load_engine()

        try:
            engine.remove_player_from_team(details["username"], clean_pid)
        except ValueError as exc:
            raise NotFoundError(str(exc)) from exc

        try:
            self._db().fantasy_teams.update_one(
                {"team_id": int(team_id)},
                {"$pull": {"player_ids": clean_pid}},
            )
            return self.get_team_details(team_id)
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while removing player from team: {exc}") from exc

    # ------------------------------------------------------------------
    # ROUND STATISTICS & POINTS CALCULATION
    # ------------------------------------------------------------------

    def _ensure_round(self, round_name):
        db = self._db()
        existing = db.rounds.find_one({"round_name_lower": round_name.lower()}, {"_id": 0})
        if existing:
            return existing
        round_id = self._next_sequence("rounds")
        doc = {
            "round_id": round_id,
            "round_name": round_name,
            "round_name_lower": round_name.lower(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        db.rounds.insert_one(doc)
        return doc

    def record_player_stats(self, round_name, player_id, raw_stats):
        round_name = (round_name or "").strip()
        clean_pid = (player_id or "").strip().upper()
        if not round_name:
            raise ValidationError("Round name cannot be empty.")
        if not clean_pid:
            raise ValidationError("Player ID cannot be empty.")

        stats = validate_stats_payload(raw_stats)
        engine = self.load_engine()

        if engine.catalog.get_player(clean_pid) is None:
            raise NotFoundError(f"Player ID '{clean_pid}' does not exist in catalog.")

        try:
            points = engine.record_player_performance(round_name, clean_pid, stats)
        except ValueError as exc:
            msg = str(exc)
            if "already recorded" in msg.lower():
                raise ConflictError(msg) from exc
            raise ValidationError(msg) from exc

        db = self._db()
        try:
            round_doc = self._ensure_round(round_name)
            db.player_statistics.insert_one(
                {
                    "player_id": clean_pid,
                    "round_id": round_doc["round_id"],
                    "round_name": round_doc["round_name"],
                    "round_name_lower": round_doc["round_name_lower"],
                    "runs": stats["runs"],
                    "fours": stats["fours"],
                    "sixes": stats["sixes"],
                    "wickets": stats["wickets"],
                    "catches": stats["catches"],
                    "stumpings": stats["stumpings"],
                    "run_outs": stats["run_outs"],
                    "played": stats["played"],
                    "points": points,
                }
            )
            return {
                "round_name": round_doc["round_name"],
                "player_id": clean_pid,
                "stats": stats,
                "points": points,
                "breakdown": self.build_points_breakdown(engine.scoring_rule, stats, points),
            }
        except DuplicateKeyError as exc:
            raise ConflictError(
                f"Player '{clean_pid}' already recorded in round '{round_name}'."
            ) from exc
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while recording statistics: {exc}") from exc

    def simulate_round(self, round_name):
        round_name = (round_name or "").strip()
        if not round_name:
            raise ValidationError("Round name cannot be empty.")

        engine = self.load_engine()
        try:
            results = engine.simulate_round(round_name)
        except ValueError as exc:
            msg = str(exc)
            if "already recorded" in msg.lower():
                raise ConflictError(msg) from exc
            raise ValidationError(msg) from exc

        db = self._db()
        try:
            round_doc = self._ensure_round(round_name)
            docs = [
                {
                    "player_id": player.player_id,
                    "round_id": round_doc["round_id"],
                    "round_name": round_doc["round_name"],
                    "round_name_lower": round_doc["round_name_lower"],
                    "runs": stats["runs"],
                    "fours": stats["fours"],
                    "sixes": stats["sixes"],
                    "wickets": stats["wickets"],
                    "catches": stats["catches"],
                    "stumpings": stats["stumpings"],
                    "run_outs": stats["run_outs"],
                    "played": stats["played"],
                    "points": pts,
                }
                for player, stats, pts in results
            ]
            if docs:
                db.player_statistics.insert_many(docs)

            self._last_archived_season = self.complete_season_if_needed()

            return [
                {
                    "player_id": player.player_id,
                    "player_name": player.name,
                    "role": player.role,
                    "stats": stats,
                    "points": pts,
                }
                for player, stats, pts in results
            ]
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while simulating round: {exc}") from exc

    def get_round_statistics(self, round_name=None):
        try:
            db = self._db()
            players_map = {
                p["player_id"]: p
                for p in db.players.find({}, {"_id": 0, "player_id": 1, "name": 1, "role": 1})
            }
            query = {"round_name_lower": round_name.strip().lower()} if round_name else {}
            docs = list(db.player_statistics.find(query, {"_id": 0}))
            docs.sort(
                key=lambda d: (
                    -d.get("round_id", 0),
                    -d.get("points", 0),
                    players_map.get(d["player_id"], {}).get("name", ""),
                )
            )
            return [
                {
                    "round_name": d["round_name"],
                    "player_id": d["player_id"],
                    "player_name": players_map.get(d["player_id"], {}).get("name", ""),
                    "role": players_map.get(d["player_id"], {}).get("role", ""),
                    "runs": d["runs"],
                    "fours": d["fours"],
                    "sixes": d["sixes"],
                    "wickets": d["wickets"],
                    "catches": d["catches"],
                    "stumpings": d["stumpings"],
                    "run_outs": d["run_outs"],
                    "played": d["played"],
                    "points": d["points"],
                }
                for d in docs
            ]
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while fetching round statistics: {exc}") from exc

    def get_rounds(self):
        try:
            return list(
                self._db()
                .rounds.find({}, {"_id": 0, "round_id": 1, "round_name": 1})
                .sort("round_id", 1)
            )
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while fetching rounds: {exc}") from exc

    def calculate_points_preview(self, raw_stats):
        stats = validate_stats_payload(raw_stats)
        engine = self.load_engine()
        total = engine.points_calculator.calculate_player_points(stats)
        return {
            "stats": stats,
            "total_points": total,
            "breakdown": self.build_points_breakdown(engine.scoring_rule, stats, total),
        }

    @staticmethod
    def build_points_breakdown(scoring_rule, stats, total_points):
        runs = stats.get("runs", 0)
        fifty_pts = scoring_rule.get_rule("fifty") if 50 <= runs < 100 else 0
        hundred_pts = scoring_rule.get_rule("hundred") if runs >= 100 else 0
        duck_pts = scoring_rule.get_rule("duck") if (runs == 0 and stats.get("played", False)) else 0

        return {
            "runs": {
                "count": runs,
                "rule": scoring_rule.get_rule("run"),
                "points": runs * scoring_rule.get_rule("run"),
            },
            "fours": {
                "count": stats.get("fours", 0),
                "rule": scoring_rule.get_rule("four"),
                "points": stats.get("fours", 0) * scoring_rule.get_rule("four"),
            },
            "sixes": {
                "count": stats.get("sixes", 0),
                "rule": scoring_rule.get_rule("six"),
                "points": stats.get("sixes", 0) * scoring_rule.get_rule("six"),
            },
            "wickets": {
                "count": stats.get("wickets", 0),
                "rule": scoring_rule.get_rule("wicket"),
                "points": stats.get("wickets", 0) * scoring_rule.get_rule("wicket"),
            },
            "catches": {
                "count": stats.get("catches", 0),
                "rule": scoring_rule.get_rule("catch"),
                "points": stats.get("catches", 0) * scoring_rule.get_rule("catch"),
            },
            "stumpings": {
                "count": stats.get("stumpings", 0),
                "rule": scoring_rule.get_rule("stumping"),
                "points": stats.get("stumpings", 0) * scoring_rule.get_rule("stumping"),
            },
            "run_outs": {
                "count": stats.get("run_outs", 0),
                "rule": scoring_rule.get_rule("run_out"),
                "points": stats.get("run_outs", 0) * scoring_rule.get_rule("run_out"),
            },
            "fifty_bonus": fifty_pts,
            "hundred_bonus": hundred_pts,
            "duck_penalty": duck_pts,
            "total_points": total_points,
        }

    # ------------------------------------------------------------------
    # LEADERBOARD & DASHBOARD (connected to LeagueEngine)
    # ------------------------------------------------------------------

    def get_leaderboard(self, round_name=None):
        engine = self.load_engine()
        if round_name:
            standings = engine.generate_round_leaderboard(round_name.strip())
        else:
            standings = engine.generate_leaderboard()

        db = self._db()
        users_by_id = {
            u["user_id"]: u["username"]
            for u in db.users.find({}, {"_id": 0, "user_id": 1, "username": 1})
        }
        team_id_map = {
            users_by_id.get(t["user_id"]): t["team_id"]
            for t in db.fantasy_teams.find({}, {"_id": 0, "user_id": 1, "team_id": 1})
        }

        ranked = []
        last_points = None
        current_rank = 0
        for idx, (team, points) in enumerate(standings, start=1):
            if points != last_points:
                current_rank = idx
                last_points = points
            ranked.append(
                {
                    "rank": current_rank,
                    "team_id": team_id_map.get(team.user_name),
                    "team_name": team.team_name,
                    "username": team.user_name,
                    "player_count": team.get_team_size(),
                    "points": points,
                }
            )
        return ranked

    def get_season_history(self):
        try:
            return list(
                self._db()
                .season_history.find({}, {"_id": 0})
                .sort("season_number", -1)
            )
        except PyMongoError as exc:
            raise DatabaseError(f"Database error while fetching season history: {exc}") from exc

    def complete_season_if_needed(self):
        db = self._db()
        rounds = self.get_rounds()
        if len(rounds) < self.MAX_SEASON_ROUNDS:
            return None

        standings = self.get_leaderboard()
        winners = []
        if standings:
            highest = standings[0]["points"]
            winners = [
                {
                    "team_name": row["team_name"],
                    "username": row["username"],
                    "points": row["points"],
                }
                for row in standings
                if row["points"] == highest
            ]

        season_number = self._next_sequence("seasons")
        archived = {
            "season_number": season_number,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "rounds_played": len(rounds),
            "round_names": [r["round_name"] for r in rounds],
            "winners": winners,
            "participants": standings,
        }
        db.season_history.insert_one(dict(archived))

        # Reset active match to Round 0 and automatically delete selected team players/teams
        db.player_statistics.delete_many({})
        db.rounds.delete_many({})
        db.fantasy_teams.delete_many({})
        return archived

    def pop_last_archived_season(self):
        archived = getattr(self, "_last_archived_season", None)
        self._last_archived_season = None
        return archived

    def get_dashboard_summary(self):
        engine = self.load_engine()
        users = self.get_all_users()
        rounds = self.get_rounds()
        leaderboard = self.get_leaderboard()
        current_round = rounds[-1]["round_name"] if rounds else "Round 0"
        top_performers = (
            self.get_round_statistics(round_name=current_round)[:3]
            if rounds
            else []
        )
        return {
            "total_users": len(users),
            "total_players": len(engine.catalog.get_all_players()),
            "total_teams": len(engine.get_all_teams()),
            "total_rounds": len(rounds),
            "max_rounds": self.MAX_SEASON_ROUNDS,
            "current_round": current_round,
            "max_team_size": FantasyTeam.MAX_PLAYERS,
            "scoring_rules": engine.scoring_rule.rules,
            "leaderboard_preview": leaderboard[:5],
            "top_performers": top_performers,
            "total_seasons_completed": self._db().season_history.count_documents({}),
        }

    def get_player_history(self, player_id):
        player = self.get_player(player_id)
        clean_id = player["player_id"]
        engine = self.load_engine()
        rounds = engine.points_calculator.get_rounds()
        history = []
        for r in rounds:
            stats = engine.points_calculator.round_stats.get(r, {}).get(clean_id)
            if stats is not None:
                pts = engine.points_calculator.get_player_round_points(r, clean_id)
                history.append({"round_name": r, "stats": stats, "points": pts})
        return {
            "player": player,
            "total_points": engine.points_calculator.get_player_total_points(clean_id),
            "history": history,
        }

    def setup_demo_league(self):
        self.initialize(seed_sample_players=True)
        existing_teams = self.get_all_teams()
        created_teams = 0

        if not existing_teams:
            demo_entries = [
                ("Aarav", "aarav@cricketleague.in", "Royal Strikers", ["P001", "P002", "P003", "P004", "P005"]),
                ("Diya", "diya@cricketleague.in", "Mumbai Titans", ["P006", "P007", "P008", "P009", "P010"]),
                ("Vikram", "vikram@cricketleague.in", "Chennai Kings", ["P011", "P012", "P013", "P014", "P015"]),
            ]
            existing_users = {u["username"].lower(): u for u in self.get_all_users()}
            for username, email, team_name, player_ids in demo_entries:
                user = existing_users.get(username.lower())
                if user is None:
                    user = self.register_user(username, email)
                self.create_team(user["user_id"], team_name, player_ids=player_ids)
                created_teams += 1

        rounds = self.get_rounds()
        next_round_num = len(rounds) + 1
        round_name = f"Round {next_round_num}"
        while any(r["round_name"].lower() == round_name.lower() for r in rounds):
            next_round_num += 1
            round_name = f"Round {next_round_num}"

        sim_results = self.simulate_round(round_name)
        archived_season = self.pop_last_archived_season()
        return {
            "created_teams": created_teams,
            "round_name": round_name,
            "players_simulated": len(sim_results),
            "season_completed": archived_season is not None,
            "archived_season": archived_season,
            "summary": self.get_dashboard_summary(),
        }
