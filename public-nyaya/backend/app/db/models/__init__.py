"""Model registry — import every model so Base.metadata is complete."""

from app.db.models.drive import (
    DriveConnection,
    DriveFolder,
    DrivePermission,
    DriveSyncLog,
)
from app.db.models.gazetteer import City, District, Locality, State
from app.db.models.identity import (
    AuditLog,
    DeletionRequest,
    EmailVerification,
    User,
    UserConsent,
    UserProfile,
    UserRole,
    UserSession,
)
from app.db.models.system_settings import SystemSetting

__all__ = [
    "AuditLog",
    "City",
    "DeletionRequest",
    "District",
    "DriveConnection",
    "DriveFolder",
    "DrivePermission",
    "DriveSyncLog",
    "EmailVerification",
    "Locality",
    "State",
    "SystemSetting",
    "User",
    "UserConsent",
    "UserProfile",
    "UserRole",
    "UserSession",
]
