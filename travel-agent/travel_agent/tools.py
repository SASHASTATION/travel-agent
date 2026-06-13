"""Доменные tools поверх SQLite
Все tools возвращают одинаковый контракт:
    {"ok": True,  "data": <dict | list[dict]>}
    {"ok": False, "error": "<code>", "message": "<human readable>"}
Коды ошибок:
    group_not_found, traveler_not_found, flight_not_found,
    hotel_not_found, tour_not_found, invalid_argument.

ID сохраняются как в CSV (G-0001, T-0001, FL-102, HT-045, TR-020).
Никаких сырых SQL-вызовов из tools они не принимают и не строят SQL
из пользовательских данных, только параметризованные запросы
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from travel_agent.db import (
    get_connection,
    row_to_dict,
    rows_to_dicts,
)

# ответы
def _ok(data: Any) -> dict[str, Any]:
    return {"ok": True, "data": data}


def _err(error: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": error, "message": message}


#helpers

def _to_bool(v: Any) -> bool | None:
    """SQLite int 0/1 -> bool. None пробрасывается как None"""
    if v is None:
        return None
    return bool(v)


def _parse_hhmm(s: str | None) -> int | None:
    """'HH:MM' -> минуты от полуночи. None при некорректном вводе"""
    if not s or ":" not in s:
        return None
    try:
        h, m = s.split(":")
        return int(h) * 60 + int(m)
    except ValueError:
        return None


def _is_night_arrival(arrival_time: str | None) -> bool:
    """Прилёт ночью: 22:00-05:59 включительно"""
    mins = _parse_hhmm(arrival_time)
    if mins is None:
        return False
    return mins >= 22 * 60 or mins < 6 * 60


def _is_early_departure(departure_time: str | None) -> bool:
    """Ранний вылет: до 06:00"""
    mins = _parse_hhmm(departure_time)
    if mins is None:
        return False
    return mins < 6 * 60


def _postprocess_flight(row: dict[str, Any]) -> dict[str, Any]:
    """Привести запись рейса к удобному виду: bool-флаги + вычисляемые поля"""
    out = dict(row)
    out["baggage_included"] = _to_bool(out.get("baggage_included"))
    out["is_night_arrival"] = _is_night_arrival(out.get("arrival_time"))
    out["is_early_departure"] = _is_early_departure(out.get("departure_time"))
    out["is_direct"] = (out.get("stops") == 0)
    return out


def _postprocess_hotel(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    out["breakfast_included"] = _to_bool(out.get("breakfast_included"))
    out["free_cancellation"] = _to_bool(out.get("free_cancellation"))
    return out


def _postprocess_tour(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    out["includes_flight"] = _to_bool(out.get("includes_flight"))
    out["includes_transfer"] = _to_bool(out.get("includes_transfer"))
    return out


#группы и путешественники
def get_group(
    group_id: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Карточка группы по group_id"""
    if not group_id:
        return _err("invalid_argument", "group_id is required")
    own = conn is None
    conn = conn or get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM travel_groups WHERE group_id = ?",
            (group_id,),
        ).fetchone()
        if row is None:
            return _err("group_not_found", f"Group {group_id} was not found")
        return _ok(row_to_dict(row))
    finally:
        if own:
            conn.close()


