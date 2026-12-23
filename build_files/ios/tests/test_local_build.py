#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

from pathlib import Path
import re
import subprocess
import unittest


REPOSITORY = Path(__file__).resolve().parents[3]
SCRIPT = REPOSITORY / "build_files/ios/local_build.sh"
WORKFLOW = REPOSITORY / ".github/workflows/ios-pr-preview.yml"


def dependency_downloads(text: str) -> str:
    match = re.search(r"-DBLENDER_DEPENDENCY_DOWNLOADS=([A-Z0-9;]+)", text)
    assert match, "missing BLENDER_DEPENDENCY_DOWNLOADS"
    return match.group(1)


def dependency_targets(text: str) -> list[str]:
    return sorted(set(re.findall(r"\bexternal_[a-z0-9_]+\b", text)))


def run(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), *arguments], capture_output=True, text=True, check=False
    )


class LocalBuildTests(unittest.TestCase):
    def test_dependency_downloads_match_the_preview_workflow(self) -> None:
        self.assertEqual(
            dependency_downloads(SCRIPT.read_text()),
            dependency_downloads(WORKFLOW.read_text()),
        )

    def test_dependency_targets_match_the_preview_workflow(self) -> None:
        self.assertEqual(
            dependency_targets(SCRIPT.read_text()),
            dependency_targets(WORKFLOW.read_text()),
        )

    def test_each_target_uses_its_own_profile_and_sdk(self) -> None:
        script = SCRIPT.read_text()
        self.assertIn(
            "simulator) sdk=iphonesimulator; apple_target=ios-simulator; "
            "profile=blender_ios_sim.cmake",
            script,
        )
        self.assertIn(
            "device) sdk=iphoneos; apple_target=ios; profile=blender_ios_device.cmake",
            script,
        )

    def test_help_lists_every_step(self) -> None:
        result = run("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for step in ("doctor", "fetch", "deps", "host-tools", "app", "dev", "release", "ipa", "test", "smoke", "ui",
                     "all"):
            self.assertRegex(result.stdout, rf"\n  {re.escape(step)}\s")

    def test_dev_and_release_share_one_device_app(self) -> None:
        script = SCRIPT.read_text()
        self.assertIn("dev|release) target=device ;;", script)
        self.assertIn("dev) step_app; package_dev ;;", script)
        self.assertIn("release) step_app; package_release ;;", script)
        self.assertEqual(script.count('"$app_build/bin/Blender.app" "$ipa"'), 1)

    def test_rejects_unknown_target_and_missing_step(self) -> None:
        self.assertEqual(run("--target", "watch", "doctor").returncode, 2)
        self.assertEqual(run().returncode, 2)

    def test_rejects_unknown_step(self) -> None:
        result = run("--target", "simulator", "nonsense")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown step", result.stderr)


if __name__ == "__main__":
    unittest.main()
