"""Worker tasks. Namespaced by pipeline stage for queue routing."""

from app.workers.tasks.common import ping

__all__ = ["ping"]
