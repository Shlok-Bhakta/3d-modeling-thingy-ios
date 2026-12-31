#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Go through first-time Quick Setup on an iPhone SE the way a new user would.

A TestFlight tester never found touch mode, so Quick Setup asks for it. The iPhone SE has the least
room, and the splash used to push Continue off its screen. On a fresh install each time, tapping
the buttons directly, without aiming the cursor first:

touch:    Touch hides the cursor at once, and Continue stores touch mode and the preferences.
cursor:   The cursor shows from the start. A tap outside the card leaves it open, and Continue keeps
          the cursor and stores the preferences.
aim:      A swipe moves the cursor, and tapping beside the buttons then clicks at the cursor, as it
          does after setup: first outside the card, which leaves it open, then on Continue. With the
          cursor somewhere else, a tap on Touch and on Cursor still presses them.
guide:    How to Use This App opens the browser.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time

from simulator_modal_confirm import slide, with_pan_slop
from simulator_modifier_belt import SAFARI, TOUCH_MODE_KEY, tap

HERE = Path(__file__).resolve().parent
FLOWS = ("touch", "cursor", "aim", "guide")
DEVICE_TYPE = "com.apple.CoreSimulator.SimDeviceType.iPhone-SE-3rd-generation"
# The landscape window, in points.
SCREEN_POINTS = (667, 375)
# Button centers in the window, from its top-left corner.
TOUCH = (0.622, 0.225)
CURSOR = (0.52, 0.225)
CONTINUE = (0.501, 0.808)
GUIDE = (0.501, 0.944)
# The splash banner, left of the cube.
BANNER = (0.2, 0.06)
# In the 3D Viewport, left of the card.
OUTSIDE = (0.1, 0.6)


def run(*args: str, check: bool = True, **kwargs) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, check=check, text=True, capture_output=True, **kwargs)


def to_device(point: tuple[float, float]) -> tuple[float, float]:
    """HID touches use the portrait screen, which the app shows turned to landscape."""
    x, y = point
    return 1.0 - y, x


def bmp_pixel(data: bytes, x: float, y: float) -> tuple[int, int, int]:
    """Read one pixel of an uncompressed BMP, by fraction from the top-left corner."""
    offset = int.from_bytes(data[10:14], "little")
    width = int.from_bytes(data[18:22], "little", signed=True)
    height = int.from_bytes(data[22:26], "little", signed=True)
    channels = int.from_bytes(data[28:30], "little") // 8
    stride = (width * channels + 3) // 4 * 4
    row = min(int(y * abs(height)), abs(height) - 1)
    if height > 0:
        row = height - 1 - row
    start = offset + row * stride + min(int(x * width), width - 1) * channels
    blue, green, red = data[start:start + 3]
    return red, green, blue


def is_banner(pixel: tuple[int, int, int]) -> bool:
    red, _green, blue = pixel
    return blue > red + 40


def evaluate(flow: str, touch_mode: bool, preferences: bool, browser: bool) -> list[str]:
    problems = []
    if flow == "guide":
        return [] if browser else ["guide: the link did not open the browser"]
    if touch_mode != (flow == "touch"):
        problems.append(f"{flow}: touch mode is {'on' if touch_mode else 'off'} after setup")
    if not preferences:
        problems.append(f"{flow}: tapping Continue did not finish setup")
    return problems


