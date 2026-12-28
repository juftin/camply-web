"""In-app password login, credential rotation, session management, and logout."""

import base64
import datetime
import hashlib
import re
import secrets
import time
import uuid
from typing import Annotated, Any, Literal

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from camply.db.models import User as UserDB
from camply.db.models import UserSession
from camply.server.auth import (
    NATIVE_SESSION_AUDIENCE,
    NATIVE_SESSION_TOKEN_HEADER,
    CurrentUserDep,
    _get_or_create_admin_user,
    clear_session_cookies,
    hash_password_async,
    require_password_not_expired,
    session_credential_version,
    session_signing_key,
    verify_password_async,
)
from camply.server.client_ip import resolve_client_ip
from camply.server.config import NATIVE_WEBVIEW_ORIGINS, AuthMode, backend_config
from camply.server.dependencies import SessionDep
from camply.server.routers.me import serialize_me_response
from camply.server.schemas import (
    ChangePasswordRequest,
    MeResponse,
    NativeLoginApprovalRequest,
    NativeLoginCodeRequest,
    NativeLoginCodeResponse,
    NativeLoginExchangeRequest,
    SessionLoginRequest,
    UserSessionItem,
    UserSessionListResponse,
)

session_router = APIRouter(tags=["auth"])

_SESSION_PRUNE_GRACE_DAYS: int = 7
_MAX_USER_AGENT_LENGTH: int = 512
_MAX_IP_ADDRESS_LENGTH: int = 64
_NATIVE_LOGIN_CODE_AUDIENCE: str = "camply:native-login-code"
_NATIVE_LOGIN_CODE_TTL_SECONDS: int = 120
_SESSION_RESPONSE: dict[int | str, dict[str, Any]] = {
    200: {
        "headers": {
            NATIVE_SESSION_TOKEN_HEADER: {
                "description": "Bearer credential issued for a native password session.",
                "schema": {"type": "string"},
            }
        }
    }
}


def _extract_client_ip(request: Request) -> str | None:
    """Read the middleware-resolved client IP or derive it via the trusted proxy policy."""
    cached = getattr(request.state, "camply_client_ip", None)
    if isinstance(cached, str) and cached:
        return cached[:_MAX_IP_ADDRESS_LENGTH]
    resolved = resolve_client_ip(request)
    if resolved is not None:
        return str(resolved)[:_MAX_IP_ADDRESS_LENGTH]
    return None


async def _create_user_session(
    session: AsyncSession,
    user: UserDB,
    request: Request,
    *,
    browser_session_id: uuid.UUID | None = None,
) -> UserSession:
    """Persist a new server-side session and prune long-expired rows for this user."""
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    prune_cutoff = now - datetime.timedelta(days=_SESSION_PRUNE_GRACE_DAYS)
    await session.execute(
        delete(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.expires_at < prune_cutoff,
        )
    )
    raw_user_agent = request.headers.get("User-Agent")
    user_agent = raw_user_agent[:_MAX_USER_AGENT_LENGTH] if raw_user_agent else None
    db_session = UserSession(
        user_id=user.id,
        browser_session_id=browser_session_id,
        user_agent=user_agent,
        ip_address=_extract_client_ip(request),
        created_at=now,
        expires_at=now + datetime.timedelta(seconds=backend_config.session_max_age),
    )
    session.add(db_session)
    await session.flush()
    return db_session


def _issue_password_session(
    response: Response, user: UserDB, session_id: uuid.UUID, *, native: bool
) -> None:
    """Issue a bounded credential for the selected password-session transport."""
    claims = {
        "sub": user.email,
        "jti": str(session_id),
        "credentials": session_credential_version(user),
        "exp": int(time.time()) + backend_config.session_max_age,
    }
    response.headers["Cache-Control"] = "no-store"
    if native:
        response.headers[NATIVE_SESSION_TOKEN_HEADER] = jwt.encode(
            {**claims, "aud": NATIVE_SESSION_AUDIENCE},
            session_signing_key(),
            algorithm="HS256",
        )
        return

    csrf = secrets.token_urlsafe(32)
    cookie = jwt.encode(
        {**claims, "csrf": csrf}, session_signing_key(), algorithm="HS256"
    )
    response.set_cookie(
        key="camply_session",
        value=cookie,
        max_age=backend_config.session_max_age,
        httponly=True,
        secure=backend_config.session_cookie_secure,
        samesite="strict",
    )
    response.set_cookie(
        key="camply_csrf",
        value=csrf,
        max_age=backend_config.session_max_age,
        secure=backend_config.session_cookie_secure,
        samesite="strict",
    )


