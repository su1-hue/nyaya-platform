"""Google OAuth + Drive API client (arch §9.1, §9.2, §21.5).

All outbound Google calls go through this module so the circuit-breaker
wrapper (arch §34.4 F-6) has a single choke point (F2.6).

Trust boundary: the token endpoint is reached over TLS from the server;
the ``id_token`` is only accepted from that response. Its claims are
validated (iss/aud/exp/iat) but not JWKS-signature-verified — the
confidential-client exchange over TLS is the authenticity guarantee.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx

from app.services.tokens import utcnow

OPENID_SCOPE = "openid"
SCOPE_DRIVE_FILE = "https://www.googleapis.com/auth/drive.file"
SCOPE_DRIVE_READONLY = "https://www.googleapis.com/auth/drive.readonly"
#: Full Drive scope — explicitly NEVER requested; rejected if granted (§9.2).
SCOPE_DRIVE_FULL = "https://www.googleapis.com/auth/drive"

TOKEN_PATH = "/token"
USERINFO_PATH = "/userinfo"
_ID_TOKEN_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})
_CLOCK_SKEW = timedelta(seconds=60)


class GoogleClient:
    """Thin OAuth/Drive API client. Injectable transport for tests."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 10.0,
    ) -> None:
        # base_url (tests) puts token + userinfo under one host; production
        # uses Google's two real endpoints.
        self._token_url = (
            f"{base_url}{TOKEN_PATH}" if base_url else "https://oauth2.googleapis.com/token"
        )
        self._userinfo_url = (
            f"{base_url}{USERINFO_PATH}"
            if base_url
            else "https://www.googleapis.com/oauth2/v3/userinfo"
        )
        self._http = httpx.Client(transport=transport, timeout=timeout)

    def close(self) -> None:
        self._http.close()

    def exchange_code(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str,
        client_id: str,
        client_secret: str,
    ) -> dict:
        """Authorization-code exchange (server-side only, §9.1)."""
        resp = self._http.post(
            self._token_url,
            data={
                "code": code,
                "grant_type": "authorization_code",
                "code_verifier": code_verifier,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "client_secret": client_secret,
            },
        )
        if resp.status_code >= 400:
            raise GoogleExchangeError(resp)
        return resp.json()

    def get_userinfo(self, access_token: str) -> dict:
        """Account email/name for the access token (§9.1: GET about)."""
        resp = self._http.get(
            self._userinfo_url, headers={"Authorization": f"Bearer {access_token}"}
        )
        if resp.status_code >= 400:
            raise GoogleExchangeError(resp)
        return resp.json()


class GoogleExchangeError(RuntimeError):
    """Google token/userinfo endpoint answered with an error."""

    def __init__(self, resp: httpx.Response) -> None:
        try:
            detail = resp.json().get("error", "")
        except Exception:  # noqa: BLE001 — non-JSON error body
            detail = resp.text[:200]
        super().__init__(f"google endpoint error {resp.status_code}: {detail}")
        self.status_code = resp.status_code
        self.detail = detail


# --- PKCE + authorize URL + scope assertion (pure, unit-tested) ---------------


def pkce_pair() -> tuple[str, str]:
    """Return ``(code_verifier, code_challenge)`` — S256, RFC 7636."""
    verifier = base64.urlsafe_b64encode(os.urandom(32)).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_authorize_url(
    *,
    client_id: str,
    redirect_uri: str,
    scopes: list[str],
    state: str,
    code_challenge: str,
) -> str:
    """accounts.google.com authorization URL (confidential client + PKCE).

    ``prompt=consent`` forces the account chooser so a second Google
    account can be connected (M-3.1) instead of silently reusing the
    first.
    """
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "consent",
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


def assert_scopes(granted: str, requested: list[str]) -> None:
    """Reject scope creep (§9.2): the granted set must equal the requested
    set and must never include the full ``drive`` scope.

    Raises :class:`ScopeCreepError`.
    """
    granted_set = {s for s in granted.split() if s}
    if SCOPE_DRIVE_FULL in granted_set:
        raise ScopeCreepError("full drive scope granted")
    unexpected = granted_set - set(requested)
    if unexpected:
        raise ScopeCreepError(f"unexpected scopes granted: {sorted(unexpected)}")
    if SCOPE_DRIVE_FILE not in granted_set:
        raise ScopeCreepError("requested drive.file scope was not granted")


class ScopeCreepError(ValueError):
    """The granted scope set violates §9.2 data minimization."""


def parse_id_token(id_token: str, *, client_id: str, now: datetime | None = None) -> dict:
    """Validate and decode the ``id_token`` claims (no JWKS verification —
    see module docstring for the trust boundary).

    Returns the claims dict; raises :class:`InvalidIdTokenError`.
    """
    now = now or utcnow()
    try:
        payload_b64 = id_token.split(".")[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload_b64))
    except Exception as exc:  # noqa: BLE001 — malformed token
        raise InvalidIdTokenError("malformed id_token") from exc
    if claims.get("iss") not in _ID_TOKEN_ISSUERS:
        raise InvalidIdTokenError("bad issuer")
    aud = claims.get("aud")
    audiences = aud if isinstance(aud, list) else [aud]
    if client_id not in audiences:
        raise InvalidIdTokenError("bad audience")
    try:
        # Epoch claims -> naive UTC, matching utcnow() (tz-naive UTC columns).
        exp = datetime.fromtimestamp(int(claims["exp"]), tz=UTC).replace(tzinfo=None)
        iat = datetime.fromtimestamp(int(claims["iat"]), tz=UTC).replace(tzinfo=None)
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidIdTokenError("missing time claims") from exc
    if exp + _CLOCK_SKEW < now:
        raise InvalidIdTokenError("expired id_token")
    if iat > now + _CLOCK_SKEW:
        raise InvalidIdTokenError("id_token issued in the future")
    if not claims.get("sub"):
        raise InvalidIdTokenError("missing sub claim")
    return claims


class InvalidIdTokenError(ValueError):
    """id_token failed claim validation."""
