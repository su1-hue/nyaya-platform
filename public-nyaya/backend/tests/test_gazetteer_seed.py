"""Unit tests for gazetteer seed data (no database required)."""

from __future__ import annotations

from app.seed.gazetteer import (
    CHENNAI_LOCALITIES,
    DISTRICT_CITIES,
    STATES,
    TN_DISTRICTS,
)


def test_state_counts_and_uniqueness():
    assert len(STATES) == 37  # 28 states + 8 UTs + France
    iso_codes = [row[0] for row in STATES]
    assert len(set(iso_codes)) == 37
    assert "IN-TN" in iso_codes
    assert "FR" in iso_codes
    # 28 states + 8 UTs
    indian = [row for row in STATES if row[2] == "IN"]
    assert len(indian) == 36


def test_tn_district_count_and_uniqueness():
    assert len(TN_DISTRICTS) == 38
    names = [row[0] for row in TN_DISTRICTS]
    assert len(set(names)) == 38


def test_cities_cover_every_district_exactly_once():
    districts = {row[0] for row in TN_DISTRICTS}
    city_districts = [row[0] for row in DISTRICT_CITIES]
    assert len(DISTRICT_CITIES) == 38
    assert set(city_districts) == districts
    assert len(set(city_districts)) == 38
    bands = {row[4] for row in DISTRICT_CITIES}
    assert bands <= {">1M", "100K-1M", "<100K"}
    assert any(row[4] == ">1M" for row in DISTRICT_CITIES)


def test_chennai_localities():
    assert len(CHENNAI_LOCALITIES) == 32
    names = [row[0] for row in CHENNAI_LOCALITIES]
    assert len(set(names)) == 32


def test_coordinates_are_plausible_wgs84():
    for rows in (STATES, TN_DISTRICTS, CHENNAI_LOCALITIES):
        for row in rows:
            lng, lat = row[-2], row[-1]
            assert -180 <= lng <= 180
            assert -90 <= lat <= 90
    for _district, _city, lng, lat, _band in DISTRICT_CITIES:
        assert -180 <= lng <= 180
        assert -90 <= lat <= 90
    # India bounding box (rough) for all IN rows
    for _iso, _name, country, lng, lat in STATES:
        if country == "IN":
            assert 60 <= lng <= 100
            assert 5 <= lat <= 38