def require_session_mode() -> None:
    """Expose password-session operations only when the owner enables them."""
    if backend_config.auth_mode != AuthMode.SESSION:
        raise HTTPException(status_code=404, detail="Password login is not enabled")


def require_trusted_origin(request: Request) -> None:
    """Reject browser login requests originating from an untrusted website."""
    origin = request.headers.get("Origin")
    same_origin = f"{request.url.scheme}://{request.url.netloc}"
    if (
        origin
        and origin != same_origin
        and origin not in backend_config.cors_origins
        and not (
            backend_config.cors_origin_regex
            and re.fullmatch(backend_config.cors_origin_regex, origin)
        )
    ):
        raise HTTPException(status_code=403, detail="Untrusted login origin")


async def _authenticate_password_credentials(
    session: AsyncSession, username: str, password: str
) -> UserDB:
    """Validate password-session credentials and return the authenticated user."""
    is_bootstrap_login = secrets.compare_digest(
        username.encode(), (backend_config.login_username or "").encode()
    )
    email = backend_config.admin_email if is_bootstrap_login else username
    stmt = select(UserDB).where(func.lower(UserDB.email) == email.lower())
    db_user = (await session.execute(stmt)).scalar_one_or_none()
    if db_user is not None and db_user.password_hash is not None:
        password_matches = await verify_password_async(password, db_user.password_hash)
    else:
        password_matches = is_bootstrap_login and secrets.compare_digest(
            password.encode(), (backend_config.login_password or "").encode()
        )
    if not password_matches:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    user = await _get_or_create_admin_user(session) if is_bootstrap_login else db_user
    assert user is not None
    return user


