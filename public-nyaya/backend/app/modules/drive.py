"""Drive group (arch §21.5) — OAuth connect, callback, accounts (F2.2).

Flow (arch §9.1):
1. ``POST /drive/connect`` — authenticated; inserts a ``pending``
   ``drive_connections`` row, mints a single-use ``state`` (Redis
   ``dr:state:*``, G-14) bound to PKCE + scope level, returns the
   accounts.google.com authorization URL.
2. ``GET /drive/callback`` — consumes the state, exchanges the code
   server-side, asserts the granted scope set (§9.2), validates the
   id_token claims, encrypts the refresh token (§9.5), activates the
   connection (adopting any existing row for the same Google subject,
   §9.9 reconnect semantics), audits, enqueues the root bootstrap, and
   redirects to the app.
3. ``GET /drive/accounts`` — the user's connections with readiness.

Disconnect/resync (F2.6) and the sync sweep (F2.5) extend this router.
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from functools import lru_cache

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, success_envelope
from app.core.request_context import request_id_var
from app.db.models.drive import DriveConnection, DriveFolder
from app.db.session import get_db
from app.schemas.drive import DriveConnectRequest
from app.services.audit import write_audit
from app.services.drive_crypto import encrypt_refresh_token
from app.services.drive_oauth import (
    STATE_TTL_SECONDS,
    get_state_store,
    new_state,
    scope_level_for_request,
    scopes_for_level,
)
from app.services.google_drive import (
    GoogleClient,
    GoogleExchangeError,
    InvalidIdTokenError,
    ScopeCreepError,
    assert_scopes,
    build_authorize_url,
    parse_id_token,
    pkce_pair,
)
from app.services.sessions import get_current_user
from app.services.tokens import utcnow
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/drive", tags=["drive"])

BOOTSTRAP_TASK = "app.workers.tasks.sync.drive_bootstrap_tree"


@lru_cache(maxsize=1)
def get_google_client() -> GoogleClient:
    """Dependency so tests can override the transport (mock Google)."""
    return GoogleClient()


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# --- POST /drive/connect (arch §21.5, §33.1) ----------------------------------


@router.post("/connect", status_code=201)
def drive_connect(
    request: Request,
    payload: DriveConnectRequest,
    db: Session = Depends(get_db),  # noqa: B008
    user=Depends(get_current_user),  # noqa: B008
) -> dict:
    """Initiate the OAuth flow: pending row + state + authorize URL."""
    # Dup check (§33.1): an in-flight flow already exists. Pre-OAuth the
    # only account-agnostic signal is the pending row; the (user, subject)
    # unique key catches the rest at callback time (reconnect adopts).
    in_flight = db.scalar(
        select(DriveConnection.id).where(
            DriveConnection.user_id == user.id,
            DriveConnection.status == "pending",
        )
    )
    if in_flight is not None:
        raise AppError(
            "drive.already_connected",
            "A Drive connection is already in progress; finish or cancel it first.",
            status_code=409,
        )

    pending = DriveConnection(
        user_id=user.id,
        google_subject="",
        scope_level=scope_level_for_request(payload.scope_level),
        status="pending",
        refresh_token_enc=b"",
        token_nonce=b"",
        token_key_version=0,
    )
    db.add(pending)
    db.flush()

    state = new_state()
    verifier, challenge = pkce_pair()
    get_state_store().put(
        state,
        json.dumps(
            {
                "connection_id": pending.id,
                "user_id": user.id,
                "scope_level": payload.scope_level,
                "code_verifier": verifier,
            }
        ),
        STATE_TTL_SECONDS,
    )

    settings = get_settings()
    authorize_url = build_authorize_url(
        client_id=settings.drive_client_id,
        redirect_uri=settings.drive_redirect_uri,
        scopes=scopes_for_level(payload.scope_level),
        state=state,
        code_challenge=challenge,
    )

    write_audit(
        db,
        action="drive.connect_started",
        actor_type="user",
        actor_id=user.id,
        actor_ip=_client_ip(request),
        target_kind="drive_connection",
        target_id=pending.id,
        after_state={"scope_level": payload.scope_level, "status": "pending"},
    )
    db.commit()

    return success_envelope(
        {"authorize_url": authorize_url, "pending_connection_id": pending.id},
        request_id_var.get(),
    )


# --- GET /drive/callback (arch §21.5, §33.1) ----------------------------------


@router.get("/callback")
def drive_callback(
    request: Request,
    google_client: GoogleClient = Depends(get_google_client),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> RedirectResponse:
    """Finish the OAuth flow: state → exchange → assert → persist → 302."""
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    if not code or not state:
        raise AppError(
            "drive.state_mismatch", "Missing OAuth callback parameters.", status_code=400
        )

    blob = get_state_store().consume(state)
    if blob is None:
        # Uniform for unknown / expired / already-used state — no oracle.
        raise AppError(
            "drive.state_mismatch", "OAuth state is invalid or has expired.", status_code=400
        )
    flow = json.loads(blob)

    settings = get_settings()
    try:
        tokens = google_client.exchange_code(
            code=code,
            code_verifier=flow["code_verifier"],
            redirect_uri=settings.drive_redirect_uri,
            client_id=settings.drive_client_id,
            client_secret=settings.drive_client_secret,
        )
    except GoogleExchangeError as exc:
        logger.warning("drive callback: token exchange failed: %s", exc.detail)
        raise AppError(
            "drive.exchange_failed",
            "Could not exchange the authorization code.",
            status_code=502,
        ) from exc

    requested = scopes_for_level(flow["scope_level"])
    try:
        assert_scopes(tokens.get("scope", ""), requested)
    except ScopeCreepError as exc:
        raise AppError(
            "drive.scope_creep",
            "The granted Google scopes exceed the requested minimum.",
            status_code=400,
        ) from exc

    try:
        claims = parse_id_token(tokens["id_token"], client_id=settings.drive_client_id)
    except (InvalidIdTokenError, KeyError) as exc:
        raise AppError(
            "drive.invalid_id_token", "The Google identity token is invalid.", status_code=400
        ) from exc
    google_subject = claims["sub"]

    try:
        info = google_client.get_userinfo(tokens["access_token"])
    except GoogleExchangeError as exc:
        raise AppError(
            "drive.exchange_failed",
            "Could not read the Google account profile.",
            status_code=502,
        ) from exc

    token_blob, token_nonce, key_version = encrypt_refresh_token(tokens["refresh_token"])
    now = utcnow()
    expires_in = int(tokens.get("expires_in", 3599))

    pending = db.get(DriveConnection, flow["connection_id"])
    if pending is None or pending.user_id != flow["user_id"]:
        raise AppError(
            "drive.state_mismatch", "OAuth state is invalid or has expired.", status_code=400
        )

    # Reconnect semantics (§9.9): a grant for the same Google subject
    # adopts the existing row (whatever its status) and retires the
    # pending row; otherwise the pending row becomes the connection.
    existing = db.scalar(
        select(DriveConnection).where(
            DriveConnection.user_id == flow["user_id"],
            DriveConnection.google_subject == google_subject,
        )
    )
    target = existing if existing is not None else pending
    if existing is not None:
        db.delete(pending)

    target.google_subject = google_subject
    target.account_email = info.get("email")
    target.account_name = info.get("name")
    target.scope_level = scope_level_for_request(flow["scope_level"])
    target.status = "active"
    target.refresh_token_enc = token_blob
    target.token_nonce = token_nonce
    target.token_key_version = key_version
    target.access_expires_at = now + timedelta(seconds=expires_in)
    target.last_refresh_at = now
    target.last_valid_at = now
    target.revoked_at = None
    target.disconnect_reason = None

    write_audit(
        db,
        action="drive.connected",
        actor_type="user",
        actor_id=flow["user_id"],
        actor_ip=_client_ip(request),
        target_kind="drive_connection",
        target_id=target.id,
        after_state={
            "account_email": info.get("email"),
            "scope_level": flow["scope_level"],
            "status": "active",
        },
    )
    db.commit()
    connection_id = target.id

    # Root bootstrap is asynchronous (worker, sync queue) — §9.3/§9.4.
    celery_app.send_task(BOOTSTRAP_TASK, args=[connection_id])

    base = settings.public_base_url.rstrip("/")
    return RedirectResponse(url=f"{base}/drive?connected={connection_id}", status_code=302)


# --- GET /drive/accounts (arch §21.5) ------------------------------------------


@router.get("/accounts")
def drive_accounts(
    db: Session = Depends(get_db),  # noqa: B008
    user=Depends(get_current_user),  # noqa: B008
) -> dict:
    """The user's Google connections and root-folder readiness."""
    rows = db.scalars(
        select(DriveConnection)
        .where(DriveConnection.user_id == user.id)
        .order_by(DriveConnection.id)
    ).all()
    data = []
    for row in rows:
        ready = False
        if row.root_folder_id:
            ready = (
                db.scalar(
                    select(DriveFolder.id).where(
                        DriveFolder.connection_id == row.id,
                        DriveFolder.drive_id == row.root_folder_id,
                        DriveFolder.status == "created",
                    )
                )
                is not None
            )
        data.append(
            {
                "connection_id": row.id,
                "account_email": row.account_email,
                "scope_level": row.scope_level,
                "status": row.status,
                "root_folder_ready": ready,
            }
        )
    return success_envelope(data, request_id_var.get())
