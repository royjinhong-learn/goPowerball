################################################################################################
# program :  db.py
# Author:    Roy Liu
# Date:      20 August 2026
#
# SQLite storage layer for goPowerball: draws, AI analyses and sync metadata.
#
################################################################################################

import json
import os
import re
import sqlite3
from datetime import datetime, timezone

DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS draws (
  draw_number INTEGER PRIMARY KEY,
  draw_date   TEXT NOT NULL,
  main_balls  TEXT NOT NULL,
  powerball   INTEGER NOT NULL,
  era         TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analyses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  model TEXT NOT NULL,
  draws_analyzed INTEGER NOT NULL,
  usage TEXT,
  result_markdown TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT
);
"""


def load_config(path=DEFAULT_CONFIG_PATH):
    """Load config.json, expanding ${ENV_VAR} references inside string values."""
    with open(path, "rt", encoding="utf-8") as f:
        raw = f.read()
    expanded = re.sub(
        r"\$\{(\w+)\}",
        lambda m: os.environ.get(m.group(1), ""),
        raw,
    )
    config = json.loads(expanded)
    # Resolve the database path relative to the config file directory.
    db_path = config.get("database", "powerball.db")
    if not os.path.isabs(db_path):
        config["database"] = os.path.join(os.path.dirname(path), db_path)
    return config


def connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def era_for(draw_number, current_format_start_draw):
    return "current" if draw_number >= current_format_start_draw else "legacy"


def upsert_draws(conn, draws, current_format_start_draw):
    """Insert draws, ignoring any already stored. Returns number of new rows."""
    rows = [
        (
            d["draw_number"],
            d["draw_date"],
            json.dumps(d["main_balls"]),
            d["powerball"],
            era_for(d["draw_number"], current_format_start_draw),
        )
        for d in draws
    ]
    before = conn.total_changes
    conn.executemany(
        "INSERT OR IGNORE INTO draws (draw_number, draw_date, main_balls, powerball, era)"
        " VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    return conn.total_changes - before


def _row_to_draw(row):
    return {
        "draw_number": row["draw_number"],
        "draw_date": row["draw_date"],
        "main_balls": json.loads(row["main_balls"]),
        "powerball": row["powerball"],
        "era": row["era"],
    }


def get_draws(conn, era=None, ascending=False):
    sql = "SELECT * FROM draws"
    if era is not None:
        sql += " WHERE era = ?"
    sql += " ORDER BY draw_number " + ("ASC" if ascending else "DESC")
    if era is not None:
        rows = conn.execute(sql, (era,)).fetchall()
    else:
        rows = conn.execute(sql).fetchall()
    return [_row_to_draw(r) for r in rows]


def get_draws_page(conn, limit, offset):
    """One page of draws, newest first (for the history view)."""
    rows = conn.execute(
        "SELECT * FROM draws ORDER BY draw_number DESC LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    return [_row_to_draw(r) for r in rows]


def get_latest_draw(conn):
    row = conn.execute(
        "SELECT * FROM draws ORDER BY draw_number DESC LIMIT 1"
    ).fetchone()
    return _row_to_draw(row) if row else None


def get_draw_count(conn):
    return conn.execute("SELECT COUNT(*) FROM draws").fetchone()[0]


def get_draw_date_range(conn):
    row = conn.execute(
        "SELECT MIN(draw_date) AS first, MAX(draw_date) AS last FROM draws"
    ).fetchone()
    return (row["first"], row["last"]) if row else (None, None)


def main_frequencies(conn, era="current"):
    """Return {ball_number: frequency} for main balls, plus the max ball seen."""
    freq = {}
    rows = conn.execute(
        "SELECT main_balls FROM draws WHERE era = ?", (era,)
    ).fetchall()
    max_ball = 0
    for row in rows:
        for ball in json.loads(row["main_balls"]):
            freq[ball] = freq.get(ball, 0) + 1
            max_ball = max(max_ball, ball)
    return freq, max_ball


def powerball_frequencies(conn, era="current"):
    freq = {}
    rows = conn.execute(
        "SELECT powerball FROM draws WHERE era = ?", (era,)
    ).fetchall()
    max_ball = 0
    for row in rows:
        pb = row["powerball"]
        freq[pb] = freq.get(pb, 0) + 1
        max_ball = max(max_ball, pb)
    return freq, max_ball


def save_analysis(conn, model, draws_analyzed, usage, result_markdown):
    conn.execute(
        "INSERT INTO analyses (created_at, model, draws_analyzed, usage, result_markdown)"
        " VALUES (?, ?, ?, ?, ?)",
        (
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            model,
            draws_analyzed,
            json.dumps(usage) if usage else None,
            result_markdown,
        ),
    )
    conn.commit()


def get_latest_analysis(conn):
    row = conn.execute(
        "SELECT * FROM analyses ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def get_analyses(conn, limit=10):
    rows = conn.execute(
        "SELECT id, created_at, model, draws_analyzed, usage, result_markdown"
        " FROM analyses ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_meta(conn, key):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(conn, key, value):
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?)"
        " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()
