import unittest
import mongomock

from app import create_app
from config import Config


class TestFlaskRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mongo_client = mongomock.MongoClient()
        cls.app = create_app(
            db_name=Config.MONGO_TEST_DB_NAME,
            init_db=True,
            seed_sample_players=True,
            client=cls.mongo_client,
        )
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

    def setUp(self):
        db = self.mongo_client[Config.MONGO_TEST_DB_NAME]
        for name in ("player_statistics", "rounds", "fantasy_teams", "users", "season_history", "counters"):
            db[name].delete_many({})
        db.players.delete_many({"player_id": {"$regex": "^PTEST"}})

    def test_app_starts_and_html_pages_load(self):
        pages = [
            "/",
            "/users",
            "/players",
            "/teams",
            "/create-team",
            "/team-details",
            "/statistics",
            "/points",
            "/leaderboard",
        ]
        for path in pages:
            with self.client.get(path) as resp:
                self.assertEqual(resp.status_code, 200, f"Failed loading {path}")
                self.assertIn(b"Fantasy League Points Calculator", resp.data)

    def test_dashboard_api_loads(self):
        resp = self.client.get("/api/dashboard")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["total_players"], 30)
        self.assertEqual(data["max_team_size"], 5)

    def test_user_registration_and_duplicate_rejection(self):
        resp = self.client.post(
            "/api/users", json={"username": "Alice", "email": "alice@example.com"}
        )
        self.assertEqual(resp.status_code, 201)
        dup = self.client.post(
            "/api/users", json={"username": "alice", "email": "other@example.com"}
        )
        self.assertEqual(dup.status_code, 409)

        invalid = self.client.post("/api/users", json={"username": "", "email": "bad"})
        self.assertEqual(invalid.status_code, 400)

    def test_player_catalog_crud_and_errors(self):
        resp = self.client.get("/api/players")
        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(len(resp.get_json()["players"]), 30)

        new_player = {
            "player_id": "PTEST1",
            "name": "Test Batter",
            "country": "India",
            "team": "Mumbai",
            "role": "Batsman",
            "batting_style": "Right Hand",
            "bowling_style": "None",
            "status": "Active",
        }
        add_resp = self.client.post("/api/players", json=new_player)
        self.assertEqual(add_resp.status_code, 201)

        dup_resp = self.client.post("/api/players", json=new_player)
        self.assertEqual(dup_resp.status_code, 409)

        missing_resp = self.client.get("/api/players/P99999")
        self.assertEqual(missing_resp.status_code, 404)

    def test_fantasy_team_creation_and_validations(self):
        user_resp = self.client.post(
            "/api/users", json={"username": "Bob", "email": "bob@example.com"}
        )
        user_id = user_resp.get_json()["user"]["user_id"]

        # Empty squad rejected
        empty_resp = self.client.post(
            "/api/teams",
            json={"user_id": user_id, "team_name": "Bob XI", "player_ids": []},
        )
        self.assertEqual(empty_resp.status_code, 400)

        # Too many players (>5) rejected
        too_many = self.client.post(
            "/api/teams",
            json={
                "user_id": user_id,
                "team_name": "Bob XI",
                "player_ids": ["P001", "P002", "P003", "P004", "P005", "P006"],
            },
        )
        self.assertEqual(too_many.status_code, 400)

        # Duplicate selection rejected
        dup_sel = self.client.post(
            "/api/teams",
            json={"user_id": user_id, "team_name": "Bob XI", "player_ids": ["P001", "P001"]},
        )
        self.assertEqual(dup_sel.status_code, 400)

        # Nonexistent player rejected
        missing_player = self.client.post(
            "/api/teams",
            json={"user_id": user_id, "team_name": "Bob XI", "player_ids": ["P9999"]},
        )
        self.assertEqual(missing_player.status_code, 404)

        # Valid team created
        ok_resp = self.client.post(
            "/api/teams",
            json={
                "user_id": user_id,
                "team_name": "Bob XI",
                "player_ids": ["P001", "P002", "P003"],
            },
        )
        self.assertEqual(ok_resp.status_code, 201)
        self.assertEqual(ok_resp.get_json()["team"]["player_count"], 3)

    def test_statistics_points_and_leaderboard_ties(self):
        u1 = self.client.post(
            "/api/users", json={"username": "UserOne", "email": "u1@example.com"}
        ).get_json()["user"]["user_id"]
        u2 = self.client.post(
            "/api/users", json={"username": "UserTwo", "email": "u2@example.com"}
        ).get_json()["user"]["user_id"]
        u3 = self.client.post(
            "/api/users", json={"username": "UserThree", "email": "u3@example.com"}
        ).get_json()["user"]["user_id"]

        self.client.post(
            "/api/teams", json={"user_id": u1, "team_name": "Alpha XI", "player_ids": ["P001"]}
        )
        self.client.post(
            "/api/teams", json={"user_id": u2, "team_name": "Beta XI", "player_ids": ["P002"]}
        )
        self.client.post(
            "/api/teams", json={"user_id": u3, "team_name": "Gamma XI", "player_ids": ["P003"]}
        )

        # Negative stats rejected
        neg_resp = self.client.post(
            "/api/statistics",
            json={"round_name": "Round 1", "player_id": "P001", "stats": {"runs": -5}},
        )
        self.assertEqual(neg_resp.status_code, 400)

        # Zero stats accepted where valid (did not play -> 0 pts)
        zero_resp = self.client.post(
            "/api/statistics",
            json={
                "round_name": "Round 1",
                "player_id": "P003",
                "stats": {"runs": 0, "wickets": 0, "played": False},
            },
        )
        self.assertEqual(zero_resp.status_code, 201)
        self.assertEqual(zero_resp.get_json()["result"]["points"], 0)

        # Tied scores: P001 and P002 both score 55 (55 + 10 fifty bonus = 65)
        self.client.post(
            "/api/statistics",
            json={"round_name": "Round 1", "player_id": "P001", "stats": {"runs": 55}},
        )
        self.client.post(
            "/api/statistics",
            json={"round_name": "Round 1", "player_id": "P002", "stats": {"runs": 55}},
        )

        lb_resp = self.client.get("/api/leaderboard")
        self.assertEqual(lb_resp.status_code, 200)
        lb = lb_resp.get_json()["leaderboard"]
        self.assertEqual(lb[0]["rank"], 1)
        self.assertEqual(lb[1]["rank"], 1)
        self.assertEqual(lb[0]["points"], 65)
        self.assertEqual(lb[1]["points"], 65)
        self.assertEqual(lb[2]["rank"], 3)
        self.assertEqual(lb[2]["points"], 0)

    def test_demo_matchday_setup(self):
        resp = self.client.post("/api/demo/setup")
        self.assertEqual(resp.status_code, 201)
        data = resp.get_json()
        self.assertEqual(data["created_teams"], 3)
        self.assertEqual(data["round_name"], "Round 1")
        self.assertEqual(data["players_simulated"], 15)
        self.assertEqual(data["summary"]["total_teams"], 3)

        hist_resp = self.client.get("/api/players/P001/history")
        self.assertEqual(hist_resp.status_code, 200)
        self.assertEqual(len(hist_resp.get_json()["history"]), 1)

    def test_five_round_season_resets_to_round_zero_and_archives_history(self):
        # Play rounds 1 to 4
        for idx in range(1, 5):
            r = self.client.post("/api/demo/setup")
            self.assertEqual(r.status_code, 201)
            body = r.get_json()
            self.assertFalse(body["season_completed"])
            self.assertEqual(body["round_name"], f"Round {idx}")

        # 5th round completes season, resets to Round 0, clears teams/players, archives history
        r5 = self.client.post("/api/demo/setup")
        self.assertEqual(r5.status_code, 201)
        b5 = r5.get_json()
        self.assertTrue(b5["season_completed"])
        self.assertEqual(b5["summary"]["current_round"], "Round 0")
        self.assertEqual(b5["summary"]["total_rounds"], 0)
        self.assertEqual(b5["summary"]["total_teams"], 0)
        self.assertEqual(b5["summary"]["total_users"], 3)
        self.assertEqual(b5["summary"]["total_players"], 30)

        lb = self.client.get("/api/leaderboard").get_json()
        self.assertEqual(lb["leaderboard"], [])
        self.assertEqual(len(lb["season_history"]), 1)
        season = lb["season_history"][0]
        self.assertEqual(season["rounds_played"], 5)
        self.assertGreaterEqual(len(season["winners"]), 1)
        self.assertEqual(len(season["participants"]), 3)


if __name__ == "__main__":
    unittest.main()
