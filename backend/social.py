"""Administrator-managed CAS member bindings."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from backend.auth import get_current_user
from backend.database import get_db_connection

router = APIRouter(prefix="/api", tags=["social"])



def _require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user
@router.patch("/admin/projects/{project_id}/members/{person_id}/binding")
def bind_project_member(
    project_id: int,
    person_id: int,
    payload: dict[str, Any],
    admin: dict[str, Any] = Depends(_require_admin),
):
    raw_user_id = payload.get("userId")
    try:
        user_id = int(raw_user_id) if raw_user_id is not None else None
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="userId 无效") from None
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT p.*
                FROM people p
                JOIN project_members pm ON pm.person_id = p.id
                WHERE p.id = %s AND pm.project_id = %s
                LIMIT 1
                """,
                (person_id, project_id),
            )
            person = cursor.fetchone()
            if person is None:
                raise HTTPException(status_code=404, detail="项目成员不存在")
            if user_id is not None:
                cursor.execute("SELECT id FROM users WHERE id=%s AND is_active=1", (user_id,))
                if not cursor.fetchone():
                    raise HTTPException(404, "账号不存在")
            old_user_id = person.get("user_id")
            statements: list[tuple[str, tuple[Any, ...]]] = [(
                "UPDATE people SET user_id = %s, status = %s WHERE id = %s",
                (user_id, "claimed" if user_id else "provisional", person_id),
            )]
            if old_user_id is not None and old_user_id != user_id:
                statements.append((
                    """
                    UPDATE users
                    SET campus_verified = CASE
                      WHEN EXISTS(SELECT 1 FROM people WHERE user_id = users.id) THEN 1
                      ELSE 0
                    END
                    WHERE id = %s
                    """,
                    (old_user_id,),
                ))
            if user_id is not None:
                statements.append(("UPDATE users SET campus_verified = 1 WHERE id = %s", (user_id,)))
            conn.batch(statements)
    return {"ok": True}
