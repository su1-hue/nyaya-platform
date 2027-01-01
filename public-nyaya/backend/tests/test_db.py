"""DB-dependent behavior: readyz happy path with live dependencies (F0.3)."""

from __future__ import annotations


def test_readyz_ok_when_dependencies_up(client, monkeypatch):
    import redis as redis_lib

    import app.db.session as session_mod

    class _FakeConn:
        def execute(self, *args, **kwargs):
            return None

    class _FakeConnCtx:
        def __enter__(self):
            return _FakeConn()

        def __exit__(self, *exc):
            return False

    class _FakeEngine:
        def connect(self):
            return _FakeConnCtx()

    class _FakeRedis:
        @classmethod
        def from_url(cls, url, **kwargs):
            return cls()

        def ping(self):
            return True

        def close(self):
            pass

    monkeypatch.setattr(session_mod, "get_engine", lambda: _FakeEngine())
    monkeypatch.setattr(redis_lib, "Redis", _FakeRedis)

    resp = client.get("/readyz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["checks"] == {"mysql": "ok", "redis": "ok"}
