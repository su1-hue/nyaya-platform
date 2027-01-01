"""Shared column types (arch §8.0 conventions: MySQL 8.4, utf8mb4, WGS84 geo)."""

from __future__ import annotations

from sqlalchemy import BigInteger
from sqlalchemy.dialects.mysql import BIGINT, DATETIME
from sqlalchemy.types import UserDefinedType

#: BIGINT UNSIGNED — the arch §8 PK/FK id type.
BigIntUnsigned = BigInteger().with_variant(BIGINT(unsigned=True), "mysql")

#: DATETIME with millisecond precision (arch §8.0: timestamps are DATETIME(3)).
DT3 = DATETIME(fsp=3)


class Point4326(UserDefinedType):
    """``POINT SRID 4326`` — WGS84 lat/lng geometry (arch §8.0 geo convention).

    SQLAlchemy's MySQL dialect exposes no geometry types, so the column DDL is
    emitted verbatim. Values are written via ``ST_GeomFromText('POINT(lng lat)', 4326)``.
    """

    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "POINT SRID 4326"
