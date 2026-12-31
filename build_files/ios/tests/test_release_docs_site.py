# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

import json
from pathlib import Path
import re
import unittest


REPOSITORY = Path(__file__).resolve().parents[3]
SITE = REPOSITORY / "docs-site"
MEDIA = REPOSITORY / "docs-media"


class ReleaseDocsSiteTests(unittest.TestCase):
    def test_starlight_site_uses_bun_and_separate_media(self) -> None:
        package = (SITE / "package.json").read_text()
        config = (SITE / "astro.config.mjs").read_text()

        self.assertIn('"astro"', package)
        self.assertIn('"@astrojs/starlight"', package)
        self.assertTrue((SITE / "bun.lock").is_file())
        self.assertIn("starlight(", config)
        self.assertIn("base: '/3d-modeling-thingy-ios'", config)
        self.assertIn("publicDir: '../docs-media'", config)
        self.assertTrue(MEDIA.is_dir())

    def test_pages_deploy_runs_for_main_with_official_actions(self) -> None:
        workflow = (REPOSITORY / ".github" / "workflows" / "docs-pages.yml").read_text()

        self.assertIn("branches: [main]", workflow)
        self.assertIn("withastro/action@v6", workflow)
        self.assertIn("actions/deploy-pages@v5", workflow)
        self.assertIn("path: docs-site", workflow)
        self.assertIn("pages: write", workflow)
        self.assertIn("id-token: write", workflow)

    def test_release_guide_covers_every_ios_control_group(self) -> None:
        docs = SITE / "src" / "content" / "docs"
        required_pages = (
            "index.mdx",
            "what-is-different.mdx",
            "install.md",
            "controls/touch.mdx",
            "controls/on-screen-keys.mdx",
            "controls/keyboard-mouse-pencil.mdx",
            "controls/video-guide.mdx",
            "workflow/everyday-tasks.mdx",
            "workflow/files-and-windows.mdx",
            "workflow/rendering.mdx",
            "workflow/settings.mdx",
            "faq.md",
            "limitations.md",
        )
        for page in required_pages:
            self.assertTrue((docs / page).is_file(), page)

        touch = (docs / "controls" / "touch.mdx").read_text()
        for control in (
            "One-finger drag",
            "One-finger tap",
            "Tap, then drag",
            "One-finger triple tap",
            "Two-finger tap",
            "Two-finger hold",
            "Two-finger drag",
            "Pinch",
            "Three-finger tap",
            "Three-finger drag",
            "Four-finger tap",
            "stops at the edges",
            "acceleration",
        ):
            self.assertIn(control, touch)

        hardware = (docs / "controls" / "keyboard-mouse-pencil.mdx").read_text()
        for control in (
            "left, middle, and right buttons",
            "hardware keyboard",
            "Apple Pencil",
            "pressure",
            "tilt",
            "double tap",
        ):
            self.assertIn(control, hardware)

    def test_install_guide_describes_free_sidestore_path_and_expiry(self) -> None:
        install = (SITE / "src" / "content" / "docs" / "install.md").read_text()

        self.assertIn("SideStore", install)
        self.assertIn("LocalDevVPN", install)
        self.assertIn("Apple Account", install)
        self.assertIn("7 days", install)
        self.assertIn("iOS or iPadOS 18", install)
        self.assertIn("sidestore://install?url=", install)
        self.assertIn("releases/latest/download/Blender-iOS.ipa", install)

    def test_every_clip_has_its_files_and_is_in_the_video_guide(self) -> None:
        clips = json.loads((MEDIA / "clips" / "clips.json").read_text())
        files = {path.name for path in (MEDIA / "clips").iterdir()} - {"clips.json"}
        self.assertEqual({f"{name}.{kind}" for name in clips for kind in ("mp4", "webp")}, files)

        docs = SITE / "src" / "content" / "docs"
        used = {
            path.relative_to(docs).as_posix(): set(re.findall(r'<Clip name="([^"]+)"', path.read_text()))
            for path in docs.rglob("*.mdx")
        }
        for page, names in used.items():
            self.assertEqual(set(), names - set(clips), page)
        self.assertEqual(set(clips), used["controls/video-guide.mdx"])

    def test_internal_links_and_media_exist(self) -> None:
        docs = SITE / "src" / "content" / "docs"
        pages = {}
        for path in docs.rglob("*.md*"):
            slug = path.relative_to(docs).with_suffix("").as_posix()
            pages["" if slug == "index" else f"{slug}/"] = path.read_text()

        def anchors(text: str) -> set[str]:
            headings = re.findall(r"^#{2,4} (.+)$", text, re.MULTILINE)
            return {re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-") for heading in headings}

        for slug, text in pages.items():
            for target, anchor in re.findall(r"/3d-modeling-thingy-ios/([\w./-]*)(?:#([\w-]+))?", text):
                # Skip links to the GitHub repository, which has the same name.
                if target.startswith(("issues", "blob", "releases")):
                    continue
                with self.subTest(page=slug, target=target, anchor=anchor):
                    self.assertTrue(target in pages or (MEDIA / target).is_file())
                    if anchor:
                        self.assertIn(anchor, anchors(pages[target]))

    def test_public_docs_never_load_planista_assets(self) -> None:
        offenders = []
        for root in (SITE, MEDIA):
            for path in root.rglob("*"):
                if path.is_file() and path.suffix.lower() in {
                    ".astro", ".css", ".html", ".js", ".json", ".md", ".mdx", ".mjs", ".ts", ".yaml", ".yml"
                }:
                    if "planista" in path.read_text(errors="ignore").lower():
                        offenders.append(path.relative_to(REPOSITORY).as_posix())
        self.assertEqual([], offenders)

    def test_documentation_media_stays_small(self) -> None:
        media_files = [path for path in MEDIA.rglob("*") if path.is_file()]
        self.assertTrue(media_files)
        self.assertLess(sum(path.stat().st_size for path in media_files), 50 * 1024 * 1024)
        for path in media_files:
            self.assertLess(path.stat().st_size, 10 * 1024 * 1024, path.name)


if __name__ == "__main__":
    unittest.main()
