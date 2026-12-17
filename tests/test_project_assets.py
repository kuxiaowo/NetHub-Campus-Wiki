"""CAS project directory, icon and version-8 migration tests."""

from __future__ import annotations

from pathlib import Path
import shutil
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

class ProjectAssetStorageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(__file__).resolve().parents[1] / "public" / "CAS" / "__asset_rules_test__"
        cls.root.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (4, 4), "red").save(cls.root / "icon.jpg")
        Image.new("RGB", (4, 4), "blue").save(cls.root / "icon.png")
        (cls.root / "activities").mkdir(exist_ok=True)
        Image.new("RGB", (4, 4), "green").save(cls.root / "activities" / "one.jpg")

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.root, ignore_errors=True)

    def test_icon_priority_and_relative_resolution(self) -> None:
        from backend.project_assets import (
            normalize_asset_dir,
            normalize_relative_image_path,
            project_icon_url,
            public_updates,
        )

        asset_dir = "/CAS/__asset_rules_test__/"
        self.assertEqual(normalize_asset_dir(asset_dir, require_exists=True), asset_dir)
        self.assertEqual(project_icon_url(asset_dir), f"{asset_dir}icon.png")
        self.assertEqual(
            normalize_relative_image_path("activities/one.jpg", asset_dir, require_exists=True),
            "activities/one.jpg",
        )
        updates = [{"id": "a" * 32, "content": "测试", "images": ["activities/one.jpg"]}]
        self.assertEqual(public_updates(updates, asset_dir)[0]["images"], [f"{asset_dir}activities/one.jpg"])

    def test_r2_icon_lookup_is_cached_and_upload_invalidates_it(self) -> None:
        from backend.project_assets import invalidate_project_icon_cache, project_icon_url

        class FakeR2:
            def __init__(self):
                self.objects = {"CAS/__cached_icon_test__/icon.png"}
                self.list_calls = []

            def list_key_prefix(self, prefix, *, cursor=None, limit=100):
                self.list_calls.append((prefix, cursor, limit))
                return SimpleNamespace(
                    objects=[SimpleNamespace(key=key) for key in self.objects if key.startswith(prefix)],
                    has_more=False,
                    next_cursor=None,
                )

        storage = FakeR2()
        asset_dir = "/CAS/__cached_icon_test__/"
        with patch("backend.project_assets.get_media_storage", return_value=storage):
            self.assertTrue(project_icon_url(asset_dir).endswith("/icon.png"))
            self.assertEqual(len(storage.list_calls), 1)
            self.assertTrue(project_icon_url(asset_dir).endswith("/icon.png"))
            self.assertEqual(len(storage.list_calls), 1)

            storage.objects.add("CAS/__cached_icon_test__/icon.webp")
            invalidate_project_icon_cache("CAS/__cached_icon_test__/icon.webp")
            self.assertTrue(project_icon_url(asset_dir).endswith("/icon.webp"))
            self.assertEqual(len(storage.list_calls), 2)

    def test_r2_icon_priority_across_list_pages(self) -> None:
        from backend.project_assets import project_icon_url

        class PagedR2:
            def list_key_prefix(self, _prefix, *, cursor=None, limit=100):
                key = "CAS/__paged_icon_test__/icon.png" if cursor is None else "CAS/__paged_icon_test__/icon.webp"
                return SimpleNamespace(
                    objects=[SimpleNamespace(key=key)],
                    has_more=cursor is None,
                    next_cursor="next" if cursor is None else None,
                )

        with patch("backend.project_assets.get_media_storage", return_value=PagedR2()):
            self.assertTrue(project_icon_url("/CAS/__paged_icon_test__/").endswith("/icon.webp"))

    def test_paths_cannot_escape_cas_project_directory(self) -> None:
        from backend.project_assets import ProjectAssetError, normalize_asset_dir, normalize_relative_image_path

        with self.assertRaises(ProjectAssetError):
            normalize_asset_dir("/uploads/example/")
        with self.assertRaises(ProjectAssetError):
            normalize_asset_dir("/CAS/../uploads/")
        with self.assertRaises(ProjectAssetError):
            normalize_relative_image_path("../icon.png", "/CAS/__asset_rules_test__/")
        with self.assertRaises(ProjectAssetError):
            normalize_relative_image_path("https://example.com/photo.png", "/CAS/__asset_rules_test__/")



if __name__ == "__main__":
    unittest.main()
