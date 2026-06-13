"""Тесты для travel_agent.tools
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.csv_to_sql import build_database 
from travel_agent import tools
from travel_agent.db import get_connection


@pytest.fixture(scope="session")
def db_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("db") / "travelers.sqlite"
    build_database(path)
    return path


@pytest.fixture()
def conn(db_path: Path):
    c = get_connection(db_path)
    try:
        yield c
    finally:
        c.close()


def test_get_group_ok(conn):
    r = tools.get_group("G-0001", conn=conn)
    assert r["ok"] is True
    assert r["data"]["group_id"] == "G-0001"
    assert r["data"]["origin_city"] == "Moscow"
    assert r["data"]["destination"] == "IST"
    assert r["data"]["budget_rub"] == 180000


def test_get_group_not_found(conn):
    r = tools.get_group("G-9999", conn=conn)
    assert r["ok"] is False
    assert r["error"] == "group_not_found"
    assert "G-9999" in r["message"]


def test_get_group_invalid_argument(conn):
    r = tools.get_group("", conn=conn)
    assert r["ok"] is False
    assert r["error"] == "invalid_argument"

def test_get_group_members_family(conn):
    r = tools.get_group_members("G-0001", conn=conn)
    assert r["ok"] is True
    members = r["data"]
    assert len(members) == 3
    ids = {m["traveler_id"] for m in members}
    assert ids == {"T-0001", "T-0002", "T-0003"}
    roles = {m["traveler_id"]: m["role_in_group"] for m in members}
    assert roles["T-0003"] == "child"
    maria = next(m for m in members if m["traveler_id"] == "T-0002")
    pref_types = {p["preference_type"] for p in maria["preferences"]}
    assert "hotel_class" in pref_types
    assert "meal" in pref_types


def test_get_group_members_not_found(conn):
    r = tools.get_group_members("G-9999", conn=conn)
    assert r["ok"] is False
    assert r["error"] == "group_not_found"


def test_get_traveler_preferences_ok(conn):
    r = tools.get_traveler_preferences("T-0003", conn=conn)
    assert r["ok"] is True
    prefs = r["data"]
    assert len(prefs) == 1
    assert prefs[0]["preference_type"] == "flight"
    assert prefs[0]["preference_value"] == "avoid_night_arrival"


def test_get_traveler_preferences_empty_for_existing(conn):
    r = tools.get_traveler_preferences("T-0001", conn=conn)
    assert r["ok"] is True
    assert isinstance(r["data"], list)
    assert len(r["data"]) >= 1


def test_get_traveler_preferences_not_found(conn):
    r = tools.get_traveler_preferences("T-9999", conn=conn)
    assert r["ok"] is False
    assert r["error"] == "traveler_not_found"


def test_search_flights_route(conn):
    r = tools.search_flights("Moscow", "IST", conn=conn)
    assert r["ok"] is True
    ids = {f["flight_id"] for f in r["data"]}
    assert ids == {"FL-102", "FL-118"}


def test_search_flights_avoid_early_departure(conn):
    """FL-118 вылетает в 05:50 - должен отсеяться"""
    r = tools.search_flights(
        "Moscow", "IST", avoid_early_departure=True, conn=conn
    )
    ids = {f["flight_id"] for f in r["data"]}
    assert ids == {"FL-102"}


def test_search_flights_direct_only(conn):
    """SVO/LED -> DXB: только FL-205 прямой"""
    r = tools.search_flights(
        "St Petersburg", "DXB", direct_only=True, conn=conn
    )
    ids = {f["flight_id"] for f in r["data"]}
    assert ids == {"FL-205"}


def test_search_flights_baggage_required(conn):
    """Moscow -> BKK: FL-311 c багажом, FL-320 без"""
    r = tools.search_flights(
        "Moscow", "BKK", baggage_included=True, conn=conn
    )
    ids = {f["flight_id"] for f in r["data"]}
    assert ids == {"FL-311"}


def test_search_flights_night_arrival_flag(conn):
    """FL-611 (arrival 04:20) и FL-618 (arrival 01:10) ночные"""
    r = tools.search_flights("Moscow", "HKT", conn=conn)
    assert r["ok"] is True
    by_id = {f["flight_id"]: f for f in r["data"]}
    assert by_id["FL-611"]["is_night_arrival"] is True
    assert by_id["FL-618"]["is_night_arrival"] is True


def test_search_flights_avoid_night_arrival_filters_hkt(conn):
    r = tools.search_flights(
        "Moscow", "HKT", avoid_night_arrival=True, conn=conn
    )
    assert r["ok"] is True
    assert r["data"] == []


def test_search_flights_sorted_by_price(conn):
    r = tools.search_flights("Moscow", "BCN", conn=conn)
    prices = [f["price_rub"] for f in r["data"]]
    assert prices == sorted(prices)

def test_search_hotels_destination(conn):
    r = tools.search_hotels("IST", conn=conn)
    ids = {h["hotel_id"] for h in r["data"]}
    assert ids == {"HT-045", "HT-052"}


def test_search_hotels_min_stars(conn):
    """BCN с min_stars=5 -> только HT-402"""
    r = tools.search_hotels("BCN", min_stars=5, conn=conn)
    ids = {h["hotel_id"] for h in r["data"]}
    assert ids == {"HT-402"}


def test_search_hotels_breakfast_filter(conn):
    """В IST HT-052 без завтрака - должен отсеяться"""
    r = tools.search_hotels("IST", breakfast_included=True, conn=conn)
    ids = {h["hotel_id"] for h in r["data"]}
    assert ids == {"HT-045"}


def test_search_hotels_returns_bool_flags(conn):
    r = tools.search_hotels("IST", conn=conn)
    h = next(x for x in r["data"] if x["hotel_id"] == "HT-045")
    assert h["breakfast_included"] is True
    assert h["free_cancellation"] is True


def test_search_tours_dxb(conn):
    r = tools.search_tours("DXB", conn=conn)
    assert r["ok"] is True
    assert len(r["data"]) == 1
    tour = r["data"][0]
    assert tour["tour_id"] == "TR-020"
    assert tour["hotel_id"] == "HT-101"
    assert tour["includes_transfer"] is True


def test_search_tours_budget_excludes_expensive(conn):
    r = tools.search_tours("HKT", max_total_price=200000, conn=conn)
    assert r["data"] == []  # TR-203 стоит 291500



def test_get_flight_existing(conn):
    r = tools.get_flight("FL-102", conn=conn)
    assert r["ok"] is True
    assert r["data"]["origin_city"] == "Moscow"
    assert r["data"]["is_direct"] is False


def test_get_flight_missing(conn):
    r = tools.get_flight("FL-XXX", conn=conn)
    assert r["ok"] is False
    assert r["error"] == "flight_not_found"


def test_get_hotel_existing(conn):
    r = tools.get_hotel("HT-045", conn=conn)
    assert r["ok"] is True
    assert r["data"]["stars"] == 4


def test_get_tour_missing(conn):
    r = tools.get_tour("TR-999", conn=conn)
    assert r["ok"] is False
    assert r["error"] == "tour_not_found"



def test_build_trip_context_family(conn):
    r = tools.build_trip_context("G-0001", conn=conn)
    assert r["ok"] is True
    ctx = r["data"]
    assert ctx["group"]["destination"] == "IST"
    assert len(ctx["members"]) == 3
    flight_ids = {f["flight_id"] for f in ctx["flights"]}
    assert flight_ids == {"FL-102", "FL-118"}
    hotel_ids = {h["hotel_id"] for h in ctx["hotels"]}
    assert hotel_ids == {"HT-045", "HT-052"}
    assert ctx["tours"] == []


def test_build_trip_context_with_tour(conn):
    """G-0002 -> DXB, где есть тур TR-020."""
    r = tools.build_trip_context("G-0002", conn=conn)
    assert r["ok"] is True
    ctx = r["data"]
    assert {t["tour_id"] for t in ctx["tours"]} == {"TR-020"}


def test_build_trip_context_not_found(conn):
    r = tools.build_trip_context("G-9999", conn=conn)
    assert r["ok"] is False
    assert r["error"] == "group_not_found"
