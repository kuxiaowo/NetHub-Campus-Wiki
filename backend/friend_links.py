"""Wiki navigation and per-site visibility, independent of sign-in permissions."""

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StrictBool

from backend.admin import require_admin_user
from backend.database import get_db_connection

router = APIRouter(prefix="/api", tags=["content"])
SITES = ("todo", "techx", "cas", "compesistant")


class LinkSetting(BaseModel):
    enabled: StrictBool


def _visibility() -> dict[str, bool]:
    flags = dict.fromkeys(("page", *SITES), True)
    with get_db_connection() as db, db.cursor() as cursor:
        cursor.execute("SELECT link_key, enabled FROM friend_link_visibility")
        for row in cursor.fetchall():
            if row["link_key"] in flags:
                flags[row["link_key"]] = bool(row["enabled"])
    return flags


@router.get("/friend-links")
def visible_friend_links(response: Response):
    response.headers["Cache-Control"] = "no-store"
    flags = _visibility()
    return {"visible": [key for key in SITES if flags["page"] and flags[key]]}


@router.get("/admin/friend-links")
def admin_friend_links(_: dict = Depends(require_admin_user)):
    return _visibility()


@router.patch("/admin/friend-links/{key}")
def admin_set_friend_link(key: str, setting: LinkSetting, _: dict = Depends(require_admin_user)):
    if key not in ("page", *SITES):
        raise HTTPException(status_code=404, detail="未知友链")
    with get_db_connection() as db, db.cursor() as cursor:
        cursor.execute(
            """INSERT INTO friend_link_visibility (link_key, enabled) VALUES (%s, %s)
               ON CONFLICT(link_key) DO UPDATE SET enabled = excluded.enabled""",
            (key, int(setting.enabled)),
        )
    return _visibility()
