"""Gazetteer launch seed data + seeding routine (arch §8.5.1–8.5.4).

Coordinates are approximate (coarse relevance only — arch §8.5.1); the admin
"Location management" module (§18) refines them after launch.

Consumed by alembic migration 0002; the pure-data constants are unit-testable
without a database.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

# ---------------------------------------------------------------------------
# States — 28 states + 8 UTs + France (country-level placeholder, regions later)
# (iso_code, name, country_code, lng, lat)
# ---------------------------------------------------------------------------
STATES: tuple[tuple[str, str, str, float, float], ...] = (
    ("IN-AP", "Andhra Pradesh", "IN", 79.66, 15.32),
    ("IN-AR", "Arunachal Pradesh", "IN", 95.96, 28.20),
    ("IN-AS", "Assam", "IN", 94.10, 26.20),
    ("IN-BR", "Bihar", "IN", 85.60, 25.30),
    ("IN-CT", "Chhattisgarh", "IN", 81.60, 21.90),
    ("IN-GA", "Goa", "IN", 74.12, 15.40),
    ("IN-GJ", "Gujarat", "IN", 73.65, 23.03),
    ("IN-HR", "Haryana", "IN", 76.78, 29.00),
    ("IN-HP", "Himachal Pradesh", "IN", 77.17, 31.90),
    ("IN-JH", "Jharkhand", "IN", 85.90, 23.60),
    ("IN-KA", "Karnataka", "IN", 76.58, 15.32),
    ("IN-KL", "Kerala", "IN", 76.65, 10.85),
    ("IN-MH", "Maharashtra", "IN", 75.34, 19.75),
    ("IN-MN", "Manipur", "IN", 94.70, 24.80),
    ("IN-ML", "Meghalaya", "IN", 93.10, 25.70),
    ("IN-MP", "Madhya Pradesh", "IN", 78.68, 23.25),
    ("IN-MZ", "Mizoram", "IN", 93.60, 23.20),
    ("IN-NL", "Nagaland", "IN", 94.60, 25.90),
    ("IN-OD", "Odisha", "IN", 83.90, 20.50),
    ("IN-PB", "Punjab", "IN", 75.35, 30.90),
    ("IN-RJ", "Rajasthan", "IN", 74.20, 27.00),
    ("IN-SK", "Sikkim", "IN", 88.60, 27.60),
    ("IN-TG", "Telangana", "IN", 78.20, 19.20),
    ("IN-TN", "Tamil Nadu", "IN", 78.65, 11.13),
    ("IN-TR", "Tripura", "IN", 91.70, 23.70),
    ("IN-UP", "Uttar Pradesh", "IN", 80.90, 26.85),
    ("IN-UT", "Uttarakhand", "IN", 79.50, 30.20),
    ("IN-WB", "West Bengal", "IN", 87.85, 23.65),
    ("IN-DL", "Delhi", "IN", 77.21, 28.65),
    ("IN-JK", "Jammu & Kashmir", "IN", 75.50, 33.00),
    ("IN-LA", "Ladakh", "IN", 77.60, 34.10),
    ("IN-CH", "Chandigarh", "IN", 76.78, 30.73),
    ("IN-DN", "Dadra & Nagar Haveli", "IN", 72.64, 23.69),
    ("IN-DD", "Daman & Diu", "IN", 72.88, 20.55),
    ("IN-PY", "Puducherry", "IN", 79.85, 10.90),
    ("IN-AN", "Andaman & Nicobar Islands", "IN", 92.70, 11.90),
    ("FR", "France", "FR", 2.21, 46.60),
)

# ---------------------------------------------------------------------------
# Tamil Nadu districts (38) — (name, lng, lat) at/around district HQ
# ---------------------------------------------------------------------------
TN_DISTRICTS: tuple[tuple[str, float, float], ...] = (
    ("Ariyalur", 78.19, 11.49),
    ("Chidambaram", 79.80, 11.90),
    ("Chennai", 80.27, 13.08),
    ("Coimbatore", 77.02, 11.02),
    ("Cuddalore", 79.78, 11.75),
    ("Dharmapuri", 78.12, 12.10),
    ("Dindigul", 77.65, 10.34),
    ("Erode", 77.69, 11.34),
    ("Kallakurichi", 78.56, 11.93),
    ("Kanchipuram", 78.43, 12.83),
    ("Karur", 78.09, 11.00),
    ("Krishnagiri", 77.66, 12.55),
    ("Kanyakumari", 77.34, 8.88),
    ("Madurai", 78.13, 9.92),
    ("Mayiladuthurai", 79.58, 11.77),
    ("Nagapattinam", 79.82, 10.76),
    ("Namakkal", 78.23, 11.48),
    ("Nilgiris", 76.69, 11.41),
    ("Perambalur", 78.85, 11.18),
    ("Pudukkottai", 78.80, 9.95),
    ("Ramanathapuram", 79.75, 9.23),
    ("Ranipet", 79.27, 12.35),
    ("Salem", 78.15, 11.67),
    ("Sivaganga", 78.33, 9.80),
    ("Sri Perumbudur", 79.12, 12.87),
    ("Tenkasi", 77.77, 8.85),
    ("Thanjavur", 79.18, 10.78),
    ("Theni", 77.79, 10.10),
    ("Thoothukudi", 78.14, 8.76),
    ("Tiruchirappalli", 78.70, 10.79),
    ("Tirunelveli", 77.75, 8.88),
    ("Tiruppur", 77.65, 11.12),
    ("Tirupathur", 78.55, 12.45),
    ("Thiruvallur", 79.97, 12.77),
    ("Thiruvannamalai", 79.05, 12.22),
    ("Vellore", 79.13, 12.90),
    ("Villupuram", 79.58, 12.00),
    ("Virudhunagar", 77.90, 9.35),
)

# ---------------------------------------------------------------------------
# Principal city per district — (district, city, lng, lat, population_band)
# ---------------------------------------------------------------------------
DISTRICT_CITIES: tuple[tuple[str, str, float, float, str], ...] = (
    ("Ariyalur", "Ariyalur", 78.19, 11.49, "100K-1M"),
    ("Chidambaram", "Chidambaram", 79.80, 11.90, "100K-1M"),
    ("Chennai", "Chennai", 80.27, 13.08, ">1M"),
    ("Coimbatore", "Coimbatore", 77.02, 11.02, ">1M"),
    ("Cuddalore", "Cuddalore", 79.78, 11.75, "100K-1M"),
    ("Dharmapuri", "Dharmapuri", 78.12, 12.10, "100K-1M"),
    ("Dindigul", "Dindigul", 77.65, 10.34, "100K-1M"),
    ("Erode", "Erode", 77.69, 11.34, "100K-1M"),
    ("Kallakurichi", "Kallakurichi", 78.56, 11.93, "<100K"),
    ("Kanchipuram", "Kanchipuram", 78.43, 12.83, "100K-1M"),
    ("Karur", "Karur", 78.09, 11.00, "100K-1M"),
    ("Krishnagiri", "Krishnagiri", 77.66, 12.55, "100K-1M"),
    ("Kanyakumari", "Nagercoil", 77.34, 8.88, "100K-1M"),
    ("Madurai", "Madurai", 78.13, 9.92, ">1M"),
    ("Mayiladuthurai", "Mayiladuthurai", 79.58, 11.77, "100K-1M"),
    ("Nagapattinam", "Nagapattinam", 79.82, 10.76, "100K-1M"),
    ("Namakkal", "Namakkal", 78.23, 11.48, "100K-1M"),
    ("Nilgiris", "Ooty", 76.65, 11.41, "<100K"),
    ("Perambalur", "Perambalur", 78.85, 11.18, "<100K"),
    ("Pudukkottai", "Pudukkottai", 78.80, 9.95, "100K-1M"),
    ("Ramanathapuram", "Rameswaram", 79.33, 9.29, "100K-1M"),
    ("Ranipet", "Ranipet", 79.27, 12.35, "100K-1M"),
    ("Salem", "Salem", 78.15, 11.67, "100K-1M"),
    ("Sivaganga", "Sivaganga", 78.33, 9.80, "100K-1M"),
    ("Sri Perumbudur", "Sri Perumbudur", 79.12, 12.87, "<100K"),
    ("Tenkasi", "Kovilpatti", 77.77, 8.85, "<100K"),
    ("Thanjavur", "Thanjavur", 79.18, 10.78, "100K-1M"),
    ("Theni", "Theni", 77.79, 10.10, "100K-1M"),
    ("Thoothukudi", "Thoothukudi", 78.14, 8.76, "100K-1M"),
    ("Tiruchirappalli", "Tiruchirappalli", 78.70, 10.79, ">1M"),
    ("Tirunelveli", "Tirunelveli", 77.75, 8.88, "100K-1M"),
    ("Tiruppur", "Tiruppur", 77.65, 11.12, "100K-1M"),
    ("Tirupathur", "Tirupathur", 78.55, 12.45, "<100K"),
    ("Thiruvallur", "Thiruvallur", 79.97, 12.77, "100K-1M"),
    ("Thiruvannamalai", "Thiruvannamalai", 79.05, 12.22, "100K-1M"),
    ("Vellore", "Vellore", 79.13, 12.90, "100K-1M"),
    ("Villupuram", "Villupuram", 79.58, 12.00, "100K-1M"),
    ("Virudhunagar", "Virudhunagar", 77.90, 9.35, "100K-1M"),
)

# ---------------------------------------------------------------------------
# Chennai localities (starter set) — (name, lng, lat); geocode_source='manual'
# ---------------------------------------------------------------------------
CHENNAI_LOCALITIES: tuple[tuple[str, float, float], ...] = (
    ("Adyar", 80.28, 13.01),
    ("Alwarpet", 80.27, 13.05),
    ("Ambattur", 80.05, 13.09),
    ("Anna Nagar", 80.23, 13.08),
    ("Anna Nagar East", 80.24, 13.09),
    ("Avadi", 80.13, 13.10),
    ("Besant Nagar", 80.27, 12.95),
    ("Chromepet", 80.21, 13.30),
    ("Egmore", 80.28, 13.08),
    ("Guindy", 80.24, 13.08),
    ("Kelambakkam", 80.18, 12.99),
    ("Kilpauk", 80.24, 13.05),
    ("Kodambakkam", 80.25, 13.04),
    ("Madhavaram", 80.17, 13.13),
    ("MGR Nagar", 80.26, 13.09),
    ("Mylapore", 80.30, 13.03),
    ("Mylavrapuram", 80.24, 13.03),
    ("Nandanam", 80.25, 13.05),
    ("Nungambakkam", 80.26, 13.06),
    ("Pallavaram", 80.23, 12.84),
    ("Perambur", 80.28, 13.09),
    ("Porur", 80.09, 13.17),
    ("Poonamallee", 80.07, 13.05),
    ("Royapettah", 80.30, 13.07),
    ("Saidapet", 80.26, 13.07),
    ("Sholinganallur", 80.21, 12.90),
    ("T. Nagar", 80.27, 13.04),
    ("Tambaram", 80.27, 12.92),
    ("Taramani", 80.25, 12.94),
    ("Thiruvanmiyur", 80.25, 12.96),
    ("Velachery", 80.24, 12.98),
    ("Washermanpet", 80.27, 13.07),
)


def _point(lng: float, lat: float) -> sa.sql.functions.Function:
    """``ST_GeomFromText('POINT(lat lng)', 4326)`` — WGS84 point literal.

    MySQL's WKT order for SRID 4326 is latitude first (verified on MySQL 8.4:
    the first coordinate is validated against [-90, 90], and ST_Distance_Sphere
    only returns correct real-world distances in lat-first order).
    """
    return sa.func.ST_GeomFromText(f"POINT({lat:.4f} {lng:.4f})", 4326)


def seed_gazetteer() -> None:
    """Insert launch gazetteer rows (online mode only — called from migration 0002)."""
    bind = op.get_bind()

    states_tbl = sa.table(
        "states",
        sa.column("id", sa.BigInteger),
        sa.column("iso_code", sa.String),
        sa.column("name", sa.String),
        sa.column("country_code", sa.String),
        sa.column("centroid_point", sa.LargeBinary),
        sa.column("is_active", sa.Boolean),
    )
    op.bulk_insert(
        states_tbl,
        [
            {
                "iso_code": iso,
                "name": name,
                "country_code": country,
                "centroid_point": _point(lng, lat),
                "is_active": True,
            }
            for iso, name, country, lng, lat in STATES
        ],
        multiinsert=False,
    )
    tn_state_id = bind.execute(
        sa.select(states_tbl.c.id).where(states_tbl.c.iso_code == "IN-TN")
    ).scalar_one()

    districts_tbl = sa.table(
        "districts",
        sa.column("id", sa.BigInteger),
        sa.column("state_id", sa.BigInteger),
        sa.column("name", sa.String),
        sa.column("centroid_point", sa.LargeBinary),
        sa.column("is_active", sa.Boolean),
    )
    op.bulk_insert(
        districts_tbl,
        [
            {
                "state_id": tn_state_id,
                "name": name,
                "centroid_point": _point(lng, lat),
                "is_active": True,
            }
            for name, lng, lat in TN_DISTRICTS
        ],
        multiinsert=False,
    )
    district_ids = dict(
        bind.execute(
            sa.select(districts_tbl.c.name, districts_tbl.c.id).where(
                districts_tbl.c.state_id == tn_state_id
            )
        ).all()
    )

    cities_tbl = sa.table(
        "cities",
        sa.column("id", sa.BigInteger),
        sa.column("district_id", sa.BigInteger),
        sa.column("name", sa.String),
        sa.column("centroid_point", sa.LargeBinary),
        sa.column("population_band", sa.String),
        sa.column("is_active", sa.Boolean),
    )
    op.bulk_insert(
        cities_tbl,
        [
            {
                "district_id": district_ids[district],
                "name": city,
                "centroid_point": _point(lng, lat),
                "population_band": band,
                "is_active": True,
            }
            for district, city, lng, lat, band in DISTRICT_CITIES
        ],
        multiinsert=False,
    )
    chennai_city_id = bind.execute(
        sa.select(cities_tbl.c.id).where(cities_tbl.c.name == "Chennai")
    ).scalar_one()

    localities_tbl = sa.table(
        "localities",
        sa.column("id", sa.BigInteger),
        sa.column("city_id", sa.BigInteger),
        sa.column("name", sa.String),
        sa.column("centroid_point", sa.LargeBinary),
        sa.column("geocode_source", sa.String),
        sa.column("is_active", sa.Boolean),
    )
    op.bulk_insert(
        localities_tbl,
        [
            {
                "city_id": chennai_city_id,
                "name": name,
                "centroid_point": _point(lng, lat),
                "geocode_source": "manual",
                "is_active": True,
            }
            for name, lng, lat in CHENNAI_LOCALITIES
        ],
        multiinsert=False,
    )
