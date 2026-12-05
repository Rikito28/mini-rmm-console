"""SQLite database connection and schema initialization for the Mini RMM Server."""

import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "rmm.db"


def get_connection(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    """Create and return a SQLite connection with Row factory and foreign keys enabled."""
    conn = sqlite3.connect(str(db_path), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | str = DB_PATH) -> Path:
    """Initialize the SQLite database file and create required tables if they do not exist."""
    resolved_path = Path(db_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    with get_connection(resolved_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                hostname TEXT NOT NULL,
                os_info TEXT NOT NULL,
                ip_address TEXT NOT NULL,
                cpu_percent REAL NOT NULL DEFAULT 0.0,
                ram_percent REAL NOT NULL DEFAULT 0.0,
                disk_free_gb REAL NOT NULL DEFAULT 0.0,
                status TEXT NOT NULL DEFAULT 'ONLINE',
                last_seen DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS commands (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                command_key TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (device_id) REFERENCES devices (id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                command_id INTEGER,
                device_id TEXT NOT NULL,
                command_key TEXT NOT NULL,
                output TEXT,
                is_error INTEGER NOT NULL DEFAULT 0,
                executed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (command_id) REFERENCES commands (id) ON DELETE SET NULL,
                FOREIGN KEY (device_id) REFERENCES devices (id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()

    return resolved_path
