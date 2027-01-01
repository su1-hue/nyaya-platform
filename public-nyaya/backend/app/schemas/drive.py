"""Pydantic schemas for the drive group (arch §21.5)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class DriveConnectRequest(BaseModel):
    """POST /drive/connect (arch §21.5).

    ``scope_level`` selects the Google scope set (§9.2): the default
    app-scoped ``drive.file`` (read/write only app-created files) or
    ``drive.readonly`` for import-only connections.
    """

    scope_level: Literal["drive.file", "drive.readonly"] = "drive.file"
