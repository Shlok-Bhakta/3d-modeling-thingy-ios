#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

IOS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IOS))

import simulator_ui_suite as suite  # noqa: E402


class SimulatorUISuiteTests(unittest.TestCase):
    def test_every_harness_is_in_the_suite_or_excluded_with_a_reason(self) -> None:
        harnesses = {path.name for path in IOS.glob("simulator_*.py")} - {"simulator_ui_suite.py"}
        covered = {case.script for case in suite.CASES} | set(suite.NOT_IN_SUITE)
        self.assertEqual(sorted(harnesses - covered), [], "add new harnesses to CASES")
        self.assertEqual(sorted(covered - harnesses), [], "remove deleted harnesses")
        self.assertTrue(all(suite.NOT_IN_SUITE.values()))

    def test_case_names_are_unique(self) -> None:
        names = [case.name for case in suite.CASES]
        self.assertEqual(len(names), len(set(names)))

    def test_each_harness_accepts_the_arguments_the_suite_passes(self) -> None:
        for script in sorted({case.script for case in suite.CASES}):
            with self.subTest(script=script):
                result = subprocess.run([sys.executable, str(IOS / script), "--help"],
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)
                for case in (c for c in suite.CASES if c.script == script):
                    expected = ["--app", *(a for a in case.args if a.startswith("--"))]
                    if case.device:
                        expected.append("--device")
                    if case.output:
                        expected.append("--output")
                    for option in expected:
                        self.assertIn(option, result.stdout, f"{case.name} passes {option}")

    def test_a_case_with_a_device_gets_exactly_that_device(self) -> None:
        case = next(c for c in suite.CASES if c.device)
        arguments = suite.command(case, Path("/A.app"), Path("/out"), "UDID")
        self.assertEqual(arguments[arguments.index("--device") + 1], "UDID")
        own = next(c for c in suite.CASES if c.device is None)
        self.assertNotIn("--device", suite.command(own, Path("/A.app"), Path("/out"), None))

    def test_simulator_names_carry_the_device_family_harnesses_look_for(self) -> None:
        self.assertIn("iPhone", suite.simulator_name("file-access-iphone", suite.IPHONE))
        self.assertIn("iPad", suite.simulator_name("file-access-ipad", suite.IPAD))
        self.assertNotIn("iPhone", suite.simulator_name("file-drop", suite.IPAD))

    def test_selection(self) -> None:
        self.assertEqual([c.name for c in suite.select(["file-drop"], [], [])], ["file-drop"])
        self.assertNotIn("extensions", [c.name for c in suite.select([], [], ["network"])])
        self.assertNotIn("file-drop", [c.name for c in suite.select([], ["file-drop"], [])])
        with self.assertRaises(SystemExit):
            suite.select(["no-such-case"], [], [])

    def test_refuses_to_run_while_device_hub_is_open(self) -> None:
        app = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Blender.app"
        app.mkdir()
        (app / "Info.plist").write_text("")
        argv = ["simulator_ui_suite.py", "--app", str(app), "--output", str(app.parent / "out")]
        with mock.patch.object(suite, "device_hub_running", return_value=True), \
                mock.patch.object(sys, "argv", argv), \
                mock.patch.object(suite, "run_case") as run_case, \
                contextlib.redirect_stderr(io.StringIO()) as stderr, \
                self.assertRaises(SystemExit):
            suite.main()
        run_case.assert_not_called()
        self.assertIn("quit DeviceHub", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
