"""管理员维护项目、公告与资源的集成测试。"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

_TEMP_DIR = tempfile.TemporaryDirectory()
os.environ["DATABASE_PATH"] = str(Path(_TEMP_DIR.name) / "campus_wiki_test.db")
os.environ["AUTH_SECRET_KEY"] = "test-secret-key-with-at-least-32-bytes"

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402
from backend.auth import provision_oidc_user, create_session, SESSION_COOKIE_NAME
from backend.config import settings
from backend.database import _backfill_project_members, get_db_connection  # noqa: E402
from backend.view_tracking import clear_tracked_views  # noqa: E402


class PublishingFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.status_patcher = patch("nethub_status.read_account_status", return_value={"active": True, "emailVerified": True})
        cls.status_patcher.start()
        cls.database_path = Path(_TEMP_DIR.name) / "campus_wiki_test.db"
        cls.database_path_patcher = patch(
            "backend.database.get_database_path", return_value=cls.database_path
        )
        cls.database_path_patcher.start()
        cls.project_asset_dir = Path(__file__).resolve().parents[1] / "public" / "CAS" / "__test_project_assets__"
        cls.project_asset_dir.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 8), "blue").save(cls.project_asset_dir / "icon.png")
        Image.new("RGB", (8, 8), "red").save(cls.project_asset_dir / "activity-1.jpg")
        Image.new("RGB", (8, 8), "green").save(cls.project_asset_dir / "activity-2.jpg")
        (cls.project_asset_dir / "no-icon").mkdir(exist_ok=True)
        upload_buffer = io.BytesIO()
        Image.new("RGB", (10, 10), "purple").save(upload_buffer, format="PNG")
        cls.upload_photo = upload_buffer.getvalue()
        cls._create_explicit_test_fixtures()
        cls._create_migrated_test_fixtures()
        cls.client = TestClient(app)
        for name in ("admin", "alice", "bob", "charlie"):
            user = provision_oidc_user(sub=name, preferred_username=name+"_user", display_name=name.title())
            if name == "admin":
                with get_db_connection() as db, db.cursor() as cursor:
                    cursor.execute("UPDATE users SET role='admin' WHERE id=%s", (user["id"],))
            setattr(cls, name, user)
            setattr(cls, name+"_token", create_session(user["id"], sub=name, sid="sid"))

    @classmethod
    def _create_explicit_test_fixtures(cls) -> None:

        schema_path = Path(__file__).resolve().parents[1] / "sql" / "schema.sql"
        connection = sqlite3.connect(cls.database_path)
        try:
            connection.executescript(schema_path.read_text(encoding="utf-8"))
            connection.execute(
                """
                INSERT INTO projects
                  (id, name, leader, members, category, year, icon, description,
                   media, cas_creativity, cas_activity, cas_service, popularity)
                VALUES
                  (1, '测试项目', '李明', '李明, 王小雨, Chen Alex', '测试分类',
                   2026, '', '仅供集成测试使用', '[]', 1, 1, 1, 0)
                """
            )
            connection.execute(
                """
                INSERT INTO resources
                  (id, title, description, year, category, label, image, resource_url)
                VALUES
                  (1, '测试资源', '仅供集成测试使用', 2026, 'other',
                   '其他资源', 'https://example.com/cover.png',
                   'https://example.com/resource.pdf')
                """
            )
            connection.row_factory = sqlite3.Row
            _backfill_project_members(connection)
            connection.commit()
        finally:
            connection.close()

    @classmethod
    def _create_migrated_test_fixtures(cls) -> None:
        """Insert content that belongs to tables created by later migrations."""

        with get_db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.executemany(
                    """
                    INSERT INTO announcements
                      (title, summary, content, status, is_pinned, published_at)
                    VALUES (%s, %s, %s, 'published', %s, CURRENT_TIMESTAMP)
                    """,
                    [
                        ("测试公告一", "第一条测试摘要", "第一条测试正文", 1),
                        ("测试公告二", "第二条测试摘要", "第二条测试正文", 0),
                        ("测试公告三", "第三条测试摘要", "第三条测试正文", 0),
                    ],
                )

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.project_asset_dir, ignore_errors=True)
        cls.client.close()
        cls.database_path_patcher.stop()
        cls.status_patcher.stop()
    @staticmethod
    def _headers(token: str) -> dict[str, str]:
        return {"Cookie": f"{SESSION_COOKIE_NAME}={token}", "Origin": settings.cors_origins[0]}

    def test_friend_links_are_individually_managed_and_keep_their_settings(self):
        endpoint = "/api/admin/friend-links"
        admin = self._headers(self.admin_token)
        public = "/api/friend-links"
        self.assertEqual(self.client.get(endpoint).status_code, 401)
        member = self._headers(self.alice_token)
        self.assertEqual(self.client.get(endpoint, headers=member).status_code, 403)
        self.assertEqual(self.client.patch(
            endpoint + "/page", headers=member, json={"enabled": False}
        ).status_code, 403)
        self.assertEqual(self.client.patch(
            endpoint + "/other", headers=admin, json={"enabled": False}
        ).status_code, 404)
        self.assertEqual(self.client.patch(
            endpoint + "/page", headers=admin, json={"enabled": "false"}
        ).status_code, 422)

        def toggle(key, enabled):
            result = self.client.patch(f"{endpoint}/{key}", headers=admin, json={"enabled": enabled})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertIs(result.json()[key], enabled)

        def visible():
            result = self.client.get(public)
            self.assertEqual(result.headers["cache-control"], "no-store")
            return result.json()["visible"]

        sites = ["todo", "techx", "cas", "compesistant"]
        self.assertEqual(visible(), sites)
        toggle("todo", False)
        self.assertEqual(visible(), sites[1:])
        toggle("page", False)
        self.assertEqual(visible(), [])
        settings = self.client.get(endpoint, headers=admin).json()
        self.assertTrue(settings["cas"])
        self.assertFalse(settings["todo"])
        toggle("page", True)
        self.assertEqual(visible(), sites[1:])
        toggle("todo", True)
        self.assertEqual(visible(), sites)

    def test_00_resource_types_are_fixed_in_code(self) -> None:
        expected = [
            {"value": "yearbook", "label": "Yearbook", "sortOrder": 10},
            {"value": "photos", "label": "活动照片", "sortOrder": 20},
            {"value": "teacher", "label": "老师驾到", "sortOrder": 30},
            {"value": "other", "label": "其他资源", "sortOrder": 999},
        ]
        response = self.client.get("/api/resources/meta")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["categories"], expected)

        response = self.client.get(
            "/api/admin/resource-categories",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json()["data"],
            [{**resource_type, "isActive": True} for resource_type in expected],
        )

        response = self.client.post(
            "/api/admin/resources",
            headers=self._headers(self.admin_token),
            json={
                "title": "固定类型测试资源",
                "year": 2026,
                "category": "other",
                "label": "不能覆盖固定名称",
                "hot": 99,
                "image": "https://example.com/cover.png",
                "resourceUrl": "https://example.com/resource.pdf",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        other_resource = response.json()
        self.assertEqual(other_resource["category"], "other")
        self.assertEqual(other_resource["label"], "其他资源")
        self.assertEqual(other_resource["hot"], 0)

        response = self.client.get(
            f"/api/resources/{other_resource['id']}",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["data"]["hot"], 1)
        response = self.client.get(
            f"/api/resources/{other_resource['id']}",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(response.json()["data"]["hot"], 1)

        response = self.client.patch(
            f"/api/admin/resources/{other_resource['id']}",
            headers=self._headers(self.admin_token),
            json={"hot": 50},
        )
        self.assertEqual(response.status_code, 422, response.text)

        response = self.client.post(
            "/api/admin/resources",
            headers=self._headers(self.admin_token),
            json={
                "title": "老师课堂测试视频",
                "description": "测试老师驾到视频资源的创建和筛选。",
                "year": 2026,
                "category": "teacher",
                "image": "https://example.com/images/teacher-class-cover.webp",
                "resourceUrl": "https://example.com/videos/teacher-class.mp4",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        teacher_resource = response.json()
        self.assertEqual(teacher_resource["category"], "teacher")
        self.assertEqual(teacher_resource["label"], "老师驾到")
        self.assertEqual(teacher_resource["image"], "https://example.com/images/teacher-class-cover.webp")
        self.assertEqual(teacher_resource["year"], 2026)
        self.assertEqual(teacher_resource["hot"], 0)
        self.assertEqual(teacher_resource["downloads"], 0)

        response = self.client.get("/api/resources?category=teacher")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual([item["id"] for item in response.json()["data"]], [teacher_resource["id"]])

        response = self.client.post(
            "/api/admin/resources",
            headers=self._headers(self.admin_token),
            json={
                "title": "未填写简介和封面的视频",
                "year": 2026,
                "category": "teacher",
                "resourceUrl": "https://example.com/videos/missing-description.mp4",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        teacher_without_optional_fields = response.json()
        self.assertEqual(teacher_without_optional_fields["description"], "")
        self.assertEqual(teacher_without_optional_fields["image"], "")

        response = self.client.patch(
            f"/api/admin/resources/{teacher_resource['id']}",
            headers=self._headers(self.admin_token),
            json={"description": "", "image": ""},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["description"], "")
        self.assertEqual(response.json()["image"], "")

        response = self.client.post(
            "/api/admin/photo-activities",
            headers=self._headers(self.admin_token),
            json={
                "activity": "自动热度测试活动",
                "year": 2026,
                "hot": 88,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        activity = response.json()
        self.assertEqual(activity["hot"], 0)
        self.assertEqual(activity["description"], "")

        response = self.client.get(
            f"/api/photo-activities/{activity['id']}/photos",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["activity"]["hot"], 1)
        response = self.client.get(
            f"/api/photo-activities/{activity['id']}/photos",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(response.json()["activity"]["hot"], 1)

        response = self.client.patch(
            f"/api/admin/photo-activities/{activity['id']}",
            headers=self._headers(self.admin_token),
            json={"hot": 50},
        )
        self.assertEqual(response.status_code, 422, response.text)

        response = self.client.post(
            "/api/admin/resources",
            headers=self._headers(self.admin_token),
            json={"title": "非法类型", "year": 2026, "category": "video", "resourceUrl": "x"},
        )
        self.assertEqual(response.status_code, 422, response.text)

        with get_db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'resource_categories'"
                )
                self.assertIsNone(cursor.fetchone())

    def test_03_only_admin_can_bind_project_members(self) -> None:
        project = self.client.get("/api/projects/1").json()["data"]
        person_id = project["memberList"][0]["personId"]

        removed_claim = self.client.post(
            f"/api/people/{person_id}/claims",
            headers=self._headers(self.alice_token),
            json={"note": "校园噪音地图负责人"},
        )
        self.assertEqual(removed_claim.status_code, 404, removed_claim.text)

        removed_standalone_binding = self.client.patch(
            f"/api/admin/people/{person_id}/binding",
            headers=self._headers(self.admin_token),
            json={"userId": self.alice["id"]},
        )
        self.assertEqual(removed_standalone_binding.status_code, 404, removed_standalone_binding.text)

        denied = self.client.patch(
            f"/api/admin/projects/1/members/{person_id}/binding",
            headers=self._headers(self.alice_token),
            json={"userId": self.alice["id"]},
        )
        self.assertEqual(denied.status_code, 403, denied.text)

        wrong_project = self.client.patch(
            f"/api/admin/projects/999999/members/{person_id}/binding",
            headers=self._headers(self.admin_token),
            json={"userId": self.alice["id"]},
        )
        self.assertEqual(wrong_project.status_code, 404, wrong_project.text)

        bound = self.client.patch(
            f"/api/admin/projects/1/members/{person_id}/binding",
            headers=self._headers(self.admin_token),
            json={"userId": self.alice["id"]},
        )
        self.assertEqual(bound.status_code, 200, bound.text)
        public = self.client.get("/api/projects/1").json()["data"]["memberList"][0]
        self.assertIsNone(public.get("userId"))
        self.assertIsNone(public.get("username"))
        project = self.client.get("/api/admin/projects/1", headers=self._headers(self.admin_token)).json()
        leader = project["memberList"][0]
        self.assertTrue(leader["registered"])
        self.assertEqual(leader["userId"], self.alice["id"])

        with get_db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO projects
                      (id, name, leader, members, category, year, description)
                    VALUES
                      (9001, '第二个绑定测试项目', 'Alice', 'Alice',
                       '测试分类', 2026, '验证同一账号可跨项目绑定多个成员档案')
                    """
                )
                cursor.execute(
                    """
                    INSERT INTO people (display_name, source_key, status)
                    VALUES ('Alice 的第二个成员档案', 'test:multi-binding:alice', 'provisional')
                    """
                )
                second_person_id = cursor.lastrowid
                cursor.execute(
                    """
                    INSERT INTO project_members
                      (project_id, person_id, role, display_name_snapshot, sort_order)
                    VALUES (9001, %s, 'leader', 'Alice 的第二个成员档案', 0)
                    """,
                    (second_person_id,),
                )

        second_binding = self.client.patch(
            f"/api/admin/projects/9001/members/{second_person_id}/binding",
            headers=self._headers(self.admin_token),
            json={"userId": self.alice["id"]},
        )
        self.assertEqual(second_binding.status_code, 200, second_binding.text)
        second_project = self.client.get("/api/admin/projects/9001", headers=self._headers(self.admin_token)).json()
        self.assertEqual(second_project["memberList"][0]["userId"], self.alice["id"])

        same_project_person_id = project["memberList"][1]["personId"]
        second_binding_in_same_project = self.client.patch(
            f"/api/admin/projects/1/members/{same_project_person_id}/binding",
            headers=self._headers(self.admin_token),
            json={"userId": self.alice["id"]},
        )
        self.assertEqual(
            second_binding_in_same_project.status_code,
            200,
            second_binding_in_same_project.text,
        )
        first_project = self.client.get("/api/admin/projects/1", headers=self._headers(self.admin_token)).json()
        self.assertEqual(
            [item["userId"] for item in first_project["memberList"][:2]],
            [self.alice["id"], self.alice["id"]],
        )

        for path in ["/api/users", f"/api/users/{self.alice['id']}", "/api/messages"]:
            self.assertEqual(self.client.get(path, headers=self._headers(self.bob_token)).status_code, 404)
        for path in ["/api/messages", "/api/comments", "/api/projects/1/updates"]:
            self.assertEqual(self.client.post(path, headers=self._headers(self.alice_token)).status_code, 404)

    def test_07_announcements_public_flow_and_admin_editing(self) -> None:
        public_list = self.client.get("/api/announcements?page=1&pageSize=2")
        self.assertEqual(public_list.status_code, 200, public_list.text)
        self.assertEqual(len(public_list.json()["data"]), 2)
        self.assertIsInstance(public_list.json()["data"][0], dict)
        self.assertIn("title", public_list.json()["data"][0])

        created = self.client.post(
            "/api/admin/announcements",
            headers=self._headers(self.admin_token),
            json={
                "title": "自动化测试公告",
                "summary": "先归档保存",
                "content": "第一段。\n\n第二段。",
                "status": "archived",
                "isPinned": False,
            },
        )
        self.assertEqual(created.status_code, 200, created.text)
        announcement_id = created.json()["data"]["id"]
        hidden = self.client.get(f"/api/announcements/{announcement_id}")
        self.assertEqual(hidden.status_code, 404)

        published = self.client.patch(
            f"/api/admin/announcements/{announcement_id}",
            headers=self._headers(self.admin_token),
            json={"status": "published", "isPinned": True, "summary": "现已发布"},
        )
        self.assertEqual(published.status_code, 200, published.text)
        detail = self.client.get(f"/api/announcements/{announcement_id}")
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json()["data"]["summary"], "现已发布")
        self.assertTrue(detail.json()["data"]["isPinned"])
        self.assertGreaterEqual(detail.json()["data"]["viewCount"], 1)

        rejected_draft = self.client.post(
            "/api/admin/announcements",
            headers=self._headers(self.admin_token),
            json={"title": "非法草稿", "content": "正文", "status": "draft"},
        )
        self.assertEqual(rejected_draft.status_code, 422)

        comment = self.client.post(
            "/api/comments",
            headers=self._headers(self.bob_token),
            json={"targetType": "announcement", "targetId": announcement_id, "content": "待删除留言"},
        )
        self.assertEqual(comment.status_code, 404, comment.text)
        deleted = self.client.delete(
            f"/api/admin/announcements/{announcement_id}",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertEqual(self.client.get(f"/api/announcements/{announcement_id}").status_code, 404)

    def test_09_admin_project_two_stage_creation_and_member_contacts(self) -> None:
        created = self.client.post(
            "/api/admin/projects",
            headers=self._headers(self.admin_token),
            json={
                "name": "分阶段管理测试",
                "category": "测试分类",
                "year": 2026,
                "assetDir": "/CAS/__test_project_assets__/",
                "description": "首次创建只录入基本信息。",
                "casCreativity": True,
                "casActivity": True,
                "casService": False,
            },
        )
        self.assertEqual(created.status_code, 200, created.text)
        project = created.json()
        project_id = project["id"]
        self.assertEqual(project["leader"], "")
        self.assertEqual(project["members"], "")
        self.assertEqual(project["media"], [])
        self.assertEqual(project["updates"], [])
        self.assertEqual(project["memberList"], [])
        self.assertEqual(project["assetDir"], "/CAS/__test_project_assets__/")
        self.assertEqual(project["icon"], "/CAS/__test_project_assets__/icon.png")

        created_without_icon = self.client.post(
            "/api/admin/projects",
            headers=self._headers(self.admin_token),
            json={
                "name": "无图标占位测试",
                "category": "测试分类",
                "year": 2026,
                "assetDir": "/CAS/__test_project_assets__/no-icon/",
                "description": "未上传图标时应返回空值，由前端显示首字母。",
                "casCreativity": False,
                "casActivity": True,
                "casService": False,
            },
        )
        self.assertEqual(created_without_icon.status_code, 200, created_without_icon.text)
        self.assertIsNone(created_without_icon.json()["icon"])

        rejected_legacy_members = self.client.post(
            "/api/admin/projects",
            headers=self._headers(self.admin_token),
            json={
                "name": "不应创建",
                "leader": "负责人",
                "members": "负责人, 成员",
                "category": "测试分类",
                "year": 2026,
                "description": "旧成员文本不再属于首次创建字段。",
            },
        )
        self.assertEqual(rejected_legacy_members.status_code, 422, rejected_legacy_members.text)

        pending_members = self.client.patch(
            f"/api/admin/projects/{project_id}/members",
            headers=self._headers(self.admin_token),
            json={
                "members": [
                    {
                        "name": "负责人甲",
                        "role": "member",
                        "contactType": "wechat",
                        "contactValue": "leader_wechat",
                    },
                    {
                        "name": "成员乙",
                        "role": "member",
                        "contactType": "email",
                        "contactValue": "member@example.com",
                    },
                ]
            },
        )
        self.assertEqual(pending_members.status_code, 200, pending_members.text)
        self.assertEqual(pending_members.json()["leader"], "")
        self.assertEqual([item["role"] for item in pending_members.json()["memberList"]], ["member", "member"])
        pending_ids = [item["personId"] for item in pending_members.json()["memberList"]]

        updated_members = self.client.patch(
            f"/api/admin/projects/{project_id}/members",
            headers=self._headers(self.admin_token),
            json={
                "members": [
                    {
                        "personId": pending_ids[0],
                        "name": "负责人甲",
                        "role": "leader",
                        "contactType": "wechat",
                        "contactValue": "leader_wechat",
                    },
                    {
                        "personId": pending_ids[1],
                        "name": "成员乙",
                        "role": "member",
                        "contactType": "email",
                        "contactValue": "member@example.com",
                    },
                ]
            },
        )
        self.assertEqual(updated_members.status_code, 200, updated_members.text)
        project = updated_members.json()
        leader_person_id = project["memberList"][0]["personId"]
        self.assertEqual(project["leader"], "负责人甲")
        self.assertEqual(project["members"], "负责人甲, 成员乙")
        self.assertEqual(
            [(item["name"], item["contactType"], item["contactValue"]) for item in project["memberList"]],
            [
                ("负责人甲", "wechat", "leader_wechat"),
                ("成员乙", "email", "member@example.com"),
            ],
        )

        invalid_leaders = self.client.patch(
            f"/api/admin/projects/{project_id}/members",
            headers=self._headers(self.admin_token),
            json={
                "members": [
                    {"personId": leader_person_id, "name": "负责人甲", "role": "leader"},
                    {"name": "成员乙", "role": "leader"},
                ]
            },
        )
        self.assertEqual(invalid_leaders.status_code, 422, invalid_leaders.text)

        missing_project = self.client.patch(
            "/api/admin/projects/999999/members",
            headers=self._headers(self.admin_token),
            json={"members": [{"name": "不存在的负责人", "role": "leader"}]},
        )
        self.assertEqual(missing_project.status_code, 404, missing_project.text)

        direct_leader_update = self.client.patch(
            f"/api/admin/projects/{project_id}",
            headers=self._headers(self.admin_token),
            json={"leader": "绕过成员管理的负责人"},
        )
        self.assertEqual(direct_leader_update.status_code, 422, direct_leader_update.text)

        bypass = self.client.patch(f"/api/admin/projects/{project_id}", headers=self._headers(self.admin_token), json={"updates": []})
        self.assertEqual(bypass.status_code, 422)
        updated_content = self.client.post(
            f"/api/admin/projects/{project_id}/updates",
            headers=self._headers(self.admin_token),
            data={"content": "项目创建后补充的第一条动态", "images": '["activity-1.jpg","activity-2.jpg"]', "authorPersonId": str(leader_person_id)},
        )
        self.assertEqual(updated_content.status_code, 200, updated_content.text)
        self.assertEqual(updated_content.json()["media"], [])
        first_update = updated_content.json()["updates"][0]
        self.assertRegex(first_update["id"], r"^[a-f0-9]{32}$")
        self.assertEqual(first_update["content"], "项目创建后补充的第一条动态")
        self.assertEqual(first_update["images"], ["activity-1.jpg", "activity-2.jpg"])

        rejected_project_media = self.client.patch(
            f"/api/admin/projects/{project_id}",
            headers=self._headers(self.admin_token),
            json={"media": ["/CAS/test/global-media.jpg"]},
        )
        self.assertEqual(rejected_project_media.status_code, 422, rejected_project_media.text)

        public_project = self.client.get(f"/api/projects/{project_id}")
        self.assertEqual(public_project.status_code, 200, public_project.text)
        public_members = public_project.json()["data"]["memberList"]
        self.assertEqual(public_members[0]["contactType"], "wechat")
        self.assertEqual(public_members[1]["contactValue"], "member@example.com")
        self.assertEqual(
            public_project.json()["data"]["updates"][0]["images"],
            [
                "/CAS/__test_project_assets__/activity-1.jpg",
                "/CAS/__test_project_assets__/activity-2.jpg",
            ],
        )

        missing_author = self.client.post(
            f"/api/admin/projects/{project_id}/updates",
            headers=self._headers(self.admin_token),
            data={"content": "后台不能直接以站内管理员身份发布", "images": "[]"},
        )
        self.assertEqual(missing_author.status_code, 422, missing_author.text)
        uploaded = self.client.post(
            f"/api/admin/projects/{project_id}/updates",
            headers=self._headers(self.admin_token),
            data={
                "content": "上传照片动态",
                "images": "[]",
                "authorPersonId": str(leader_person_id),
            },
            files=[("photos", ("现场照片.png", self.upload_photo, "image/png"))],
        )
        self.assertEqual(uploaded.status_code, 200, uploaded.text)
        uploaded_update = next(
            item for item in uploaded.json()["updates"] if item["content"] == "上传照片动态"
        )
        update_id = uploaded_update["id"]
        self.assertEqual(uploaded.json()["updates"][0]["id"], update_id)
        self.assertEqual(uploaded_update["authorPersonId"], leader_person_id)
        self.assertNotIn("authorUserId", uploaded_update)
        self.assertEqual(uploaded_update["authorName"], "负责人甲")
        self.assertEqual(uploaded_update["authorRole"], "leader")
        self.assertEqual(uploaded_update["images"], [f"updates/{update_id}/现场照片.png"])
        uploaded_file = self.project_asset_dir / "updates" / update_id / "现场照片.png"
        self.assertTrue(uploaded_file.is_file())

        appended = self.client.patch(
            f"/api/admin/projects/{project_id}/updates/{update_id}",
            headers=self._headers(self.admin_token),
            data={"content": "上传照片动态（已编辑）", "images": json.dumps(uploaded_update["images"], ensure_ascii=False)},
            files=[("photos", ("现场照片.png", self.upload_photo, "image/png"))],
        )
        self.assertEqual(appended.status_code, 200, appended.text)
        appended_update = next(item for item in appended.json()["updates"] if item["id"] == update_id)
        self.assertEqual(
            appended_update["images"],
            [f"updates/{update_id}/现场照片.png", f"updates/{update_id}/现场照片-2.png"],
        )

        deleted = self.client.delete(
            f"/api/admin/projects/{project_id}/updates/{update_id}",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertFalse(uploaded_file.exists(), "删除动态应同时删除专属上传照片")
        self.assertFalse(uploaded_file.parent.exists())

        files_before_failed_upload = set((self.project_asset_dir / "updates").rglob("*"))
        with patch("backend.admin.MAX_PROJECT_PHOTO_BYTES", 4):
            too_large = self.client.post(
                f"/api/admin/projects/{project_id}/updates",
                headers=self._headers(self.admin_token),
                data={
                    "content": "应回滚",
                    "images": "[]",
                    "authorPersonId": str(leader_person_id),
                },
                files=[("photos", ("too-large.png", self.upload_photo, "image/png"))],
            )
        self.assertEqual(too_large.status_code, 413, too_large.text)
        self.assertEqual(set((self.project_asset_dir / "updates").rglob("*")), files_before_failed_upload)

    def test_10_admin_json_import_export(self) -> None:
        document = {
            "format": "nethub-campus-wiki-data",
            "version": 3,
            "projects": [
                {
                    "name": "JSON 导入 CAS",
                    "category": "导入测试",
                    "year": 2026,
                    "assetDir": "/CAS/__test_project_assets__/",
                    "description": "通过统一 JSON 导入的测试项目。",
                    "cas": {"creativity": True, "activity": False, "service": True},
                    "popularity": 17,
                    "members": [
                        {
                            "name": "负责人甲",
                            "role": "leader",
                            "contactType": "wechat",
                            "contactValue": "json_leader",
                        },
                        {"name": "成员乙", "role": "member", "contactType": None, "contactValue": None},
                    ],
                    "updates": [
                        {
                            "id": "abcdef0123456789abcdef0123456789",
                            "content": "第一条导入动态",
                            "images": ["activity-1.jpg"],
                        }
                    ],
                }
            ],
            "resources": [
                {
                    "title": "JSON 导入资源",
                    "year": 2026,
                    "category": "other",
                    "label": "会被规范化",
                    "hot": 8,
                    "downloads": 9,
                    "image": "https://example.com/resource-cover.png",
                    "resourceUrl": "https://example.com/resource.pdf",
                }
            ],
            "photoActivities": [
                {
                    "activity": "JSON 导入照片活动",
                    "year": 2026,
                    "hot": 6,
                    "downloads": 7,
                    "sortOrder": 30,
                    "photoDir": None,
                    "photos": [
                        {
                            "title": "测试照片",
                            "src": "https://example.com/photo.jpg",
                            "sortOrder": 10,
                        }
                    ],
                }
            ],
        }
        preview = self.client.post(
            "/api/admin/data-import/preview",
            headers=self._headers(self.admin_token),
            json=document,
        )
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(
            preview.json()["summary"],
            {
                "projects": 1,
                "members": 2,
                "updates": 1,
                "resources": 1,
                "photoActivities": 1,
                "photos": 1,
            },
        )
        self.assertEqual(preview.json()["warnings"], [])

        legacy_project_document = {
            "format": "nethub-campus-wiki-data",
            "version": 1,
            "projects": [{
                **document["projects"][0],
                "icon": "/CAS/__test_project_assets__/icon.png",
                "updates": [{
                    "content": "v1 动态",
                    "images": ["/CAS/__test_project_assets__/activity-1.jpg"],
                }],
            }],
            "resources": [],
            "photoActivities": [],
        }
        legacy_project_document["projects"][0].pop("assetDir", None)
        legacy_preview = self.client.post(
            "/api/admin/data-import/preview",
            headers=self._headers(self.admin_token),
            json=legacy_project_document,
        )
        self.assertEqual(legacy_preview.status_code, 422, legacy_preview.text)

        unconvertible_v1 = json.loads(json.dumps(legacy_project_document, ensure_ascii=False))
        unconvertible_v1["projects"][0]["icon"] = "https://example.com/icon.png"
        unconvertible_v1["projects"][0]["updates"][0]["images"] = ["https://example.com/photo.png"]
        rejected_v1 = self.client.post(
            "/api/admin/data-import/preview",
            headers=self._headers(self.admin_token),
            json=unconvertible_v1,
        )
        self.assertEqual(rejected_v1.status_code, 422, rejected_v1.text)
        self.assertIn("assetDir", rejected_v1.text)

        first_import = self.client.post(
            "/api/admin/data-import",
            headers=self._headers(self.admin_token),
            json=document,
        )
        self.assertEqual(first_import.status_code, 200, first_import.text)
        first_created = first_import.json()["created"]
        project_id = first_created["projects"][0]["id"]
        resource_id = first_created["resources"][0]["id"]
        activity_id = first_created["photoActivities"][0]["id"]

        second_import = self.client.post(
            "/api/admin/data-import",
            headers=self._headers(self.admin_token),
            json=document,
        )
        self.assertEqual(second_import.status_code, 200, second_import.text)
        second_created = second_import.json()["created"]
        self.assertNotEqual(project_id, second_created["projects"][0]["id"])
        self.assertNotEqual(resource_id, second_created["resources"][0]["id"])
        self.assertNotEqual(activity_id, second_created["photoActivities"][0]["id"])

        project_export = self.client.get(
            f"/api/admin/projects/{project_id}/export",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(project_export.status_code, 200, project_export.text)
        self.assertIn("attachment", project_export.headers["content-disposition"])
        exported_project = project_export.json()
        self.assertEqual(len(exported_project["projects"]), 1)
        self.assertEqual(exported_project["resources"], [])
        self.assertEqual(exported_project["projects"][0]["popularity"], 17)
        self.assertEqual(exported_project["projects"][0]["members"][0]["contactValue"], "json_leader")
        self.assertNotIn("id", exported_project["projects"][0])

        resource_export = self.client.get(
            f"/api/admin/resources/{resource_id}/export",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(resource_export.status_code, 200, resource_export.text)
        self.assertEqual(resource_export.json()["resources"][0]["label"], "其他资源")
        self.assertEqual(resource_export.json()["resources"][0]["hot"], 8)
        self.assertEqual(resource_export.json()["resources"][0]["description"], "")

        activity_export = self.client.get(
            f"/api/admin/photo-activities/{activity_id}/export",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(activity_export.status_code, 200, activity_export.text)
        self.assertEqual(activity_export.json()["photoActivities"][0]["photos"][0]["title"], "测试照片")
        self.assertEqual(activity_export.json()["photoActivities"][0]["description"], "")

        all_export = self.client.get(
            "/api/admin/data-export",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(all_export.status_code, 200, all_export.text)
        self.assertEqual(all_export.json()["format"], "nethub-campus-wiki-data")
        self.assertGreaterEqual(len(all_export.json()["projects"]), 2)
        self.assertGreaterEqual(len(all_export.json()["resources"]), 2)
        self.assertGreaterEqual(len(all_export.json()["photoActivities"]), 2)

        warning_document = {
            "format": "nethub-campus-wiki-data",
            "version": 3,
            "projects": [],
            "resources": [
                {
                    "title": "缺失路径资源",
                    "description": "用于验证路径预警。",
                    "year": 2026,
                    "category": "other",
                    "label": "其他资源",
                    "hot": 0,
                    "downloads": 0,
                    "image": "/uploads/json-import/missing-cover.png",
                    "resourceUrl": "/uploads/json-import/missing-resource.pdf",
                }
            ],
            "photoActivities": [],
        }
        warning_preview = self.client.post(
            "/api/admin/data-import/preview",
            headers=self._headers(self.admin_token),
            json=warning_document,
        )
        self.assertEqual(warning_preview.status_code, 200, warning_preview.text)
        self.assertEqual(len(warning_preview.json()["warnings"]), 2)
        refused = self.client.post(
            "/api/admin/data-import",
            headers=self._headers(self.admin_token),
            json=warning_document,
        )
        self.assertEqual(refused.status_code, 409, refused.text)
        confirmed = self.client.post(
            "/api/admin/data-import?confirmWarnings=true",
            headers=self._headers(self.admin_token),
            json=warning_document,
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)

        with get_db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT COUNT(*) AS total FROM projects")
                projects_before_invalid = cursor.fetchone()["total"]
        invalid_document = {
            **document,
            "projects": [document["projects"][0], {"name": "字段不完整"}],
            "resources": [],
            "photoActivities": [],
        }
        invalid = self.client.post(
            "/api/admin/data-import?confirmWarnings=true",
            headers=self._headers(self.admin_token),
            json=invalid_document,
        )
        self.assertEqual(invalid.status_code, 422, invalid.text)
        with get_db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT COUNT(*) AS total FROM projects")
                self.assertEqual(cursor.fetchone()["total"], projects_before_invalid)

        external_directory_document = {
            **document,
            "projects": [],
            "resources": [],
            "photoActivities": [
                {
                    **document["photoActivities"][0],
                    "photoDir": "https://example.com/photos/",
                    "photos": [],
                }
            ],
        }
        external_directory = self.client.post(
            "/api/admin/data-import/preview",
            headers=self._headers(self.admin_token),
            json=external_directory_document,
        )
        self.assertEqual(external_directory.status_code, 422, external_directory.text)
        self.assertIn("public", external_directory.text)

        template = self.client.get(
            "/api/admin/data-template",
            headers=self._headers(self.admin_token),
        )
        self.assertEqual(template.status_code, 200, template.text)
        self.assertEqual(template.json()["version"], 3)
        self.assertIn("assetDir", template.json()["projects"][0])
        self.assertNotIn("icon", template.json()["projects"][0])

    def test_11_cas_popularity_tracks_public_detail_views(self) -> None:
        clear_tracked_views()
        with get_db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("UPDATE projects SET updated_at = %s WHERE id = 1", ("2020-01-01 00:00:00",))
        original = self.client.get("/api/projects/1?track=false").json()["data"]
        baseline = original["popularity"]

        first = self.client.get(
            "/api/projects/1",
            headers=self._headers(self.alice_token),
        )
        second = self.client.get(
            "/api/projects/1",
            headers=self._headers(self.alice_token),
        )
        other_user = self.client.get(
            "/api/projects/1",
            headers=self._headers(self.bob_token),
        )
        guest_one = self.client.get("/api/projects/1")
        guest_two = self.client.get("/api/projects/1")
        untracked = self.client.get("/api/projects/1?track=false")

        self.assertEqual(first.json()["data"]["popularity"], baseline + 1)
        self.assertEqual(second.json()["data"]["popularity"], baseline + 1)
        self.assertEqual(other_user.json()["data"]["popularity"], baseline + 2)
        self.assertEqual(guest_one.json()["data"]["popularity"], baseline + 3)
        self.assertEqual(guest_two.json()["data"]["popularity"], baseline + 4)
        self.assertEqual(untracked.json()["data"]["popularity"], baseline + 4)
        self.assertEqual(untracked.json()["data"]["updatedAt"], original["updatedAt"])
        self.assertEqual(self.client.get("/api/projects/999999").status_code, 404)
        rejected = self.client.patch(
            "/api/admin/projects/1",
            headers=self._headers(self.admin_token),
            json={"popularity": 999},
        )
        self.assertEqual(rejected.status_code, 422)

    def test_12_local_avatar_write_endpoints_are_gone(self) -> None:
        token = self.alice_token
        uploaded = self.client.post(
            "/api/users/me/avatar",
            headers=self._headers(token),
            files={"avatar": ("avatar.png", b"legacy", "image/png")},
        )
        self.assertEqual(uploaded.status_code, 404, uploaded.text)
        removed = self.client.delete("/api/users/me/avatar", headers=self._headers(token))
        self.assertEqual(removed.status_code, 404, removed.text)