class QuickSetup:
    def __init__(self, app: Path, udid: str, output: Path):
        self.app, self.udid, self.output = app, udid, output
        info = plistlib.loads((app / "Info.plist").read_bytes())
        self.bundle = info["CFBundleIdentifier"]
        self.version = ".".join(info["CFBundleShortVersionString"].split(".")[:2])
        self.env = dict(os.environ, DEVELOPER_DIR=run("xcode-select", "-p").stdout.strip())
        self.helper = output / "simulator_gesture_hid"
        run("xcrun", "clang", "-fobjc-arc", "-framework", "Foundation", "-framework", "AppKit",
            str(HERE / "simulator_gesture_hid.m"), "-o", str(self.helper), env=self.env)
        self.observer = output / "observer.dylib"
        run("xcrun", "--sdk", "iphonesimulator", "clang", "-target",
            "arm64-apple-ios18.0-simulator", "-fobjc-arc", "-dynamiclib", "-framework",
            "Foundation", "-framework", "GameController", "-framework", "UIKit",
            str(HERE / "tests" / "hardware_input_observer.m"), "-o", str(self.observer))

    def container(self) -> Path:
        return Path(run("xcrun", "simctl", "get_app_container", self.udid, self.bundle,
                        "data").stdout.strip())

    def cursor(self) -> tuple[str, tuple[float, float]]:
        """The shape of the cursor on screen, empty if there is none, and where it is."""
        state = json.loads((self.container() / "tmp" / "hardware-os.json").read_text())["cursor"]
        x, y = state["app_position"]
        return state["app_shape"], (x / SCREEN_POINTS[0], y / SCREEN_POINTS[1])

    def card_open(self) -> bool:
        return is_banner(self.pixel(BANNER))

    def send(self, events: list[dict]) -> None:
        run(str(self.helper), self.udid, input=json.dumps(events), env=self.env)
        time.sleep(1.5)

    def aim(self, target: tuple[float, float]) -> bool:
        """Swipe until the cursor is on `target`."""
        for _ in range(8):
            _, position = self.cursor()
            delta = [b - a for a, b in zip(position, target)]
            if all(abs(d * size) < 8 for d, size in zip(delta, SCREEN_POINTS)):
                return True
            delta = with_pan_slop([max(-0.4, min(0.4, d)) for d in delta], SCREEN_POINTS)
            events = slide((0.5 - delta[0] / 2, 0.5 - delta[1] / 2), delta, screen=SCREEN_POINTS)
            for event in events:
                event["points"] = [to_device(point) for point in event["points"]]
            self.send(events)
        return False

    def screenshot(self, name: str) -> Path:
        path = self.output / f"{name}.png"
        run("xcrun", "simctl", "io", self.udid, "screenshot", str(path))
        return path

    def pixel(self, point: tuple[float, float]) -> tuple[int, int, int]:
        bitmap = self.output / "screen.bmp"
        run("sips", "-s", "format", "bmp", str(self.screenshot("screen")), "--out", str(bitmap))
        return bmp_pixel(bitmap.read_bytes(), *point)

    def tap(self, point: tuple[float, float]) -> None:
        self.send(tap(to_device(point), 0.2))

    def safari_running(self) -> bool:
        return SAFARI in run("xcrun", "simctl", "spawn", self.udid, "launchctl", "list").stdout

    def stored_touch_mode(self, container: Path) -> bool:
        preferences = container / "Library" / "Preferences" / f"{self.bundle}.plist"
        # The system writes the file some time after the app stores a value.
        time.sleep(3)
        return preferences.exists() and bool(
            plistlib.loads(preferences.read_bytes()).get(TOUCH_MODE_KEY))

    def flow(self, name: str) -> list[str]:
        run("xcrun", "simctl", "uninstall", self.udid, self.bundle, check=False)
        run("xcrun", "simctl", "install", self.udid, str(self.app))
        run("xcrun", "simctl", "launch", self.udid, self.bundle,
            env=dict(os.environ, SIMCTL_CHILD_DYLD_INSERT_LIBRARIES=str(self.observer)))
        deadline = time.monotonic() + 180
        while not self.card_open():
            if time.monotonic() > deadline:
                raise RuntimeError("the splash screen did not open")
            time.sleep(1)
        # The first frames after compiling shaders are slow, and a tap could land between them.
        time.sleep(3)
        self.screenshot(f"{name}-setup")
        problems = []
        browser = False
        if not self.cursor()[0]:
            problems.append(f"{name}: Cursor is selected but there is no cursor")
        if name == "guide":
            run("xcrun", "simctl", "terminate", self.udid, SAFARI, check=False)
            if self.safari_running():
                raise RuntimeError("the browser was already running")
            self.tap(GUIDE)
            deadline = time.monotonic() + 30
            while not (browser := self.safari_running()) and time.monotonic() < deadline:
                time.sleep(0.5)
            time.sleep(3)
        else:
            if name == "touch":
                self.tap(TOUCH)
                self.screenshot("touch-picked")
                if self.cursor()[0]:
                    problems.append("touch: the cursor is still there after picking Touch")
            elif name == "cursor":
                self.tap(OUTSIDE)
                if not self.card_open():
                    problems.append("cursor: a tap outside the card closed it")
            else:
                if not self.aim(OUTSIDE):
                    problems.append(f"aim: swiping left the cursor at {self.cursor()}")
                self.tap(BANNER)
                self.screenshot("aim-outside")
                if not self.card_open():
                    problems.append("aim: a click outside the card closed it")
                self.tap(TOUCH)
                if self.cursor()[0]:
                    problems.append("aim: a tap on Touch missed it")
                self.tap(CURSOR)
                if not self.cursor()[0]:
                    problems.append("aim: a tap on Cursor did not bring the cursor back")
                self.aim(CONTINUE)
                self.screenshot("aim-continue")
            # In `aim` the cursor is already there, so tap somewhere else.
            self.tap(BANNER if name == "aim" else CONTINUE)
        self.screenshot(f"{name}-after")
        container = self.container()
        saved = container / "Documents" / "Settings" / self.version / "config" / "userpref.blend"
        run("xcrun", "simctl", "terminate", self.udid, self.bundle, check=False)
        return problems + evaluate(name, self.stored_touch_mode(container), saved.exists(),
                                   browser)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--device", help="UDID of a booted iPhone SE simulator")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--flow", action="append", choices=FLOWS)
    args = parser.parse_args()
    output = (args.output or Path(tempfile.mkdtemp(prefix="blender-quick-setup-"))).resolve()
    output.mkdir(parents=True, exist_ok=True)
    udid = args.device
    if udid is None:
        runtimes = json.loads(run("xcrun", "simctl", "list", "runtimes", "--json").stdout)
        ios = [r for r in runtimes["runtimes"] if r["platform"] == "iOS" and r["isAvailable"]]
        udid = run("xcrun", "simctl", "create", "Blender quick setup", DEVICE_TYPE,
                   ios[-1]["identifier"]).stdout.strip()
    problems = []
    try:
        if args.device is None:
            run("xcrun", "simctl", "boot", udid)
            run("xcrun", "simctl", "bootstatus", udid, "-b")
        setup = QuickSetup(args.app.resolve(), udid, output)
        for flow in args.flow or FLOWS:
            found = setup.flow(flow)
            print(f"{'FAIL' if found else 'PASS'}: {flow}", flush=True)
            problems += found
    finally:
        if args.device is None:
            run("xcrun", "simctl", "shutdown", udid, check=False)
            run("xcrun", "simctl", "delete", udid, check=False)
    for problem in problems:
        print(f"  - {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
