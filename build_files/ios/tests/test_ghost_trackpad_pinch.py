#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-License-Identifier: GPL-2.0-or-later

"""A pinch on an iPad trackpad must zoom the view.

A TestFlight tester reported that trackpad zoom stopped working. The pinch recognizer only
accepted touchscreen touches, which opts it out of trackpad pinches, and its handler ignored any
pinch without two touch locations. A trackpad pinch has no touches: UIKit only reports its scale.
"""

from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest


REPOSITORY = Path(__file__).resolve().parents[3]
GHOST_INTERN = REPOSITORY / "intern" / "ghost" / "intern"
WINDOW_SOURCE = GHOST_INTERN / "GHOST_WindowIOS.mm"
PINCH_HEADER = GHOST_INTERN / "GHOST_IOSTrackpadPinch.hh"
GHOST_CMAKE = REPOSITORY / "build_files" / "ios" / "cmake" / "ghost_ios.cmake"


def run_pinch_harness(test: unittest.TestCase, body: str) -> None:
    harness = textwrap.dedent(
        """
        #include "GHOST_IOSTrackpadPinch.hh"

        #include <cmath>
        #include <cstdio>
        #include <cstdlib>

        #define CHECK(expr) \\
          do { \\
            if (!(expr)) { \\
              std::fprintf(stderr, "%s:%d: CHECK(%s) failed\\n", __FILE__, __LINE__, #expr); \\
              std::exit(1); \\
            } \\
          } while (0)

        static bool near(const double a, const double b)
        {
          return std::fabs(a - b) < 1e-9;
        }

        int main()
        {
        """
    ) + textwrap.indent(textwrap.dedent(body), "  ") + "\n  return 0;\n}\n"

    with tempfile.TemporaryDirectory() as directory:
        temporary = Path(directory)
        source = temporary / "trackpad_pinch_test.cc"
        executable = temporary / "trackpad_pinch_test"
        source.write_text(harness)
        compile_result = subprocess.run(
            ["xcrun", "clang++", "-std=c++17", "-Wall", "-Werror", "-I", str(GHOST_INTERN),
             str(source), "-o", str(executable)],
            capture_output=True,
            text=True,
        )
        test.assertEqual(compile_result.returncode, 0, compile_result.stderr)
        result = subprocess.run([str(executable)], capture_output=True, text=True)
        test.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def method(source: str, signature: str) -> str:
    body = source[source.index(signature) :]
    return body[: body.index("\n}\n")]


class TrackpadPinchTests(unittest.TestCase):
    def test_scale_changes_become_macos_sized_magnify_steps(self) -> None:
        run_pinch_harness(
            self,
            """
            GHOST_IOSTrackpadPinch pinch;
            pinch.begin(1.0);
            /* Spreading the fingers zooms in, like a touchscreen pinch's growing distance. */
            CHECK(near(pinch.change(1.1), 0.1 * GHOST_IOSTrackpadPinch::magnify_factor));
            CHECK(near(pinch.change(1.1), 0.0));
            /* Each step is relative to the previous scale, not the gesture's start. */
            CHECK(near(pinch.change(1.0), -0.1 * GHOST_IOSTrackpadPinch::magnify_factor));
            CHECK(pinch.change(0.8) < 0.0);

            /* A new gesture starts from its own scale, without a jump. */
            pinch.begin(1.0);
            CHECK(near(pinch.change(1.0), 0.0));
            """,
        )


class TrackpadPinchWiringTests(unittest.TestCase):
    def test_pinch_recognizer_accepts_the_trackpad(self) -> None:
        source = WINDOW_SOURCE.read_text()
        line = source[source.index("zoom_gesture_recognizer.allowedTouchTypes") :]
        line = line[: line.index(";")]
        self.assertIn("UITouchTypeDirect", line)
        self.assertIn("UITouchTypeIndirectPointer", line)

    def test_a_pinch_without_touches_zooms_from_its_scale(self) -> None:
        handler = method(WINDOW_SOURCE.read_text(),
                         "- (void)handleZoom:(GHOSTUIPinchGestureRecognizer *)sender\n{")
        trackpad = handler[: handler.index("getScaledDistance")]
        # The trackpad branch must run before the two-touch distance code, which needs touch
        # locations a trackpad pinch does not have.
        self.assertIn("trackpad_pinch.begin(sender.scale)", trackpad)
        self.assertIn("trackpad_pinch.change(sender.scale)", trackpad)
        self.assertIn("UserInputEvent::EventTypes::PINCH_GESTURE", trackpad)

    def test_header_is_listed_with_the_ios_ghost_sources(self) -> None:
        self.assertTrue(PINCH_HEADER.exists())
        self.assertIn("intern/GHOST_IOSTrackpadPinch.hh", GHOST_CMAKE.read_text())


if __name__ == "__main__":
    unittest.main()
