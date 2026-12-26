import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-fantasy-league-secret-key")
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", "5432"))
    DB_NAME = os.getenv("DB_NAME", "fantasy_league")
    DB_USER = os.getenv("DB_USER", "fantasy_user")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    TEST_DB_NAME = os.getenv("TEST_DB_NAME", "fantasy_league_test")
    DATABASE_URL = os.getenv("DATABASE_URL")
    AUTO_SEED_SAMPLE_PLAYERS = os.getenv("AUTO_SEED_SAMPLE_PLAYERS", "true").lower() == "true"

    @classmethod
    def get_dsn(cls, db_name=None):
        if cls.DATABASE_URL and db_name is None:
            return cls.DATABASE_URL
        target_db = db_name or cls.DB_NAME
        return (
            f"host={cls.DB_HOST} "
            f"port={cls.DB_PORT} "
            f"dbname={target_db} "
            f"user={cls.DB_USER} "
            f"password={cls.DB_PASSWORD}"
        )