def _pkce_s256_challenge(verifier: str) -> str:
    """Compute an RFC 7636 S256 PKCE code challenge from a verifier string."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


@session_router.post("/login", responses=_SESSION_RESPONSE)
async def login(
    body: SessionLoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    transport: Annotated[
        Literal["bearer"] | None, Header(alias="X-Camply-Session-Transport")
    ] = None,
) -> MeResponse:
    """Validate credentials and establish an expiring signed session."""
    require_session_mode()
    if transport == "bearer":
        if request.headers.get("Origin") not in NATIVE_WEBVIEW_ORIGINS:
            raise HTTPException(status_code=403, detail="Untrusted native login origin")
    else:
        require_trusted_origin(request)

    user = await _authenticate_password_credentials(
        session=session, username=body.username, password=body.password
    )
    db_session = await _create_user_session(session=session, user=user, request=request)
    session_id = db_session.id
    await session.commit()
    await session.refresh(user)
    _issue_password_session(
        response,
        user=user,
        session_id=session_id,
        native=transport == "bearer",
    )
    return await serialize_me_response(session=session, user=user)


@session_router.post("/login/native-code")
async def create_native_login_code(
    body: NativeLoginCodeRequest,
    request: Request,
    response: Response,
    session: SessionDep,
) -> NativeLoginCodeResponse:
    """Validate password credentials in a trusted browser and issue a single-use PKCE handoff code."""
    require_session_mode()
    require_trusted_origin(request)
    user = await _authenticate_password_credentials(
        session=session, username=body.username, password=body.password
    )
    return await _issue_native_code(
        session, user, request, response, body.code_challenge
    )


@session_router.post("/login/native-approval")
async def approve_native_login(
    body: NativeLoginApprovalRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> NativeLoginCodeResponse:
    """Approve a native sign-in using an authenticated browser session."""
    require_session_mode()
    require_trusted_origin(request)
    if current_user.native_session or current_user.session_id is None:
        raise HTTPException(status_code=403, detail="Browser session required")
    if current_user.id != body.expected_user_id:
        raise HTTPException(
            status_code=409, detail="The browser account changed. Reload to continue."
        )
    user = await session.get(UserDB, current_user.id)
    if user is None:
        raise HTTPException(status_code=401, detail="Session expired")
    return await _issue_native_code(
        session,
        user,
        request,
        response,
        body.code_challenge,
        browser_session_id=current_user.session_id,
    )


async def _issue_native_code(
    session: AsyncSession,
    user: UserDB,
    request: Request,
    response: Response,
    challenge: str,
    *,
    browser_session_id: uuid.UUID | None = None,
) -> NativeLoginCodeResponse:
    """Issue a short-lived single-use handoff code."""
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    if browser_session_id is not None and not await _lock_active_browser(
        session, user.id, browser_session_id, now
    ):
        raise HTTPException(status_code=401, detail="Browser session expired")
    handoff_session = UserSession(
        user_id=user.id,
        browser_session_id=browser_session_id,
        user_agent=None,
        ip_address=_extract_client_ip(request),
        created_at=now,
        expires_at=now + datetime.timedelta(seconds=_NATIVE_LOGIN_CODE_TTL_SECONDS),
    )
    session.add(handoff_session)
    await session.flush()
    handoff_id = handoff_session.id
    await session.commit()
    code = jwt.encode(
        {
            "sub": user.email,
            "jti": str(handoff_id),
            "credentials": session_credential_version(user),
            "code_challenge": challenge,
            "aud": _NATIVE_LOGIN_CODE_AUDIENCE,
            "exp": int(time.time()) + _NATIVE_LOGIN_CODE_TTL_SECONDS,
        },
        session_signing_key(),
        algorithm="HS256",
    )
    response.headers["Cache-Control"] = "no-store"
    return NativeLoginCodeResponse(code=code)


async def _lock_active_browser(
    session: AsyncSession,
    user_id: uuid.UUID,
    browser_id: uuid.UUID,
    now: datetime.datetime,
) -> bool:
    """Serialize approval and redemption with sign-out of the linked sessions."""
    stmt = (
        select(UserSession.id)
        .where(
            UserSession.id == browser_id,
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
        .with_for_update()
    )
    return (await session.scalar(stmt)) is not None


@session_router.post("/login/exchange", responses=_SESSION_RESPONSE)
async def exchange_native_login_code(
    body: NativeLoginExchangeRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    transport: Annotated[
        Literal["cookie"] | None, Header(alias="X-Camply-Session-Transport")
    ] = None,
) -> MeResponse:
    """Exchange a single-use handoff code for an isolated app session."""
    require_session_mode()
    if transport == "cookie":
        if not request.headers.get("Origin"):
            raise HTTPException(status_code=403, detail="Browser origin required")
        require_trusted_origin(request)
    elif request.headers.get("Origin") not in NATIVE_WEBVIEW_ORIGINS:
        raise HTTPException(status_code=403, detail="Untrusted native login origin")

    invalid_code = HTTPException(
        status_code=401, detail="Invalid or expired login code"
    )
    try:
        payload = jwt.decode(
            body.code,
            session_signing_key(),
            algorithms=["HS256"],
            audience=_NATIVE_LOGIN_CODE_AUDIENCE,
            options={"require": ["sub", "jti", "credentials", "code_challenge", "exp"]},
        )
        handoff_id = uuid.UUID(str(payload["jti"]))
    except (jwt.InvalidTokenError, ValueError):
        raise invalid_code from None

    expected_challenge = payload.get("code_challenge")
    if not isinstance(expected_challenge, str) or not secrets.compare_digest(
        _pkce_s256_challenge(body.code_verifier), expected_challenge
    ):
        raise invalid_code

    stmt = select(UserDB).where(func.lower(UserDB.email) == str(payload["sub"]).lower())
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is None or not secrets.compare_digest(
        str(payload["credentials"]), session_credential_version(user)
    ):
        raise invalid_code

    now = datetime.datetime.now(tz=datetime.timezone.utc)
    browser_session_id = await session.scalar(
        select(UserSession.browser_session_id).where(
            UserSession.id == handoff_id,
            UserSession.user_id == user.id,
        )
    )
    if browser_session_id is not None and not await _lock_active_browser(
        session, user.id, browser_session_id, now
    ):
        raise invalid_code

    consumed = (
        await session.execute(
            delete(UserSession)
            .where(
                UserSession.id == handoff_id,
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
            )
            .returning(UserSession.id)
        )
    ).scalar_one_or_none()
    if consumed is None:
        await session.rollback()
        raise invalid_code

    db_session = await _create_user_session(
        session=session,
        user=user,
        request=request,
        browser_session_id=browser_session_id,
    )
    session_id = db_session.id
    await session.commit()
    await session.refresh(user)
    _issue_password_session(
        response,
        user=user,
        session_id=session_id,
        native=transport != "cookie",
    )
    return await serialize_me_response(session=session, user=user)


@session_router.post("/change-password", responses=_SESSION_RESPONSE)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> MeResponse:
    """Change user password, revoke prior sessions, and refresh this browser's session."""
    require_session_mode()
    stmt = select(UserDB).where(UserDB.id == current_user.id)
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    password_verified = False
    if user.password_hash is not None:
        password_verified = await verify_password_async(
            body.current_password, user.password_hash
        )
    elif (
        user.email == backend_config.admin_email
        and backend_config.login_password is not None
    ):
        password_verified = secrets.compare_digest(
            body.current_password.encode(), backend_config.login_password.encode()
        )

    if not password_verified:
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    now = datetime.datetime.now(tz=datetime.timezone.utc)
    user.password_hash = await hash_password_async(body.new_password)
    user.must_change_password = False
    await session.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    new_db_session = await _create_user_session(
        session=session, user=user, request=request
    )
    new_session_id = new_db_session.id
    await session.commit()
    await session.refresh(user)
    _issue_password_session(
        response,
        user=user,
        session_id=new_session_id,
        native=current_user.native_session,
    )
    return await serialize_me_response(session=session, user=user)


