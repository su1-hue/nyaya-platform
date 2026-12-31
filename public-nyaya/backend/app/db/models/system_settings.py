"""system_settings — typed, versioned key/value config (arch §8.1).

Holds launch-critical config such as ``case_number_prefix`` (CD-1) and the
recommendation weights; admin-editable in Phase 7, seed-set in Phase 0.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Integer, String
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SystemSetting(Base):
    __tablename__ = "system_settings"

    setting_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    value_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False)
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
