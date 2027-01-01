"""Gazetteer models — states / districts / cities / localities (arch §8.5.1–8.5.4).

Launch seed: 28 Indian states + 8 UTs + France, all 38 Tamil Nadu districts,
one principal city per district, and a starter set of Chennai localities.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, String, UniqueConstraint, text
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import BigIntUnsigned, Point4326


class State(Base):
    __tablename__ = "states"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    iso_code: Mapped[str] = mapped_column(String(8), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    # NOT NULL (MySQL forbids SPATIAL indexes on nullable columns); coarse relevance only.
    centroid_point: Mapped[object] = mapped_column(Point4326, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=3), nullable=False, server_default=text("CURRENT_TIMESTAMP(3)")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
        server_onupdate=text("CURRENT_TIMESTAMP(3)"),
    )


class District(Base):
    __tablename__ = "districts"
    __table_args__ = (UniqueConstraint("state_id", "name", name="uq_districts_state_name"),)

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    state_id: Mapped[int] = mapped_column(
        BigIntUnsigned, nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    centroid_point: Mapped[object] = mapped_column(Point4326, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=3), nullable=False, server_default=text("CURRENT_TIMESTAMP(3)")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
        server_onupdate=text("CURRENT_TIMESTAMP(3)"),
    )


class City(Base):
    __tablename__ = "cities"
    __table_args__ = (UniqueConstraint("district_id", "name", name="uq_cities_district_name"),)

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    district_id: Mapped[int] = mapped_column(BigIntUnsigned, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    centroid_point: Mapped[object] = mapped_column(Point4326, nullable=False)
    population_band: Mapped[str | None] = mapped_column(String(8), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=3), nullable=False, server_default=text("CURRENT_TIMESTAMP(3)")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
        server_onupdate=text("CURRENT_TIMESTAMP(3)"),
    )


class Locality(Base):
    __tablename__ = "localities"
    __table_args__ = (UniqueConstraint("city_id", "name", name="uq_localities_city_name"),)

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    city_id: Mapped[int] = mapped_column(BigIntUnsigned, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    centroid_point: Mapped[object] = mapped_column(Point4326, nullable=False)
    geocode_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=3), nullable=False, server_default=text("CURRENT_TIMESTAMP(3)")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(3)"),
        server_onupdate=text("CURRENT_TIMESTAMP(3)"),
    )
