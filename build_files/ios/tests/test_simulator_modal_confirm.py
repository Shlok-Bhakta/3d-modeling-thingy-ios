#!/usr/bin/env python3

"""Unit coverage for the pure parts of the modal tool confirm harness."""

from pathlib import Path
import importlib.util
import math
import sys
import unittest


IOS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IOS))


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, IOS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


harness = load("simulator_modal_confirm")
KNIFE = "MESH_OT_knife_tool"
LINE = "GREASE_PENCIL_OT_primitive_line"


def state(modal, strokes=None, vertices=8):
    return {"modal": modal, "strokes": strokes, "vertices": vertices}


class ModalConfirmHarnessTests(unittest.TestCase):
    def test_return_finishes_the_knife_and_applies_the_cut(self) -> None:
        running = state([KNIFE])
        self.assertEqual(harness.evaluate("knife", "return", state([]), running, running,
                                          state([], vertices=12)), [])

    def test_a_knife_that_keeps_running_or_drops_the_cut_fails(self) -> None:
        running = state([KNIFE])
        failures = harness.evaluate("knife", "return", state([]), running, running,
                                    state([KNIFE]))
        self.assertEqual(len(failures), 2)

    def test_return_keeps_the_line_and_escape_drops_it(self) -> None:
        before = state([], strokes=0)
        running = state([LINE], strokes=1)
        self.assertEqual(harness.evaluate("line", "return", before, running, running,
                                          state([], strokes=1)), [])
        self.assertEqual(harness.evaluate("line", "escape", before, running, running,
                                          state([], strokes=0)), [])
        self.assertEqual(len(harness.evaluate("line", "escape", before, running, running,
                                              state([], strokes=1))), 1)

    def test_a_line_that_was_never_drawn_fails(self) -> None:
        empty = state([], strokes=0)
        running = state([LINE], strokes=0)
        failures = harness.evaluate("line", "return", empty, running, running, empty)
        self.assertEqual(len(failures), 2)

    def test_the_tool_must_start_and_survive_a_plain_tap(self) -> None:
        empty = state([], strokes=0)
        failures = harness.evaluate("line", "return", empty, empty, empty, empty)
        self.assertEqual(len(failures), 4)

    def test_only_this_launchs_fixture_state_counts(self) -> None:
        stale = {"launch": "1", "error": "Traceback from the previous case", "targets": {}}
        self.assertFalse(harness.fixture_ready(stale, "2"))
        self.assertFalse(harness.fixture_ready({"launch": "2", "targets": {}}, "2"))
        self.assertTrue(harness.fixture_ready({"launch": "2", "targets": {"a": [1, 2]}}, "2"))
        with self.assertRaises(RuntimeError):
            harness.fixture_ready({"launch": "2", "error": "setup failed"}, "2")

    def test_cursor_delta_flips_blenders_bottom_left_origin(self) -> None:
        current = {"pointer": [100, 100], "width": 1000, "height": 2000}
        self.assertEqual(harness.cursor_delta(current, [300, 500]), (0.2, -0.2))

    def test_slides_move_at_the_speed_the_cursor_follows_exactly(self) -> None:
        for delta in ((0.3, -0.2), (0.02, 0.0)):
            events = harness.slide((0.5, 0.5), delta)
            points = [event["points"][0] for event in events]
            distance = math.dist(*((x * harness.SCREEN_POINTS[0], y * harness.SCREEN_POINTS[1])
                                   for x, y in (points[0], points[-1])))
            moving = sum(event["wait"] for event in events if event["phase"] == 6)
            self.assertTrue(120 <= distance / moving <= 160)

    def test_slides_make_up_for_the_distance_before_a_pan(self) -> None:
        dx, dy = harness.with_pan_slop((0.0, 0.1))
        self.assertEqual(dx, 0)
        self.assertAlmostEqual((dy - 0.1) * harness.SCREEN_POINTS[1], harness.PAN_SLOP_POINTS)
        self.assertEqual(harness.with_pan_slop((0, 0)), (0, 0))

    def test_touches_release_every_contact_and_stay_on_screen(self) -> None:
        for events in (harness.tap((0.5, 0.5)), harness.slide((0.4, 0.5), (0.3, -0.2)),
                       harness.press_drag((0.1, 0.05))):
            down = 0
            for i, event in enumerate(events):
                self.assertTrue(all(0 <= c <= 1 for point in event["points"] for c in point))
                down += {1: 1, 2: -1, 6: 0}[event["phase"]]
                self.assertIn(down, (0, 1))
                if event["phase"] == 6 and events[i - 1]["phase"] == 1:
                    # SimulatorKit rejects a move with no delay after touch down.
                    self.assertGreater(event["wait"], 0)
            self.assertEqual(down, 0)


if __name__ == "__main__":
    unittest.main()
