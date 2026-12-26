import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-fantasy-league-secret-key")
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "fantasy_league")
    MONGO_TEST_DB_NAME = os.getenv("MONGO_TEST_DB_NAME", "fantasy_league_test")
    AUTO_SEED_SAMPLE_PLAYERS = os.getenv("AUTO_SEED_SAMPLE_PLAYERS", "true").lower() == "true"