def get_traveler(
    traveler_id: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Карточка путешественника по traveler_id"""
    if not traveler_id:
        return _err("invalid_argument", "traveler_id is required")
    own = conn is None
    conn = conn or get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM travelers WHERE traveler_id = ?",
            (traveler_id,),
        ).fetchone()
        if row is None:
            return _err(
                "traveler_not_found",
                f"Traveler {traveler_id} was not found",
            )
        return _ok(row_to_dict(row))
    finally:
        if own:
            conn.close()


def get_traveler_preferences(
    traveler_id: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Все preferences одного путешественника (может быть пустой список)"""
    if not traveler_id:
        return _err("invalid_argument", "traveler_id is required")
    own = conn is None
    conn = conn or get_connection()
    try:
        exists = conn.execute(
            "SELECT 1 FROM travelers WHERE traveler_id = ?",
            (traveler_id,),
        ).fetchone()
        if exists is None:
            return _err(
                "traveler_not_found",
                f"Traveler {traveler_id} was not found",
            )
        rows = conn.execute(
            "SELECT preference_type, preference_value, comment "
            "FROM traveler_preferences WHERE traveler_id = ?",
            (traveler_id,),
        ).fetchall()
        return _ok(rows_to_dicts(rows))
    finally:
        if own:
            conn.close()


def get_group_members(
    group_id: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Состав группы: каждая запись содержит профиль и список preferences"""
    if not group_id:
        return _err("invalid_argument", "group_id is required")
    own = conn is None
    conn = conn or get_connection()
    try:
        group_exists = conn.execute(
            "SELECT 1 FROM travel_groups WHERE group_id = ?",
            (group_id,),
        ).fetchone()
        if group_exists is None:
            return _err("group_not_found", f"Group {group_id} was not found")

        members = conn.execute(
            """
            SELECT
                gm.role_in_group,
                t.traveler_id, t.full_name, t.age, t.citizenship,
                t.home_airport, t.loyalty_program, t.notes
            FROM group_members gm
            JOIN travelers t ON t.traveler_id = gm.traveler_id
            WHERE gm.group_id = ?
            ORDER BY t.traveler_id
            """,
            (group_id,),
        ).fetchall()

        result: list[dict[str, Any]] = []
        for m in members:
            m_dict = dict(m)
            prefs = conn.execute(
                "SELECT preference_type, preference_value, comment "
                "FROM traveler_preferences WHERE traveler_id = ?",
                (m_dict["traveler_id"],),
            ).fetchall()
            m_dict["preferences"] = rows_to_dicts(prefs)
            result.append(m_dict)
        return _ok(result)
    finally:
        if own:
            conn.close()


#поиск рейсов/отелей/туров
def search_flights(
    origin_city: str | None = None,
    destination: str | None = None,
    *,
    max_price: int | None = None,
    baggage_included: bool | None = None,
    direct_only: bool = False,
    avoid_night_arrival: bool = False,
    avoid_early_departure: bool = False,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Поиск рейсов с опциональными фильтрами.

    Все параметры опциональны: если не задан ни один, вернёт все рейсы
    из БД. Time-based фильтры (night/early) применяются после
    выборки из БД, поскольку требуют парсинга 'HH:MM'
    """
    own = conn is None
    conn = conn or get_connection()
    try:
        clauses: list[str] = []
        params: list[Any] = []
        if origin_city:
            clauses.append("origin_city = ?")
            params.append(origin_city)
        if destination:
            clauses.append("destination = ?")
            params.append(destination)
        if max_price is not None:
            clauses.append("price_rub <= ?")
            params.append(max_price)
        if baggage_included is True:
            clauses.append("baggage_included = 1")
        elif baggage_included is False:
            clauses.append("baggage_included = 0")
        if direct_only:
            clauses.append("stops = 0")

        sql = "SELECT * FROM flights"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY price_rub ASC"

        rows = conn.execute(sql, params).fetchall()
        flights = [_postprocess_flight(dict(r)) for r in rows]

        if avoid_night_arrival:
            flights = [f for f in flights if not f["is_night_arrival"]]
        if avoid_early_departure:
            flights = [f for f in flights if not f["is_early_departure"]]
        return _ok(flights)
    finally:
        if own:
            conn.close()


def search_hotels(
    destination: str | None = None,
    *,
    max_price_per_night: int | None = None,
    min_stars: int | None = None,
    breakfast_included: bool | None = None,
    free_cancellation: bool | None = None,
    min_rating: float | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Поиск отелей с опциональными фильтрами"""
    own = conn is None
    conn = conn or get_connection()
    try:
        clauses: list[str] = []
        params: list[Any] = []
        if destination:
            clauses.append("destination = ?")
            params.append(destination)
        if max_price_per_night is not None:
            clauses.append("price_per_night_rub <= ?")
            params.append(max_price_per_night)
        if min_stars is not None:
            clauses.append("stars >= ?")
            params.append(min_stars)
        if breakfast_included is True:
            clauses.append("breakfast_included = 1")
        elif breakfast_included is False:
            clauses.append("breakfast_included = 0")
        if free_cancellation is True:
            clauses.append("free_cancellation = 1")
        elif free_cancellation is False:
            clauses.append("free_cancellation = 0")
        if min_rating is not None:
            clauses.append("rating >= ?")
            params.append(min_rating)

        sql = "SELECT * FROM hotels"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY price_per_night_rub ASC"

        rows = conn.execute(sql, params).fetchall()
        return _ok([_postprocess_hotel(dict(r)) for r in rows])
    finally:
        if own:
            conn.close()


def search_tours(
    destination: str | None = None,
    *,
    max_total_price: int | None = None,
    includes_transfer: bool | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Поиск пакетных туров"""
    own = conn is None
    conn = conn or get_connection()
    try:
        clauses: list[str] = []
        params: list[Any] = []
        if destination:
            clauses.append("destination = ?")
            params.append(destination)
        if max_total_price is not None:
            clauses.append("total_price_rub <= ?")
            params.append(max_total_price)
        if includes_transfer is True:
            clauses.append("includes_transfer = 1")
        elif includes_transfer is False:
            clauses.append("includes_transfer = 0")

        sql = "SELECT * FROM tours"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY total_price_rub ASC"

        rows = conn.execute(sql, params).fetchall()
        return _ok([_postprocess_tour(dict(r)) for r in rows])
    finally:
        if own:
            conn.close()


def get_flight(
    flight_id: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Достать рейс по flight_id. Нужен для validator ответа агента"""
    if not flight_id:
        return _err("invalid_argument", "flight_id is required")
    own = conn is None
    conn = conn or get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM flights WHERE flight_id = ?",
            (flight_id,),
        ).fetchone()
        if row is None:
            return _err("flight_not_found", f"Flight {flight_id} was not found")
        return _ok(_postprocess_flight(dict(row)))
    finally:
        if own:
            conn.close()


def get_hotel(
    hotel_id: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    if not hotel_id:
        return _err("invalid_argument", "hotel_id is required")
    own = conn is None
    conn = conn or get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM hotels WHERE hotel_id = ?",
            (hotel_id,),
        ).fetchone()
        if row is None:
            return _err("hotel_not_found", f"Hotel {hotel_id} was not found")
        return _ok(_postprocess_hotel(dict(row)))
    finally:
        if own:
            conn.close()


def get_tour(
    tour_id: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    if not tour_id:
        return _err("invalid_argument", "tour_id is required")
    own = conn is None
    conn = conn or get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM tours WHERE tour_id = ?",
            (tour_id,),
        ).fetchone()
        if row is None:
            return _err("tour_not_found", f"Tour {tour_id} was not found")
        return _ok(_postprocess_tour(dict(row)))
    finally:
        if own:
            conn.close()


#агрегатный tool для planning
def build_trip_context(
    group_id: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Собрать всё, что нужно агенту для планирования поездки.

    Возвращает группу, её участников с предпочтениями и предзагруженные
    варианты по направлению группы: рейсы (origin -> destination),
    отели в destination и туры в destination. Без фильтров агент
    сам решит, что отсечь по бюджету и ограничениям.
    """
    if not group_id:
        return _err("invalid_argument", "group_id is required")
    own = conn is None
    conn = conn or get_connection()
    try:
        g = get_group(group_id, conn=conn)
        if not g["ok"]:
            return g
        group = g["data"]

        members = get_group_members(group_id, conn=conn)["data"]

        flights = search_flights(
            origin_city=group["origin_city"],
            destination=group["destination"],
            conn=conn,
        )["data"]
        hotels = search_hotels(
            destination=group["destination"],
            conn=conn,
        )["data"]
        tours = search_tours(
            destination=group["destination"],
            conn=conn,
        )["data"]

        return _ok(
            {
                "group": group,
                "members": members,
                "flights": flights,
                "hotels": hotels,
                "tours": tours,
            }
        )
    finally:
        if own:
            conn.close()


__all__ = [
    "get_group",
    "get_traveler",
    "get_traveler_preferences",
    "get_group_members",
    "search_flights",
    "search_hotels",
    "search_tours",
    "get_flight",
    "get_hotel",
    "get_tour",
    "build_trip_context"
]