@session_router.post("/logout", status_code=204)
async def logout(current_user: CurrentUserDep, session: SessionDep) -> Response:
    """Revoke the current session and sessions linked by browser approval."""
    require_session_mode()
    if current_user.session_id is not None:
        browser_id = (
            await session.scalar(
                select(UserSession.browser_session_id).where(
                    UserSession.id == current_user.session_id,
                    UserSession.user_id == current_user.id,
                )
            )
            or current_user.session_id
        )
        # Approval and redemption lock the same browser record before adding a linked session.
        await session.scalar(
            select(UserSession.id)
            .where(
                UserSession.id == browser_id,
                UserSession.user_id == current_user.id,
            )
            .with_for_update()
        )
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        await session.execute(
            update(UserSession)
            .where(
                UserSession.user_id == current_user.id,
                UserSession.revoked_at.is_(None),
                or_(
                    UserSession.id == browser_id,
                    UserSession.browser_session_id == browser_id,
                ),
            )
            .values(revoked_at=now)
        )
        await session.commit()
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    if not current_user.native_session:
        clear_session_cookies(response)
    return response


@session_router.get(
    "/me/sessions",
    dependencies=[
        Depends(require_session_mode),
        Depends(require_password_not_expired),
    ],
)
async def list_my_sessions(
    current_user: CurrentUserDep,
    session: SessionDep,
) -> UserSessionListResponse:
    """List active password sessions belonging to the authenticated user."""
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    stmt = (
        select(UserSession)
        .where(
            UserSession.user_id == current_user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
        .order_by(UserSession.created_at.desc(), UserSession.id.desc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    return UserSessionListResponse(
        items=[
            UserSessionItem(
                id=row.id,
                user_agent=row.user_agent,
                ip_address=row.ip_address,
                created_at=row.created_at,
                expires_at=row.expires_at,
                is_current=(row.id == current_user.session_id),
            )
            for row in rows
        ]
    )


@session_router.delete(
    "/me/sessions/{session_id}",
    status_code=204,
    dependencies=[
        Depends(require_session_mode),
        Depends(require_password_not_expired),
    ],
)
async def revoke_my_session(
    session_id: uuid.UUID,
    current_user: CurrentUserDep,
    session: SessionDep,
) -> Response:
    """Revoke a specific password session owned by the authenticated user."""
    stmt = select(UserSession).where(
        UserSession.id == session_id,
        UserSession.user_id == current_user.id,
    )
    db_session = (await session.execute(stmt)).scalar_one_or_none()
    if db_session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if db_session.revoked_at is None:
        db_session.revoked_at = datetime.datetime.now(tz=datetime.timezone.utc)
        await session.commit()

    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    if session_id == current_user.session_id:
        clear_session_cookies(response)
    return response
