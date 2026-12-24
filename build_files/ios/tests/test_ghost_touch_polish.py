#!/usr/bin/env python3

from pathlib import Path
import unittest


REPOSITORY = Path(__file__).resolve().parents[3]
WINDOW_SOURCE = REPOSITORY / "intern" / "ghost" / "intern" / "GHOST_WindowIOS.mm"


class GhostTouchPolishTests(unittest.TestCase):
    def test_one_finger_pan_only_moves_the_virtual_cursor(self) -> None:
        source = WINDOW_SOURCE.read_text()
        handler = source[
            source.rindex("- (void)handlePan:") : source.rindex("- (void)handlePencilDrag:")
        ]

        self.assertIn("virtual_pointer->moveRelative", handler)
        self.assertIn("getScaledInitialTouchPoint", handler)
        # Only touch mode presses a button; its drags are covered by
        # simulator_hardware_input.py --case touch-mode.
        self.assertEqual(handler.count("beginLeftDragFrom:"), 1)
        began, rest = handler.split("beginLeftDragFrom:")
        self.assertNotIn("virtual_pointer->button", began)
        self.assertIn("if (virtual_pointer->touchMode()) {", began)
        self.assertEqual(rest.count("virtual_pointer->button"), 1)
        self.assertIn("if (touch_drag_active) {", rest)

    def test_only_two_finger_pan_can_run_with_pinch(self) -> None:
        source = WINDOW_SOURCE.read_text()
        delegate = source[
            source.rindex("shouldRecognizeSimultaneouslyWithGestureRecognizer:") : source.rindex(
                "- (void)updateTabletDataFromTouch:"
            )
        ]

        self.assertIn("gestureRecognizer == pan2f_gesture_recognizer", delegate)
        self.assertNotIn("gestureRecognizer == pan_gesture_recognizer", delegate)

    def test_double_tap_hold_is_an_explicit_relative_left_drag(self) -> None:
        source = WINDOW_SOURCE.read_text()

        self.assertIn("double_tap_drag_gesture_recognizer.numberOfTapsRequired = 1;", source)
        self.assertIn(
            "[tap_gesture_recognizer requireGestureRecognizerToFail:double_tap_drag_gesture_recognizer];",
            source,
        )

        handler = source[
            source.rindex("- (void)beginLeftDragFrom:") : source.rindex("- (void)handleTwoFingerHold:")
        ]
        self.assertIn("[self beginLeftDragFrom:press_point", handler)
        self.assertIn("virtual_pointer->beginRelative", handler)
        self.assertIn("virtual_pointer->moveRelative", handler)
        self.assertIn("virtual_pointer->button(GHOST_kButtonMaskLeft, true)", handler)
        self.assertIn("virtual_pointer->button(GHOST_kButtonMaskLeft, false)", handler)

    def test_quick_tap_then_drag_does_not_turn_into_cursor_movement(self) -> None:
        # The behavior is covered by simulator_hardware_input.py --case touch-fast-drag.
        source = WINDOW_SOURCE.read_text()
        self.assertIn(
            "double_tap_drag_gesture_recognizer = [[GHOSTUITapDragGestureRecognizer alloc]", source
        )
        begin = source[source.index("- (BOOL)gestureRecognizerShouldBegin:") :]
        begin = begin[: begin.index("\n}\n")]
        self.assertIn("gestureRecognizer != pan_gesture_recognizer", begin)
        self.assertIn("![double_tap_drag_gesture_recognizer ownsTouch]", begin)

    def test_taps_are_timed_by_the_touch_and_not_by_the_handler(self) -> None:
        # The behavior is covered by the busy double tap in simulator_hardware_input.py
        # --case touch-mode.
        source = WINDOW_SOURCE.read_text()
        handler = source[source.rindex("- (void)handleTap:") : source.rindex("- (void)handleTripleTap:")]
        self.assertIn("touch_tap.snap(x, y, [sender getTouchTimestamp]", handler)
        self.assertIn("uint64_t([sender getTouchTimestamp] * 1000.0)", handler)
        self.assertNotIn("CACurrentMediaTime", handler)

    def test_double_tap_drag_recognizer_is_direct_touch_only_and_released(self) -> None:
        source = WINDOW_SOURCE.read_text()

        self.assertIn("double_tap_drag_gesture_recognizer.allowedTouchTypes = @[@(UITouchTypeDirect)];", source)
        self.assertIn(
            "[self releaseGestureRecognizer:double_tap_drag_gesture_recognizer fromView:input_view];",
            source,
        )


if __name__ == "__main__":
    unittest.main()
