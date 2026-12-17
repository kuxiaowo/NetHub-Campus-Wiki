"""生产认证配置和管理员初始化的回归测试。"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.config import settings, validate_auth_secret_key, validate_runtime_settings
from backend.main import app


class AuthSecretValidationTest(unittest.TestCase):
    def test_rejects_missing_placeholder_and_short_secrets(self) -> None:
        for secret in (
            "",
            "dev-only-change-me",
            "change-this-to-a-long-random-secret",
            "too-short",
        ):
            with self.subTest(secret=secret):
                with self.assertRaises(RuntimeError):
                    validate_auth_secret_key(secret)

    def test_accepts_32_byte_secret(self) -> None:
        validate_auth_secret_key("0123456789abcdef0123456789abcdef")

    def test_api_startup_runs_runtime_validation(self) -> None:
        with patch(
            "backend.main.validate_runtime_settings",
            side_effect=RuntimeError("unsafe test configuration"),
        ):
            with self.assertRaisesRegex(RuntimeError, "unsafe test configuration"):
                with TestClient(app):
                    pass

    def test_runtime_oidc_cookie_and_cors_configuration(self) -> None:
        valid = replace(
            settings,
            oidc_issuer="https://accounts.example.test",
            oidc_client_secret="s" * 48,
            oidc_redirect_uri="https://wiki.example.test/api/auth/callback",
            frontend_base_url="https://wiki.example.test",
            auth_cookie_secure=True,
            cors_origins=("https://wiki.example.test",),
        )
        with patch("backend.config.settings", valid):
            validate_runtime_settings()

        insecure_cookie = replace(valid, auth_cookie_secure=False)
        with (
            patch("backend.config.settings", insecure_cookie),
            self.assertRaisesRegex(RuntimeError, "AUTH_COOKIE_SECURE"),
        ):
            validate_runtime_settings()

        wrong_origin = replace(valid, cors_origins=("https://other.example.test",))
        with (
            patch("backend.config.settings", wrong_origin),
            self.assertRaisesRegex(RuntimeError, "FRONTEND_BASE_URL"),
        ):
            validate_runtime_settings()


class SchemaSecurityTest(unittest.TestCase):
    def test_link_settings_upgrade_preserves_v21_content(self):
        from backend.database import _initialize_database

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.db"
            db = sqlite3.connect(path)
            try:
                db.executescript("CREATE TABLE existing (id INTEGER); INSERT INTO existing VALUES(7); PRAGMA user_version = 21;")
                _initialize_database(path)
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 22)
                self.assertEqual(db.execute("SELECT * FROM existing").fetchone(), (7,))
                self.assertEqual(db.execute("SELECT * FROM friend_link_visibility").fetchall(), [])
            finally:
                db.close()

    def test_fresh_schema_contains_no_seed_data(self) -> None:
        sql_root = Path(__file__).resolve().parents[1] / "sql"
        with tempfile.TemporaryDirectory() as temp_dir:
            connection = sqlite3.connect(Path(temp_dir) / "fresh.db")
            try:
                connection.executescript(
                    (sql_root / "schema.sql").read_text(encoding="utf-8")
                )
                counts = {
                    table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    for table in (
                        "users",
                        "projects",
                        "project_categories",
                        "resources",
                        "photo_activities",
                        "photo_items",
                        "announcements",
                    )
                }
                version = connection.execute("PRAGMA user_version").fetchone()[0]
            finally:
                connection.close()

        self.assertEqual(counts, {table: 0 for table in counts})
        self.assertEqual(version, 22)
