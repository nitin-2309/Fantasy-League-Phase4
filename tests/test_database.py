import unittest

from config import Config
from database.connection import db_transaction
from database.repository import (
    ConflictError,
    FantasyRepository,
    NotFoundError,
    ValidationError,
)


def reset_test_database(repo):
    repo.initialize(seed_sample_players=True)
    with db_transaction(db_name=Config.TEST_DB_NAME) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                TRUNCATE TABLE player_statistics, rounds, team_players,
                               fantasy_teams, users
                RESTART IDENTITY CASCADE
                """
            )


class TestDatabaseRepository(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = FantasyRepository(db_name=Config.TEST_DB_NAME)
        cls.repo.initialize(seed_sample_players=True)

    def setUp(self):
        reset_test_database(self.repo)

    def test_register_and_get_user(self):
        user = self.repo.register_user("Rahul", "rahul@example.com")
        self.assertEqual(user["username"], "Rahul")
        fetched = self.repo.get_user(user["user_id"])
        self.assertEqual(fetched["email"], "rahul@example.com")

    def test_duplicate_user_rejected(self):
        self.repo.register_user("Rahul", "rahul@example.com")
        with self.assertRaises(ConflictError):
            self.repo.register_user("rahul", "other@example.com")
        with self.assertRaises(ConflictError):
            self.repo.register_user("Other", "RAHUL@example.com")

    def test_add_and_remove_player(self):
        created = self.repo.add_player(
            {
                "player_id": "P991",
                "name": "Test Player",
                "country": "India",
                "team": "Test XI",
                "role": "Batsman",
                "batting_style": "Right Hand",
                "bowling_style": "None",
                "status": "Active",
            }
        )
        self.assertEqual(created["player_id"], "P991")
        self.assertTrue(self.repo.remove_player("P991"))
        with self.assertRaises(NotFoundError):
            self.repo.get_player("P991")

    def test_team_creation_and_squad_validation(self):
        user = self.repo.register_user("Jatin", "jatin@example.com")
        with self.assertRaises(ValidationError):
            self.repo.create_team(user["user_id"], "Empty Squad", player_ids=[])
        with self.assertRaises(ValidationError):
            self.repo.create_team(
                user["user_id"],
                "Too Big",
                player_ids=["P001", "P002", "P003", "P004", "P005", "P006"],
            )
        team = self.repo.create_team(
            user["user_id"], "Dream XI", player_ids=["P001", "P002", "P003"]
        )
        self.assertEqual(team["player_count"], 3)

    def test_statistics_and_leaderboard_persistence(self):
        u1 = self.repo.register_user("Jatin", "jatin@example.com")
        u2 = self.repo.register_user("Rahul", "rahul@example.com")
        self.repo.create_team(u1["user_id"], "Dream XI", player_ids=["P001"])
        self.repo.create_team(u2["user_id"], "Super XI", player_ids=["P002"])

        res1 = self.repo.record_player_stats("Round 1", "P001", {"runs": 50})
        res2 = self.repo.record_player_stats("Round 1", "P002", {"runs": 0, "played": False})
        self.assertEqual(res1["points"], 60)
        self.assertEqual(res2["points"], 0)

        leaderboard = self.repo.get_leaderboard()
        self.assertEqual(leaderboard[0]["team_name"], "Dream XI")
        self.assertEqual(leaderboard[0]["points"], 60)
        self.assertEqual(leaderboard[1]["points"], 0)


if __name__ == "__main__":
    unittest.main()
