"""用户认证和用户数据访问。"""

from __future__ import annotations

import hashlib
import re
import secrets
from sqlite3 import IntegrityError
import time
from typing import Any, Literal

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from backend.config import settings
from backend.database import get_db_connection
from backend.media import public_media_url

UserRole = Literal["admin", "user"]
DELETED_USER_DISPLAY_NAME = "已注销用户"
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,32}$")
bearer_scheme = HTTPBearer(auto_error=False)
SESSION_COOKIE_NAME = "campus_wiki_session"


def format_user(row: dict[str, Any]) -> dict[str, Any]:
    """把 users 表行转换为 API 约定的 User JSON。"""

    return {
        "id": row["id"],
        "username": row["username"],
        "displayName": row.get("nickname"),
        "avatarUrl": central_avatar_url(row.get("sub")) or public_media_url(row.get("avatar_url")),
        "accountUrl": f"{settings.oidc_issuer}/account",
        "role": row["role"],
        "isActive": bool(row.get("is_active")),
        "campusVerified": bool(row.get("campus_verified")),
        "emailVerified": bool(row.get("email_verified")),
        "linkedPersonId": row.get("person_id"),
        "createdAt": row.get("created_at"),
    }


def public_user_identity(
    row: dict[str, Any],
    *,
    id_key: str,
    username_key: str,
    display_name_key: str,
    avatar_url_key: str,
    deleted_at_key: str,
    auth_sub_key: str | None = None,
    campus_verified_key: str | None = None,
) -> dict[str, Any]:
    """格式化管理员发布内容的署名。"""

    deleted = bool(row.get(deleted_at_key))
    result = {
        "id": row.get(id_key),
        "username": None if deleted else row.get(username_key),
        "displayName": DELETED_USER_DISPLAY_NAME if deleted else row.get(display_name_key),
        "avatarUrl": (
            None
            if deleted
            else central_avatar_url(row.get(auth_sub_key))
            or public_media_url(row.get(avatar_url_key))
        ),
        "deleted": deleted,
    }
    if campus_verified_key is not None:
        result["campusVerified"] = False if deleted else bool(row.get(campus_verified_key))
    return result


def central_avatar_url(sub: Any) -> str | None:
    subject = str(sub or "").strip()
    return f"{settings.oidc_issuer}/avatars/{subject}" if subject else None


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(
    user_id: int,
    *,
    sub: str | None = None,
    sid: str | None = None,
) -> str:
    """Create a database-backed opaque session and return its raw token."""

    now = int(time.time())
    token = secrets.token_urlsafe(48)
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO auth_sessions
                  (token_hash, user_id, sub, sid, created_at, last_seen_at,
                   idle_expires_at, absolute_expires_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    _token_digest(token),
                    user_id,
                    sub,
                    sid,
                    now,
                    now,
                    now + settings.auth_session_idle_seconds,
                    now + settings.auth_session_absolute_seconds,
                ),
            )
    return token


