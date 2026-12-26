import re
import psycopg

from config import Config
from database.connection import DatabaseError, db_connection, db_transaction, init_schema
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
    def __init__(self, dsn=None, db_name=None):
        self.dsn = dsn
        self.db_name = db_name

    def initialize(self, seed_sample_players=None):
        init_schema(dsn=self.dsn, db_name=self.db_name)
        should_seed = (
            Config.AUTO_SEED_SAMPLE_PLAYERS
            if seed_sample_players is None
            else seed_sample_players
        )
        with db_transaction(dsn=self.dsn, db_name=self.db_name) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS cnt FROM scoring_rules")
                if cur.fetchone()["cnt"] == 0:
                    for event_name, pts in ScoringRule.DEFAULT_POINTS.items():
                        cur.execute(
                            "INSERT INTO scoring_rules (event_name, points) VALUES (%s, %s)",
                            (event_name, pts),
                        )

                if should_seed:
                    cur.execute("SELECT COUNT(*) AS cnt FROM players")
                    if cur.fetchone()["cnt"] == 0:
                        for p in sample_players:
                            cur.execute(
                                """
                                INSERT INTO players (
                                    player_id, player_name, country, team,
                                    role, batting_style, bowling_style, status
                                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                                """,
                                (
                                    p.player_id,
                                    p.name,
                                    p.country,
                                    p.team,
                                    p.role,
                                    p.batting_style,
                                    p.bowling_style,
                                    p.status,
                                ),
                            )

    def load_engine(self):
        with db_connection(dsn=self.dsn, db_name=self.db_name) as conn:
            with conn.cursor() as cur:
                # 1. Scoring rules
                cur.execute("SELECT event_name, points FROM scoring_rules")
                rule_rows = cur.fetchall()
                rules_dict = (
                    {r["event_name"]: r["points"] for r in rule_rows}
                    if rule_rows
                    else dict(ScoringRule.DEFAULT_POINTS)
                )
                scoring_rule = ScoringRule(rules_dict)

                # 2. Player catalog
                catalog = PlayerCatalog()
                cur.execute(
                    """
                    SELECT player_id, player_name, country, team,
                           role, batting_style, bowling_style, status
                    FROM players
                    ORDER BY player_id
                    """
                )
                for row in cur.fetchall():
                    catalog.add_player(
                        Player(
                            row["player_id"],
                            row["player_name"],
                            row["country"],
                            row["team"],
                            row["role"],
                            row["batting_style"],
                            row["bowling_style"],
                            row["status"],
                        )
                    )

                # 3. Points calculator & round statistics
                calculator = PointsCalculator(scoring_rule)
                cur.execute(
                    """
                    SELECT r.round_name, ps.player_id, ps.runs, ps.fours, ps.sixes,
                           ps.wickets, ps.catches, ps.stumpings, ps.run_outs, ps.played
                    FROM player_statistics ps
                    JOIN rounds r ON r.round_id = ps.round_id
                    ORDER BY r.round_id, ps.stats_id
                    """
                )
                for row in cur.fetchall():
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

                # 4. LeagueEngine & FantasyTeams
                engine = LeagueEngine(catalog, scoring_rule, calculator)
                cur.execute(
                    """
                    SELECT ft.team_id, ft.team_name, u.username
                    FROM fantasy_teams ft
                    JOIN users u ON u.user_id = ft.user_id
                    ORDER BY ft.team_id
                    """
                )
                teams_by_id = {}
                for row in cur.fetchall():
                    team_obj = engine.register_team(row["team_name"], row["username"])
                    teams_by_id[row["team_id"]] = team_obj

                cur.execute("SELECT team_id, player_id FROM team_players ORDER BY team_id, player_id")
                for row in cur.fetchall():
                    team_obj = teams_by_id.get(row["team_id"])
                    player_obj = catalog.get_player(row["player_id"])
                    if team_obj is not None and player_obj is not None:
                        team_obj.add_player(player_obj)

                return engine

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

        try:
            with db_transaction(dsn=self.dsn, db_name=self.db_name) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT user_id, username, email
                        FROM users
                        WHERE LOWER(username) = LOWER(%s) OR LOWER(email) = LOWER(%s)
                        """,
                        (username, email),
                    )
                    existing = cur.fetchone()
                    if existing:
                        if existing["username"].lower() == username.lower():
                            raise ConflictError(f"Username '{username}' is already registered.")
                        raise ConflictError(f"Email '{email}' is already registered.")

                    cur.execute(
                        """
                        INSERT INTO users (username, email)
                        VALUES (%s, %s)
                        RETURNING user_id, username, email, created_at
                        """,
                        (username, email),
                    )
                    row = cur.fetchone()
                    return self._serialize_user(row)
        except psycopg.errors.UniqueViolation as exc:
            raise ConflictError("Username or email is already registered.") from exc
        except psycopg.Error as exc:
            raise DatabaseError(f"Database error while registering user: {exc}") from exc

    def get_all_users(self):
        with db_connection(dsn=self.dsn, db_name=self.db_name) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT u.user_id, u.username, u.email, u.created_at,
                           ft.team_id, ft.team_name
                    FROM users u
                    LEFT JOIN fantasy_teams ft ON ft.user_id = u.user_id
                    ORDER BY u.user_id
                    """
                )
                return [self._serialize_user(r) for r in cur.fetchall()]

    def get_user(self, user_id):
        with db_connection(dsn=self.dsn, db_name=self.db_name) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT u.user_id, u.username, u.email, u.created_at,
                           ft.team_id, ft.team_name
                    FROM users u
                    LEFT JOIN fantasy_teams ft ON ft.user_id = u.user_id
                    WHERE u.user_id = %s
                    """,
                    (user_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise NotFoundError(f"User ID {user_id} not found.")
                return self._serialize_user(row)

    @staticmethod
    def _serialize_user(row):
        return {
            "user_id": row["user_id"],
            "username": row["username"],
            "email": row["email"],
            "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
            "team_id": row.get("team_id"),
            "team_name": row.get("team_name"),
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
            with db_transaction(dsn=self.dsn, db_name=self.db_name) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO players (
                            player_id, player_name, country, team,
                            role, batting_style, bowling_style, status
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            player.player_id,
                            player.name,
                            player.country,
                            player.team,
                            player.role,
                            player.batting_style,
                            player.bowling_style,
                            player.status,
                        ),
                    )
            return player.to_dict()
        except psycopg.errors.UniqueViolation as exc:
            raise ConflictError("Player ID already exists.") from exc
        except psycopg.Error as exc:
            raise DatabaseError(f"Database error while adding player: {exc}") from exc

    def remove_player(self, player_id):
        clean_id = (player_id or "").strip().upper()
        if not clean_id:
            raise ValidationError("Player ID cannot be empty.")

        engine = self.load_engine()
        if engine.catalog.get_player(clean_id) is None:
            raise NotFoundError(f"Player ID '{clean_id}' not found.")

        try:
            with db_transaction(dsn=self.dsn, db_name=self.db_name) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT COUNT(*) AS cnt FROM team_players WHERE player_id = %s",
                        (clean_id,),
                    )
                    if cur.fetchone()["cnt"] > 0:
                        raise ConflictError(
                            f"Cannot remove player '{clean_id}' because they are selected in a fantasy team."
                        )
                    cur.execute("DELETE FROM players WHERE player_id = %s", (clean_id,))
            engine.catalog.remove_player(clean_id)
            return True
        except ConflictError:
            raise
        except psycopg.Error as exc:
            raise DatabaseError(f"Database error while removing player: {exc}") from exc

    # ------------------------------------------------------------------
    # FANTASY TEAMS (connected to FantasyTeam & LeagueEngine)
    # ------------------------------------------------------------------

    def get_all_teams(self):
        engine = self.load_engine()
        with db_connection(dsn=self.dsn, db_name=self.db_name) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ft.team_id, ft.team_name, u.user_id, u.username
                    FROM fantasy_teams ft
                    JOIN users u ON u.user_id = ft.user_id
                    ORDER BY ft.team_id
                    """
                )
                rows = cur.fetchall()

        result = []
        for row in rows:
            team_obj = engine.get_team(row["username"])
            total_points = engine.calculate_team_points(team_obj) if team_obj else 0
            players = [p.to_dict() for p in team_obj.get_players()] if team_obj else []
            result.append(
                {
                    "team_id": row["team_id"],
                    "team_name": row["team_name"],
                    "user_id": row["user_id"],
                    "username": row["username"],
                    "player_count": len(players),
                    "max_players": FantasyTeam.MAX_PLAYERS,
                    "total_points": total_points,
                    "players": players,
                }
            )
        return result

    def get_team_details(self, team_id):
        with db_connection(dsn=self.dsn, db_name=self.db_name) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ft.team_id, ft.team_name, u.user_id, u.username
                    FROM fantasy_teams ft
                    JOIN users u ON u.user_id = ft.user_id
                    WHERE ft.team_id = %s
                    """,
                    (team_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise NotFoundError(f"Fantasy team ID {team_id} not found.")

        engine = self.load_engine()
        team_obj = engine.get_team(row["username"])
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
            "username": row["username"],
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

        try:
            with db_transaction(dsn=self.dsn, db_name=self.db_name) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO fantasy_teams (user_id, team_name)
                        VALUES (%s, %s)
                        RETURNING team_id
                        """,
                        (user["user_id"], team_name),
                    )
                    team_id = cur.fetchone()["team_id"]
                    for pid in cleaned_ids:
                        cur.execute(
                            "INSERT INTO team_players (team_id, player_id) VALUES (%s, %s)",
                            (team_id, pid),
                        )
            return self.get_team_details(team_id)
        except psycopg.errors.UniqueViolation as exc:
            raise ConflictError("User already has a team or team name is taken.") from exc
        except psycopg.Error as exc:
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
            with db_transaction(dsn=self.dsn, db_name=self.db_name) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO team_players (team_id, player_id) VALUES (%s, %s)",
                        (team_id, clean_pid),
                    )
            return self.get_team_details(team_id)
        except psycopg.errors.UniqueViolation as exc:
            raise ConflictError("Player already selected in this team.") from exc
        except psycopg.Error as exc:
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

        with db_transaction(dsn=self.dsn, db_name=self.db_name) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM team_players WHERE team_id = %s AND player_id = %s",
                    (team_id, clean_pid),
                )
        return self.get_team_details(team_id)

    # ------------------------------------------------------------------
    # ROUND STATISTICS & POINTS CALCULATION
    # ------------------------------------------------------------------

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

        try:
            with db_transaction(dsn=self.dsn, db_name=self.db_name) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT round_id FROM rounds WHERE LOWER(round_name) = LOWER(%s)",
                        (round_name,),
                    )
                    round_row = cur.fetchone()
                    if round_row is None:
                        cur.execute(
                            "INSERT INTO rounds (round_name) VALUES (%s) RETURNING round_id",
                            (round_name,),
                        )
                        round_id = cur.fetchone()["round_id"]
                    else:
                        round_id = round_row["round_id"]

                    cur.execute(
                        """
                        INSERT INTO player_statistics (
                            player_id, round_id, runs, fours, sixes,
                            wickets, catches, stumpings, run_outs, played, points
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            clean_pid,
                            round_id,
                            stats["runs"],
                            stats["fours"],
                            stats["sixes"],
                            stats["wickets"],
                            stats["catches"],
                            stats["stumpings"],
                            stats["run_outs"],
                            stats["played"],
                            points,
                        ),
                    )
            return {
                "round_name": round_name,
                "player_id": clean_pid,
                "stats": stats,
                "points": points,
                "breakdown": self.build_points_breakdown(engine.scoring_rule, stats, points),
            }
        except psycopg.errors.UniqueViolation as exc:
            raise ConflictError(
                f"Player '{clean_pid}' already recorded in round '{round_name}'."
            ) from exc
        except psycopg.Error as exc:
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

        try:
            with db_transaction(dsn=self.dsn, db_name=self.db_name) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT round_id FROM rounds WHERE LOWER(round_name) = LOWER(%s)",
                        (round_name,),
                    )
                    round_row = cur.fetchone()
                    if round_row is None:
                        cur.execute(
                            "INSERT INTO rounds (round_name) VALUES (%s) RETURNING round_id",
                            (round_name,),
                        )
                        round_id = cur.fetchone()["round_id"]
                    else:
                        round_id = round_row["round_id"]

                    for player, stats, pts in results:
                        cur.execute(
                            """
                            INSERT INTO player_statistics (
                                player_id, round_id, runs, fours, sixes,
                                wickets, catches, stumpings, run_outs, played, points
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                player.player_id,
                                round_id,
                                stats["runs"],
                                stats["fours"],
                                stats["sixes"],
                                stats["wickets"],
                                stats["catches"],
                                stats["stumpings"],
                                stats["run_outs"],
                                stats["played"],
                                pts,
                            ),
                        )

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
        except psycopg.Error as exc:
            raise DatabaseError(f"Database error while simulating round: {exc}") from exc

    def get_round_statistics(self, round_name=None):
        with db_connection(dsn=self.dsn, db_name=self.db_name) as conn:
            with conn.cursor() as cur:
                if round_name:
                    cur.execute(
                        """
                        SELECT r.round_name, ps.player_id, p.player_name, p.role,
                               ps.runs, ps.fours, ps.sixes, ps.wickets,
                               ps.catches, ps.stumpings, ps.run_outs, ps.played, ps.points
                        FROM player_statistics ps
                        JOIN rounds r ON r.round_id = ps.round_id
                        JOIN players p ON p.player_id = ps.player_id
                        WHERE LOWER(r.round_name) = LOWER(%s)
                        ORDER BY ps.points DESC, p.player_name ASC
                        """,
                        (round_name.strip(),),
                    )
                else:
                    cur.execute(
                        """
                        SELECT r.round_name, ps.player_id, p.player_name, p.role,
                               ps.runs, ps.fours, ps.sixes, ps.wickets,
                               ps.catches, ps.stumpings, ps.run_outs, ps.played, ps.points
                        FROM player_statistics ps
                        JOIN rounds r ON r.round_id = ps.round_id
                        JOIN players p ON p.player_id = ps.player_id
                        ORDER BY r.round_id DESC, ps.points DESC, p.player_name ASC
                        """
                    )
                return list(cur.fetchall())

    def get_rounds(self):
        with db_connection(dsn=self.dsn, db_name=self.db_name) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT round_id, round_name FROM rounds ORDER BY round_id")
                return list(cur.fetchall())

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

        with db_connection(dsn=self.dsn, db_name=self.db_name) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ft.team_id, u.username
                    FROM fantasy_teams ft
                    JOIN users u ON u.user_id = ft.user_id
                    """
                )
                team_id_map = {r["username"]: r["team_id"] for r in cur.fetchall()}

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

    def get_dashboard_summary(self):
        engine = self.load_engine()
        users = self.get_all_users()
        rounds = self.get_rounds()
        leaderboard = self.get_leaderboard()
        return {
            "total_users": len(users),
            "total_players": len(engine.catalog.get_all_players()),
            "total_teams": len(engine.get_all_teams()),
            "total_rounds": len(rounds),
            "current_round": rounds[-1]["round_name"] if rounds else "No rounds played yet",
            "max_team_size": FantasyTeam.MAX_PLAYERS,
            "scoring_rules": engine.scoring_rule.rules,
            "leaderboard_preview": leaderboard[:5],
        }
