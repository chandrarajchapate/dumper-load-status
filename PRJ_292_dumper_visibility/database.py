"""SQLite persistence layer — stands in for the cloud data store
(e.g. DynamoDB / RDS) described in the project's architecture."""

import sqlite3
import time
import os

DB_PATH = os.environ.get(
    "PRJ292_DB_PATH", os.path.join(os.path.dirname(__file__), "dumper_data.db")
)


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS dumpers (
            id TEXT PRIMARY KEY,
            rated_capacity_kg REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dumper_id TEXT NOT NULL,
            ts REAL NOT NULL,
            weight_kg REAL NOT NULL,
            fill_percent REAL NOT NULL,
            status TEXT NOT NULL,
            confidence REAL NOT NULL,
            connected INTEGER NOT NULL DEFAULT 1
        );

        CREATE INDEX IF NOT EXISTS idx_readings_dumper_ts
            ON readings (dumper_id, ts DESC);

        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            dumper_id TEXT,
            level TEXT NOT NULL,
            message TEXT NOT NULL,
            acknowledged INTEGER NOT NULL DEFAULT 0,
            acknowledged_by TEXT,
            acknowledged_at REAL
        );

        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()


def upsert_dumper(dumper_id, rated_capacity_kg):
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO dumpers (id, rated_capacity_kg) VALUES (?, ?)",
        (dumper_id, rated_capacity_kg),
    )
    conn.commit()
    conn.close()


def insert_reading(dumper_id, weight_kg, fill_percent, status, confidence, connected=1):
    conn = get_conn()
    conn.execute(
        """INSERT INTO readings (dumper_id, ts, weight_kg, fill_percent, status, confidence, connected)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (dumper_id, time.time(), weight_kg, fill_percent, status, confidence, connected),
    )
    # keep the readings table bounded so the demo DB doesn't grow forever
    conn.execute(
        """DELETE FROM readings WHERE id IN (
               SELECT id FROM readings WHERE dumper_id = ?
               ORDER BY ts DESC LIMIT -1 OFFSET 500
           )""",
        (dumper_id,),
    )
    conn.commit()
    conn.close()


def insert_alert(dumper_id, level, message):
    conn = get_conn()
    conn.execute(
        "INSERT INTO alerts (ts, dumper_id, level, message) VALUES (?, ?, ?, ?)",
        (time.time(), dumper_id, level, message),
    )
    conn.commit()
    conn.close()


def latest_readings():
    conn = get_conn()
    rows = conn.execute(
        """SELECT r.* FROM readings r
           INNER JOIN (
               SELECT dumper_id, MAX(ts) AS max_ts FROM readings GROUP BY dumper_id
           ) latest ON r.dumper_id = latest.dumper_id AND r.ts = latest.max_ts
           ORDER BY r.dumper_id"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def history_for(dumper_id, limit=40):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM readings WHERE dumper_id = ? ORDER BY ts DESC LIMIT ?",
        (dumper_id, limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in reversed(rows)]


def recent_alerts(limit=30):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM alerts ORDER BY ts DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def acknowledge_alert(alert_id, username):
    conn = get_conn()
    cur = conn.execute(
        """UPDATE alerts SET acknowledged = 1, acknowledged_by = ?, acknowledged_at = ?
           WHERE id = ?""",
        (username, time.time(), alert_id),
    )
    conn.commit()
    updated = cur.rowcount
    row = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
    conn.close()
    return dict(row) if updated and row else None


def all_readings_since(start_ts):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM readings WHERE ts >= ? ORDER BY dumper_id, ts", (start_ts,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def alert_counts_since(start_ts):
    conn = get_conn()
    rows = conn.execute(
        "SELECT level, COUNT(*) as n FROM alerts WHERE ts >= ? GROUP BY level",
        (start_ts,),
    ).fetchall()
    conn.close()
    return {r["level"]: r["n"] for r in rows}


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

def create_user_if_missing(username, password_hash, role):
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, ?)",
        (username, password_hash, role),
    )
    conn.commit()
    conn.close()


def get_user(username):
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    return dict(row) if row else None
