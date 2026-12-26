from contextlib import contextmanager
from pathlib import Path
import psycopg
from psycopg.rows import dict_row

from config import Config


class DatabaseError(Exception):
    """Raised when a PostgreSQL connection or query error occurs."""


def get_connection(dsn=None, db_name=None):
    target_dsn = dsn or Config.get_dsn(db_name=db_name)
    try:
        return psycopg.connect(target_dsn, row_factory=dict_row)
    except psycopg.Error as exc:
        raise DatabaseError(f"Failed to connect to PostgreSQL: {exc}") from exc


@contextmanager
def db_connection(dsn=None, db_name=None):
    conn = get_connection(dsn=dsn, db_name=db_name)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def db_transaction(dsn=None, db_name=None):
    conn = get_connection(dsn=dsn, db_name=db_name)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(dsn=None, db_name=None):
    schema_path = Path(__file__).resolve().parent / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")
    with db_transaction(dsn=dsn, db_name=db_name) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
