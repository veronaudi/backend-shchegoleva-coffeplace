import os
import sqlite3
from dotenv import load_dotenv
from contextlib import contextmanager
from pathlib import Path

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./coffee.db")


def _db_path() -> str:
    if DATABASE_URL.startswith("sqlite:///"):
        # sqlite:////data/coffee.db -> /data/coffee.db
        return DATABASE_URL.replace("sqlite:///", "", 1)
    return DATABASE_URL


@contextmanager
def get_conn():
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    schema_path = Path(__file__).resolve().parent / "schema.sql"
    with get_conn() as conn:
        conn.executescript(schema_path.read_text(encoding="utf-8"))