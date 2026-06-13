"""
Сборка travelers.sqlite из CSV-файлов в data/travelers/
"""
from __future__ import annotations
import csv
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from travel_agent.db import DEFAULT_DB_PATH, create_schema, get_connection

CSV_DIR = ROOT / "data" / "travelers"

LOAD_ORDER: list[tuple[str, str]] = [
    ("travelers",            "travelers.csv"),
    ("traveler_preferences", "traveler_preferences.csv"),
    ("travel_groups",        "travel_groups.csv"),
    ("group_members",        "group_members.csv"),
    ("hotels",               "hotels.csv"),
    ("flights",              "flights.csv"),
    ("tours",                "tours.csv"),
]

def _load_csv(conn: sqlite3.Connection, table: str, csv_path: Path) -> int:
    with csv_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        if not rows:
            return 0
        columns = reader.fieldnames or list(rows[0].keys())
        col_list = ", ".join(columns)
        placeholders = ", ".join("?" for _ in columns)
        sql = f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"
        data = [
            tuple(row[c] if row[c] != "" else None for c in columns)
            for row in rows
        ]
        conn.executemany(sql, data)
        return len(data)


def _check_referential_integrity(conn: sqlite3.Connection) -> list[str]:
    """Проверить связи по ID"""
    issues: list[str] = []
    checks = [
        (
            "group_members.group_id -> travel_groups",
            "SELECT gm.group_id FROM group_members gm "
            "LEFT JOIN travel_groups g ON g.group_id = gm.group_id "
            "WHERE g.group_id IS NULL",
        ),
        (
            "group_members.traveler_id -> travelers",
            "SELECT gm.traveler_id FROM group_members gm "
            "LEFT JOIN travelers t ON t.traveler_id = gm.traveler_id "
            "WHERE t.traveler_id IS NULL",
        ),
        (
            "traveler_preferences.traveler_id -> travelers",
            "SELECT p.traveler_id FROM traveler_preferences p "
            "LEFT JOIN travelers t ON t.traveler_id = p.traveler_id "
            "WHERE t.traveler_id IS NULL",
        ),
        (
            "tours.hotel_id -> hotels",
            "SELECT t.hotel_id FROM tours t "
            "LEFT JOIN hotels h ON h.hotel_id = t.hotel_id "
            "WHERE t.hotel_id IS NOT NULL AND h.hotel_id IS NULL",
        ),
    ]
    for label, sql in checks:
        bad = conn.execute(sql).fetchall()
        if bad:
            ids = ", ".join(str(r[0]) for r in bad)
            issues.append(f"{label}: orphan ids = [{ids}]")
    return issues


def build_database(db_path: Path | str | None = None) -> Path:
    """Собраем БД из CSV
    """
    path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    conn = get_connection(path)
    try:
        create_schema(conn)
        for table, fname in LOAD_ORDER:
            csv_path = CSV_DIR / fname
            _load_csv(conn, table, csv_path)
        conn.commit()
        issues = _check_referential_integrity(conn)
        if issues:
            raise RuntimeError(
                "Нарушена целостность связей по ID:\n  - "
                + "\n  - ".join(issues)
            )
    finally:
        conn.close()
    return path


def main() -> None:
    print(f"Создаю БД: {DEFAULT_DB_PATH}")
    try:
        path = build_database()
    except RuntimeError as e:
        print(f"\nОшибка: {e}")
        sys.exit(1)

    conn = get_connection(path)
    try:
        print("\nЗалито строк:")
        for table, _ in LOAD_ORDER:
            n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"  {table:24s} {n}")
        print("\nСвязи ID: OK")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
