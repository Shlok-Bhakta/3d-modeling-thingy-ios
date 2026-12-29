#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""The iOS app ships its own splash, menu icon and app icon instead of Blender's logo.

TestFlight builds showed Blender's splash artwork and logo, the Blender logo in the top bar
menu and the Blender logo as the app icon. The app is not Blender, so iOS builds replace those
with a neutral cube. The Donate to Blender link stays.
"""

from pathlib import Path
import json
import struct
import unittest


REPOSITORY = Path(__file__).resolve().parents[3]
IOS_RELEASE = REPOSITORY / "release" / "ios"
IOS_CMAKE = REPOSITORY / "build_files" / "ios" / "cmake"
DATAFILES_CMAKE = REPOSITORY / "source" / "blender" / "editors" / "datafiles" / "CMakeLists.txt"
WM_PLATFORM = REPOSITORY / "source" / "blender" / "windowmanager" / "intern" / "wm_platform_ios.cc"
ASSET_CATALOG = REPOSITORY / "build_files" / "ios" / "compile_asset_catalog.py"


def png_size(path: Path) -> tuple[int, int]:
    header = path.read_bytes()[:24]
    if header[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError(f"{path} is not a PNG (a Git LFS pointer?)")
    return struct.unpack(">II", header[16:24])


class SplashTests(unittest.TestCase):
    def test_app_splash_is_a_real_image_short_enough_for_a_phone(self) -> None:
        splash = IOS_RELEASE / "splash.png"
        self.assertEqual(png_size(splash), (1000, 360))
        self.assertNotEqual(splash.read_bytes(),
                            (REPOSITORY / "release" / "datafiles" / "splash.png").read_bytes())
        self.assertIn("release/ios/splash.png -filter",
                      (REPOSITORY / ".gitattributes").read_text())

    def test_short_screens_get_a_banner_that_is_a_real_image(self) -> None:
        self.assertEqual(png_size(IOS_RELEASE / "splash_compact.png"), (1000, 110))
        self.assertIn("release/ios/splash_compact.png -filter",
                      (REPOSITORY / ".gitattributes").read_text())
        self.assertIn('"${CMAKE_SOURCE_DIR}/release/ios/splash_compact.png"',
                      (IOS_CMAKE / "creator_ios.cmake").read_text())
        self.assertIn('"splash_compact.png"', WM_PLATFORM.read_text())

    def test_splash_is_installed_and_loaded_through_the_custom_splash_override(self) -> None:
        creator = (IOS_CMAKE / "creator_ios.cmake").read_text()
        self.assertIn('"${CMAKE_SOURCE_DIR}/release/ios/splash.png"', creator)
        self.assertIn('DESTINATION "${TARGETDIR_VER}/datafiles/ios"', creator)
        source = WM_PLATFORM.read_text()
        hook = source[source.index("static void wm_init_ios_splash_image()"):]
        hook = hook[: hook.index("\n}\n")]
        self.assertIn('BKE_appdir_folder_id(BLENDER_DATAFILES, "ios")', hook)
        self.assertIn('"splash.png"', hook)
        self.assertIn('BLI_setenv_if_new("BLENDER_CUSTOM_SPLASH"', hook)
        after_homefile = source[source.index("void wm_init_ios_after_homefile"):]
        self.assertIn("wm_init_ios_splash_image();", after_homefile)


class IconTests(unittest.TestCase):
    def test_ios_build_replaces_the_blender_logo_icons(self) -> None:
        platform = (IOS_CMAKE / "platform_ios.cmake").read_text()
        self.assertIn(
            'set(BLENDER_PLATFORM_ICONS_SVG_DIR "${CMAKE_SOURCE_DIR}/release/ios/icons_svg")',
            platform)
        datafiles = DATAFILES_CMAKE.read_text()
        self.assertIn('EXISTS "${BLENDER_PLATFORM_ICONS_SVG_DIR}/${svg}.svg"', datafiles)
        self.assertIn('"${svg}_svg"', datafiles)
        for name in ("blender", "blender_logo_large"):
            # Only names the icon table already has can be replaced.
            self.assertRegex(datafiles, rf"\n\s+{name}\n")
            override = IOS_RELEASE / "icons_svg" / f"{name}.svg"
            upstream = REPOSITORY / "release" / "datafiles" / "icons_svg" / f"{name}.svg"
            self.assertTrue(override.read_text().startswith("<svg"))
            self.assertNotEqual(override.read_text(), upstream.read_text())

    def test_app_icon_is_the_cube_package(self) -> None:
        creator = (IOS_CMAKE / "creator_ios.cmake").read_text()
        self.assertIn('--icon-package \\"${CMAKE_SOURCE_DIR}/release/ios/modeling3d.icon\\"',
                      creator)
        self.assertNotIn("blender_liquid_glass", creator)
        # actool names the icon after the package, which the catalog step passes through.
        self.assertIn("icon_package.stem", ASSET_CATALOG.read_text())
        package = IOS_RELEASE / "modeling3d.icon"
        layers = [layer["image-name"]
                  for group in json.loads((package / "icon.json").read_text())["groups"]
                  for layer in group["layers"]]
        self.assertEqual(layers, ["Cube.svg"])
        self.assertTrue((package / "Assets" / "Cube.svg").is_file())


    def test_devblender_icon_is_the_same_cube_in_another_color(self) -> None:
        release = json.loads((IOS_RELEASE / "modeling3d.icon" / "icon.json").read_text())
        dev = json.loads((IOS_RELEASE / "devblender.icon" / "icon.json").read_text())
        self.assertNotEqual(dev["fill"], release["fill"])
        self.assertEqual(dev["groups"], release["groups"])
        self.assertTrue((IOS_RELEASE / "devblender.icon" / "Assets" / "Cube.svg").is_file())


class FirstLaunchTests(unittest.TestCase):
    def test_first_launch_guide_is_gone(self) -> None:
        ghost = REPOSITORY / "intern" / "ghost" / "intern"
        self.assertEqual(list(ghost.glob("GHOST_IOSOnboarding*")), [])
        self.assertNotIn("Onboarding", (IOS_CMAKE / "ghost_ios.cmake").read_text())
        self.assertNotIn("Onboarding", (ghost / "GHOST_WindowIOS.mm").read_text())
        for flow in (REPOSITORY / "build_files" / "ios" / "maestro").glob("*.yaml"):
            self.assertNotIn("blender_onboarding", flow.read_text(), flow.name)

    def test_first_launch_check_targets_an_iphone_in_landscape(self) -> None:
        import importlib.util

        path = REPOSITORY / "build_files" / "ios" / "simulator_first_launch.py"
        spec = importlib.util.spec_from_file_location("simulator_first_launch", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        flow = module.nothing_covers_blender_flow("LANDSCAPE_LEFT")
        self.assertTrue(flow.startswith("- setOrientation: LANDSCAPE_LEFT\n"))
        # The optional wait gives a guide time to appear before the assertion that none did.
        self.assertLess(flow.index("optional: true"), flow.index("- assertNotVisible:"))
        self.assertIn(f"id: {module.GUIDE_ID}", flow)
        state = {"events": [{"type": "LEFTMOUSE", "value": "PRESS"},
                            {"type": "LEFTMOUSE", "value": "RELEASE"},
                            {"type": "MOUSEMOVE", "value": "NOTHING"}]}
        self.assertEqual(len(module.left_presses(state)), 1)


if __name__ == "__main__":
    unittest.main()
