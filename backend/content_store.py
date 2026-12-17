"""Normalized project updates, maintained by administrators."""

from __future__ import annotations

import json

from backend.database import get_db_connection
from backend.project_assets import project_asset_url


def list_updates(project_id, asset_dir=None, *, admin=False):
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM project_updates WHERE project_id=%s ORDER BY sort_order,id",
                (project_id,),
            )
            rows = cursor.fetchall()
    result = []
    for row in rows:
        meta = json.loads(row["metadata"])
        images = json.loads(row["images"])
        if not admin:
            images = [
                value
                if value.startswith("/api/content-media/")
                else project_asset_url(asset_dir, value)
                for value in images
            ]
            images = [value for value in images if value]
        result.append(
            {
                "id": meta.pop("publicId", row["id"]),
                "content": row["content"],
                "images": images,
                **meta,
                **({"createdAt": row["created_at"]} if row["created_at"] else {}),
            }
        )
    return result


def write_update(conn, project_id, item, operator_id=None):
    """Insert a published update while holding the transaction's writer lock."""
    metadata = {k: v for k, v in item.items() if k not in {"id", "content", "images"}}
    with conn.cursor() as cursor:
        cursor.execute(
            "SELECT COALESCE(MIN(sort_order),0)-1 AS next FROM project_updates WHERE project_id=%s",
            (project_id,),
        )
        position = cursor.fetchone()["next"]
        cursor.execute(
            "INSERT INTO project_updates(id,project_id,content,images,metadata,sort_order,created_at,operator_id) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                f"{project_id}:{item['id']}",
                project_id,
                item["content"],
                json.dumps(item.get("images", []), ensure_ascii=False),
                json.dumps({**metadata, "publicId": item["id"]}, ensure_ascii=False),
                position,
                item.get("createdAt"),
                operator_id,
            ),
        )
        cursor.execute(
            "UPDATE projects SET updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (project_id,),
        )


def replace_updates(conn, project_id, items, operator_id=None):
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM project_updates WHERE project_id=%s", (project_id,))
    for item in reversed(items):
        write_update(conn, project_id, item, operator_id)
