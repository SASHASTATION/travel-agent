from __future__ import annotations
import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "travelers" / "travelers.sqlite"
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS travelers (
    traveler_id     TEXT PRIMARY KEY,
    full_name       TEXT NOT NULL,
    age             INTEGER,
    citizenship     TEXT,
    home_airport    TEXT,
    loyalty_program TEXT,
    notes           TEXT
);

CREATE TABLE IF NOT EXISTS traveler_preferences (
    traveler_id      TEXT NOT NULL,
    preference_type  TEXT NOT NULL,
    preference_value TEXT,
    comment          TEXT,
    FOREIGN KEY (traveler_id) REFERENCES travelers(traveler_id)
);
CREATE INDEX IF NOT EXISTS idx_pref_traveler
    ON traveler_preferences(traveler_id);

CREATE TABLE IF NOT EXISTS travel_groups (
    group_id      TEXT PRIMARY KEY,
    origin_city   TEXT,
    destination   TEXT,
    start_date    TEXT,
    end_date      TEXT,
    budget_rub    INTEGER,
    group_comment TEXT
);

CREATE TABLE IF NOT EXISTS group_members (
    group_id      TEXT NOT NULL,
    traveler_id   TEXT NOT NULL,
    role_in_group TEXT,
    PRIMARY KEY (group_id, traveler_id),
    FOREIGN KEY (group_id)    REFERENCES travel_groups(group_id),
    FOREIGN KEY (traveler_id) REFERENCES travelers(traveler_id)
);

CREATE TABLE IF NOT EXISTS flights (
    flight_id        TEXT PRIMARY KEY,
    origin_city      TEXT,
    destination      TEXT,
    price_rub        INTEGER,
    baggage_included INTEGER,   -- 0/1
    stops            INTEGER,
    departure_time   TEXT,      -- HH:MM
    arrival_time     TEXT,      -- HH:MM
    fare_type        TEXT,
    notes            TEXT
);
CREATE INDEX IF NOT EXISTS idx_flights_route
    ON flights(origin_city, destination);

CREATE TABLE IF NOT EXISTS hotels (
    hotel_id            TEXT PRIMARY KEY,
    destination         TEXT,
    stars               INTEGER,
    price_per_night_rub INTEGER,
    breakfast_included  INTEGER,   -- 0/1
    free_cancellation   INTEGER,   -- 0/1
    rating              REAL,
    notes               TEXT
);
CREATE INDEX IF NOT EXISTS idx_hotels_destination
    ON hotels(destination);

CREATE TABLE IF NOT EXISTS tours (
    tour_id           TEXT PRIMARY KEY,
    destination       TEXT,
    total_price_rub   INTEGER,
    includes_flight   INTEGER,   -- 0/1
    includes_transfer INTEGER,   -- 0/1
    hotel_id          TEXT,
    notes             TEXT,
    FOREIGN KEY (hotel_id) REFERENCES hotels(hotel_id)
);
CREATE INDEX IF NOT EXISTS idx_tours_destination
    ON tours(destination);
"""


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]