def _session_record(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    now = int(time.time())
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT s.id AS auth_session_id, s.sub AS session_auth_sub,
                       s.sid AS auth_sid, s.idle_expires_at, s.absolute_expires_at,
                       s.revoked_at, u.*,
                       (SELECT MIN(p.id) FROM people p WHERE p.user_id = u.id) AS person_id
                FROM auth_sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = %s
                LIMIT 1
                """,
                (_token_digest(token),),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            if (
                row.get("revoked_at") is not None
                or int(row["idle_expires_at"]) <= now
                or int(row["absolute_expires_at"]) <= now
            ):
                cursor.execute(
                    "DELETE FROM auth_sessions WHERE id = %s", (row["auth_session_id"],)
                )
                return None
            next_idle = min(
                now + settings.auth_session_idle_seconds,
                int(row["absolute_expires_at"]),
            )
            cursor.execute(
                "UPDATE auth_sessions SET last_seen_at = %s, idle_expires_at = %s WHERE id = %s",
                (now, next_idle, row["auth_session_id"]),
            )
    return row


def get_current_user_from_token(token: str, request: Request) -> dict[str, Any]:
    row = _session_record(token)
    if row is None:
        raise HTTPException(status_code=401, detail="登录状态无效或已过期")
    row["email_verified"] = _central_status(request, row)["emailVerified"]
    user = format_user(row)
    if not user["isActive"]:
        raise HTTPException(status_code=403, detail="账号已被禁用")
    return user


def analytics_subject_from_token(token: str) -> str:
    """Read a valid Accounts subject without extending the Wiki session."""
    if not token:
        return ""
    now = int(time.time())
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """SELECT COALESCE(NULLIF(s.sub,''), u.sub) AS sub
                   FROM auth_sessions s JOIN users u ON u.id=s.user_id
                   WHERE s.token_hash=%s AND s.revoked_at IS NULL
                   AND s.idle_expires_at>%s AND s.absolute_expires_at>%s
                   AND u.is_active=TRUE LIMIT 1""",
                (_token_digest(token), now, now),
            )
            row = cursor.fetchone()
    return str(row.get("sub") or "") if row else ""


def revoke_session(token: str) -> None:
    if not token:
        return
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                "UPDATE auth_sessions SET revoked_at = %s WHERE token_hash = %s AND revoked_at IS NULL",
                (int(time.time()), _token_digest(token)),
            )


def revoke_sessions(
    *,
    user_id: int | None = None,
    sub: str | None = None,
    sid: str | None = None,
) -> int:
    filters = ["revoked_at IS NULL"]
    params: list[Any] = [int(time.time())]
    if user_id is not None:
        filters.append("user_id = %s")
        params.append(user_id)
    if sub is not None:
        filters.append("sub = %s")
        params.append(sub)
    if sid is not None:
        filters.append("sid = %s")
        params.append(sid)
    if len(filters) == 1:
        return 0
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                f"UPDATE auth_sessions SET revoked_at = %s WHERE {' AND '.join(filters)}",
                params,
            )
            return cursor.rowcount


def provision_oidc_user(
    *,
    sub: str,
    preferred_username: str,
    display_name: str,
) -> dict[str, Any]:
    """Return an existing local member or create one on first OIDC login."""

    sub = sub.strip()
    if not sub or len(sub) > 128:
        raise HTTPException(status_code=502, detail="账号中心返回了无效的用户标识")
    username = preferred_username.strip()[:64] or f"user-{sub[:8]}"
    name = display_name.strip()[:80] or username
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM users WHERE sub = %s LIMIT 1", (sub,))
                row = cursor.fetchone()
                if row is None:
                    role = "admin" if sub in settings.wiki_admin_auth_subs else "user"
                    cursor.execute(
                        """
                        INSERT INTO users
                          (username, nickname, role, is_active, sub)
                        VALUES (%s, %s, %s, 1, %s)
                        RETURNING *
                        """,
                        (username, name, role, sub),
                    )
                    row = cursor.fetchone()
                elif row["username"] != username or row["nickname"] != name:
                    cursor.execute("UPDATE users SET username=%s,nickname=%s WHERE id=%s", (username,name,row["id"]))
                    row.update(username=username,nickname=name)
    except IntegrityError as exc:
        # Concurrent callbacks for the same central identity may both observe no
        # member before one insert wins. Resolve that race by reading the winner.
        with get_db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM users WHERE sub = %s LIMIT 1", (sub,))
                row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=409, detail="本地成员创建冲突，请联系管理员") from exc
    if not row.get("is_active"):
        raise HTTPException(status_code=403, detail="本网站成员资格已被停用")
    return format_user(row)


def _request_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> str:
    cookie = request.cookies.get(SESSION_COOKIE_NAME, "")
    if cookie:
        return cookie
    return ""


def _central_status(request, row):
    from nethub_status import AccountStatusUnavailable, read_account_status
    sub = row.get("session_auth_sub") or row.get("sub")
    cached = getattr(request.state, "central_account_status", None)
    if cached is not None and cached[0] == sub:
        if cached[1].get("username"):
            row.update(username=cached[1]["username"], nickname=cached[1]["nickname"])
        return cached[1]
    try:
        status = read_account_status(settings.oidc_issuer, settings.oidc_client_id,
                                     settings.oidc_client_secret, sub)
    except AccountStatusUnavailable:
        raise HTTPException(503, "账号中心暂时不可用，请稍后重试") from None
    if not status["active"]:
        revoke_sessions(user_id=row["id"])
        raise HTTPException(403, "账号已被全站封禁或停用；申诉请查看账号中心 /policy")
    if status.get("username") and (row["username"],row["nickname"]) != (status["username"],status["nickname"]):
        with get_db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("UPDATE users SET username=%s,nickname=%s WHERE sub=%s",
                               (status["username"],status["nickname"],sub))
        row.update(username=status["username"],nickname=status["nickname"])
    request.state.central_account_status = (sub, status)
    return status


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    token = _request_token(request, credentials)
    if not token:
        raise HTTPException(status_code=401, detail="需要登录")
    row = _session_record(token)
    if row is None:
        raise HTTPException(status_code=401, detail="登录状态无效或已过期")
    row["email_verified"] = _central_status(request, row)["emailVerified"]
    user = format_user(row)
    if not user["isActive"]:
        raise HTTPException(status_code=403, detail="账号已被禁用")
    request.state.analytics_user_sub = row.get("session_auth_sub") or row.get("sub")
    request.state.auth_session_id = row.get("auth_session_id")
    return user


def get_optional_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any] | None:
    """Return the current user when a valid opaque session is present."""

    token = _request_token(request, credentials)
    if not token:
        return None
    row = _session_record(token)
    if row is None or not row.get("is_active"):
        return None
    try:
        row["email_verified"] = _central_status(request, row)["emailVerified"]
    except HTTPException:
        return None
    request.state.analytics_user_sub = row.get("session_auth_sub") or row.get("sub")
    request.state.auth_session_id = row.get("auth_session_id")
    return format_user(row)
