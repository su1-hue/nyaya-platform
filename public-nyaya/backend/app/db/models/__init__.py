"""Model registry — import every model so Base.metadata is complete."""

from app.db.models.system_settings import SystemSetting

__all__ = ["SystemSetting"]
