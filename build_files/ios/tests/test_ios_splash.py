#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""The splash screen offers cursor or touch and links to the user guide."""

import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock


REPOSITORY = Path(__file__).resolve().parents[3]
SCRIPT = REPOSITORY / "release" / "ios" / "scripts" / "startup" / "ios_splash.py"
GHOST = REPOSITORY / "intern" / "ghost" / "intern"
CREATOR = REPOSITORY / "build_files" / "ios" / "cmake" / "creator_ios.cmake"


class FakeMenu:
    def __init__(self):
        self.before, self.after = [], []

    def prepend(self, draw):
        self.before.append(draw)

    def append(self, draw):
        self.after.append(draw)

    def remove(self, draw):
        for functions in (self.before, self.after):
            if draw in functions:
                functions.remove(draw)


class FakeLayout:
    """Records what a menu draws; every sub-layout shares one list."""

    def __init__(self, drawn=None):
        self.drawn = [] if drawn is None else drawn

    def _child(self, **_options):
        return FakeLayout(self.drawn)

    split = column = row = _child

    def label(self, **_options):
        pass

    separator = label

    def prop(self, _data, name, **options):
        self.drawn.append(("prop", name, options))

    def operator(self, name, **_options):
        button = types.SimpleNamespace(url="")
        self.drawn.append(("operator", name, button))
        return button


class SplashScriptTests(unittest.TestCase):
    def setUp(self):
        self.enabled = False
        touch_mode = types.ModuleType("_ios_touch_mode")
        touch_mode.enabled = lambda: self.enabled
        touch_mode.set_enabled = lambda value: setattr(self, "enabled", value)
        self.types = types.SimpleNamespace(
            WindowManager=type("WindowManager", (), {}),
            WM_MT_splash=FakeMenu(), WM_MT_splash_quick_setup=FakeMenu())
        bpy = types.ModuleType("bpy")
        bpy.types = self.types
        props = types.ModuleType("bpy.props")
        props.EnumProperty = lambda **options: options
        modules = {"bpy": bpy, "bpy.props": props, "_ios_touch_mode": touch_mode}
        patcher = mock.patch.dict(sys.modules, modules)
        patcher.start()
        self.addCleanup(patcher.stop)
        spec = importlib.util.spec_from_file_location("ios_splash", SCRIPT)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.module.register()

    def drawn(self, functions):
        layout = FakeLayout()
        for draw in functions:
            draw(types.SimpleNamespace(layout=layout), types.SimpleNamespace(window_manager=None))
        return layout.drawn

    def test_quick_setup_starts_with_the_choice_and_ends_with_the_guide(self):
        before = self.drawn(self.types.WM_MT_splash_quick_setup.before)
        self.assertEqual([item[:2] for item in before], [("prop", "ios_finger_controls")])
        self.assertTrue(before[0][2]["expand"])
        after = self.drawn(self.types.WM_MT_splash_quick_setup.after)
        self.assertEqual([item[:2] for item in after], [("operator", "wm.url_open")])
        self.assertEqual(after[0][2].url, self.module.GUIDE_URL)

    def test_the_regular_splash_only_gains_the_guide(self):
        drawn = self.drawn(self.types.WM_MT_splash.after)
        self.assertEqual([item[:2] for item in drawn], [("operator", "wm.url_open")])

    def test_the_choice_starts_on_cursor_and_is_stored(self):
        prop = self.types.WindowManager.ios_finger_controls
        self.assertEqual([item[0] for item in prop["items"]], ["CURSOR", "TOUCH"])
        self.assertEqual(prop["get"](None), 0)
        prop["set"](None, 1)
        self.assertIs(self.enabled, True)
        self.assertEqual(prop["get"](None), 1)

    def test_unregister_removes_everything(self):
        self.module.unregister()
        for menu in (self.types.WM_MT_splash, self.types.WM_MT_splash_quick_setup):
            self.assertEqual((menu.before, menu.after), ([], []))
        self.assertFalse(hasattr(self.types.WindowManager, "ios_finger_controls"))

    def test_guide_is_the_help_keys_page_and_the_script_ships(self):
        belt = (GHOST / "GHOST_IOSModifierBelt.mm").read_text()
        self.assertEqual(re.search(r'GHOST_IOSHelpURL = @"([^"]+)"', belt).group(1),
                         self.module.GUIDE_URL)
        self.assertIn("release/ios/scripts/startup/ios_splash.py", CREATOR.read_text())


class SetupTouchTests(unittest.TestCase):
    def test_taps_press_buttons_during_setup_and_otherwise_click_at_an_aimed_cursor(self):
        harness = r'''
            #include "GHOST_IOSTouchMode.hh"
            #import <Foundation/Foundation.h>
            #undef NDEBUG
            #include <cassert>
            int main() {
              @autoreleasepool {
                __block int changes = 0;
                [NSNotificationCenter.defaultCenter
                    addObserverForName:GHOST_IOSTouchModeChanged object:nil queue:nil
                    usingBlock:^(NSNotification *) { changes++; }];
                [NSUserDefaults.standardUserDefaults setVolatileDomain:@{}
                                                               forName:NSArgumentDomain];
                GHOST_IOSTouchMode_setEnabled(false);
                assert(changes == 1 && !GHOST_IOSTouchMode_enabled());
                assert(!GHOST_IOSTouchMode_tapsDirectly(5, 5, false) && "no setup");

                GHOST_IOSTouchMode_setSetup([](double x, double) { return x < 10; });
                assert(GHOST_IOSTouchMode_duringSetup());
                assert(changes == 1 && !GHOST_IOSTouchMode_enabled() && "the cursor stays visible");
                assert(GHOST_IOSTouchMode_tapsDirectly(5, 5, false));
                assert(GHOST_IOSTouchMode_tapsDirectly(5, 5, true) && "buttons always work");
                assert(GHOST_IOSTouchMode_tapsDirectly(50, 5, false));
                assert(!GHOST_IOSTouchMode_tapsDirectly(50, 5, true) && "clicks at the cursor");

                GHOST_IOSTouchMode_setSetup(nullptr);
                assert(!GHOST_IOSTouchMode_duringSetup());
                assert(!GHOST_IOSTouchMode_tapsDirectly(5, 5, false));
                [NSUserDefaults.standardUserDefaults removeObjectForKey:@"GHOST_IOSTouchMode"];
              }
            }
        '''
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "setup_touch.mm"
            source.write_text(harness)
            binary = Path(folder) / "setup_touch"
            built = subprocess.run(
                ["xcrun", "clang++", "-std=c++17", "-fno-objc-arc", "-framework", "Foundation", "-I",
                 str(GHOST), str(source), str(GHOST / "GHOST_IOSTouchMode.mm"), "-o", str(binary)],
                capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    unittest.main()
