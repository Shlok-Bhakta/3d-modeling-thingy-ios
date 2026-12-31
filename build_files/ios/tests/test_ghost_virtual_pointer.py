#!/usr/bin/env python3

from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest


REPOSITORY = Path(__file__).resolve().parents[3]
POINTER_HEADER = REPOSITORY / "intern" / "ghost" / "intern" / "GHOST_IOSVirtualPointer.hh"
POINTER_STATE_HEADER = (
    REPOSITORY / "intern" / "ghost" / "intern" / "GHOST_IOSVirtualPointerState.hh"
)
POINTER_SOURCE = REPOSITORY / "intern" / "ghost" / "intern" / "GHOST_IOSVirtualPointer.mm"
WINDOW_SOURCE = REPOSITORY / "intern" / "ghost" / "intern" / "GHOST_WindowIOS.mm"
CURSOR_SOURCE = REPOSITORY / "intern" / "ghost" / "intern" / "GHOST_IOSCursorView.mm"
SYSTEM_SOURCE = REPOSITORY / "intern" / "ghost" / "intern" / "GHOST_SystemIOS.mm"
GHOST_CMAKE = REPOSITORY / "build_files" / "ios" / "cmake" / "ghost_ios.cmake"
INPUT_TUNING = REPOSITORY / "intern" / "ghost" / "intern" / "GHOST_IOSInputTuning.hh"


def run_harness(test: unittest.TestCase, harness: str) -> None:
    """Compile and run a C++ program that asserts on the UIKit-free pointer headers."""
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "harness.cc"
        executable = Path(directory) / "harness"
        source.write_text(harness)
        compiled = subprocess.run(
            ["xcrun", "clang++", "-std=c++17", "-Wall", "-Werror",
             "-I", str(POINTER_STATE_HEADER.parent), "-I", str(POINTER_STATE_HEADER.parents[1]),
             "-I", str(REPOSITORY / "intern" / "guardedalloc"),
             str(source), "-o", str(executable)],
            capture_output=True, text=True)
        test.assertEqual(compiled.returncode, 0, compiled.stderr)
        result = subprocess.run([str(executable)], capture_output=True, text=True)
        test.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class GhostVirtualPointerStateTests(unittest.TestCase):
    def test_touch_release_does_not_release_a_held_hardware_button(self) -> None:
        harness = r'''
            #include "GHOST_IOSVirtualPointerState.hh"
            #include <cassert>
            int main() {
              GHOST_IOSVirtualPointerState state;
              state.setSource(GHOST_IOSPointerSource::Hardware);
              state.setButton(GHOST_IOSPointerButton::Left, true);
              state.setSource(GHOST_IOSPointerSource::Finger);
              state.setButton(GHOST_IOSPointerButton::Left, true);
              state.setButton(GHOST_IOSPointerButton::Left, false);
              assert(state.buttonDown(GHOST_IOSPointerButton::Left) &&
                     "touch release must preserve a mouse button still held on the device");
              state.setSource(GHOST_IOSPointerSource::Hardware);
              state.setButton(GHOST_IOSPointerButton::Left, false);
              assert(!state.buttonDown(GHOST_IOSPointerButton::Left));
              return 0;
            }
        '''
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'button_ownership.cc'
            executable = Path(directory) / 'button_ownership'
            source.write_text(harness)
            subprocess.run(['xcrun', 'clang++', '-std=c++17', '-I',
                            str(POINTER_STATE_HEADER.parent), str(source), '-o', str(executable)],
                           check=True, capture_output=True, text=True)
            result = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_pointer_state_supports_relative_absolute_and_warped_motion(self) -> None:
        harness = textwrap.dedent(
            r"""
            #include "GHOST_IOSVirtualPointerState.hh"

            #include <cassert>

            int main()
            {
              GHOST_IOSVirtualPointerState state;
              GHOST_IOSPointerSettings settings;
              settings.acceleration = false;
              state.setSettings(settings);
              state.initialize(200.0, 100.0, 2.0);
              assert(state.x() == 100.0);
              assert(state.y() == 50.0);

              state.beginRelative(900.0, 700.0, 0.0);
              state.moveRelativeTo(908.0, 697.0, 0.5);
              assert(state.x() == 108.0);
              assert(state.y() == 47.0);
              state.endRelative();

              /* Repositioning a finger must not move or click the Blender cursor. */
              state.beginRelative(5.0, 5.0, 1.0);
              assert(state.x() == 108.0);
              assert(state.y() == 47.0);
              assert(!state.buttonDown(GHOST_IOSPointerButton::Left));
              state.moveRelativeTo(3.0, 9.0, 1.5);
              assert(state.x() == 106.0);
              assert(state.y() == 51.0);
              state.endRelative();

              state.moveAbsolute(25.0, 30.0, GHOST_IOSPointerSource::Pencil);
              assert(state.x() == 25.0);
              assert(state.y() == 30.0);
              assert(!state.visible());

              state.setSource(GHOST_IOSPointerSource::Finger);
              assert(state.visible());
              assert(state.x() == 25.0);
              assert(state.y() == 30.0);

              state.warp(10.0, 12.0);
              state.beginRelative(999.0, 999.0, 2.0);
              state.moveRelativeTo(1002.0, 1005.0, 2.5);
              assert(state.x() == 13.0);
              assert(state.y() == 18.0);

              state.moveAbsolute(77.0, 44.0, GHOST_IOSPointerSource::Hardware);
              assert(state.x() == 77.0);
              assert(state.y() == 44.0);
              assert(state.visible());

              state.setButton(GHOST_IOSPointerButton::Left, true);
              assert(state.buttonDown(GHOST_IOSPointerButton::Left));
              state.setButton(GHOST_IOSPointerButton::Left, false);
              assert(!state.buttonDown(GHOST_IOSPointerButton::Left));

              state.setBlenderVisibility(false);
              assert(!state.visible());
              state.setBlenderVisibility(true);
              assert(state.visible());
              return 0;
            }
            """
        )

        with tempfile.TemporaryDirectory() as directory:
            temporary = Path(directory)
            source = temporary / "virtual_pointer_test.cc"
            executable = temporary / "virtual_pointer_test"
            source.write_text(harness)
            compile_result = subprocess.run(
                [
                    "xcrun",
                    "clang++",
                    "-std=c++17",
                    "-I",
                    str(POINTER_STATE_HEADER.parent),
                    str(source),
                    "-o",
                    str(executable),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
            subprocess.run([str(executable)], check=True)

    def test_touch_mode_follows_the_finger_and_double_taps_reuse_one_position(self) -> None:
        harness = r'''
            #include "GHOST_IOSTouchMode.hh"
            #include "GHOST_IOSVirtualPointerState.hh"
            #undef NDEBUG
            #include <cassert>
            int main() {
              GHOST_IOSVirtualPointerState state;
              state.initialize(2000.0, 1000.0, 2.0);
              state.setTouchMode(true);
              assert(!state.visible());
              /* A quick flick, which the finger cursor would accelerate. */
              state.moveAbsolute(100.0, 100.0, GHOST_IOSPointerSource::Finger);
              state.beginRelative(100.0, 100.0, 1.0);
              state.moveRelativeTo(400.0, 150.0, 1.01);
              assert(state.x() == 400.0 && state.y() == 150.0);
              /* A mouse still shows its arrow. */
              state.setSource(GHOST_IOSPointerSource::Hardware);
              assert(state.visible());
              state.setSource(GHOST_IOSPointerSource::Finger);
              state.setTouchMode(false);
              assert(state.visible());

              GHOST_IOSTouchTap tap;
              double x = 100.0, y = 100.0;
              tap.snap(x, y, 1.0, 2.0);
              assert(x == 100.0 && y == 100.0);
              x = 114.0, y = 90.0;
              tap.snap(x, y, 1.2, 2.0);
              assert(x == 100.0 && y == 100.0);
              x = 114.0, y = 90.0;
              tap.snap(x, y, 2.0, 2.0);
              assert(x == 114.0 && "a later tap is a new click");
              /* 15 points further: the next button. */
              x = 144.0;
              tap.snap(x, y, 2.1, 2.0);
              assert(x == 144.0 && "a tap elsewhere is a new click");
              return 0;
            }
        '''
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'touch_mode.cc'
            executable = Path(directory) / 'touch_mode'
            source.write_text(harness)
            subprocess.run(['xcrun', 'clang++', '-std=c++17', '-I',
                            str(POINTER_STATE_HEADER.parent), str(source), '-o', str(executable)],
                           check=True, capture_output=True, text=True)
            result = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_velocity_curve_slows_down_for_precision_and_is_bounded(self) -> None:
        run_harness(self, r"""
            #include "GHOST_IOSVirtualPointerState.hh"
            #undef NDEBUG
            #include <cassert>
            #include <cmath>
            namespace tuning = GHOST_IOSInputTuning;
            int main()
            {
              const auto gain = GHOST_IOSPointerAcceleration::multiplier;
              assert(gain(0.0) == tuning::pointer_min_multiplier);
              assert(gain(10.0) == tuning::pointer_min_multiplier);
              assert(tuning::pointer_min_multiplier < 1.0);
              assert(std::abs(gain(tuning::pointer_unity_points_per_second) - 1.0) < 1e-9);
              assert(gain(1e6) == tuning::pointer_max_multiplier);
              for (double speed = 0.0; speed < 2000.0; speed += 1.0) {
                assert(gain(speed + 1.0) >= gain(speed));
                assert(gain(speed + 1.0) - gain(speed) < 0.02 && "the gain must not jump");
              }

              /* One uneven touch report in a slow movement must not kick the cursor. */
              GHOST_IOSPointerAcceleration acceleration;
              acceleration.begin();
              for (int i = 0; i < 20; i++) {
                acceleration.step(0.4, 0.0, 1.0 / 120.0, 2.0);
              }
              const double kick = acceleration.step(10.0, 0.0, 1.0 / 120.0, 2.0);
              assert(kick < gain(10.0 / 2.0 * 120.0) * 0.8);
              /* Two reports with one timestamp have no speed of their own. */
              assert(std::isfinite(acceleration.step(1.0, 0.0, 0.0, 2.0)));

              GHOST_IOSVirtualPointerState state;
              state.initialize(2000.0, 1000.0, 2.0);
              state.beginRelative(100.0, 100.0, 1.0);
              state.moveRelativeTo(180.0, 100.0, 1.02);
              assert(state.x() > 1000.0 + 80.0);
              assert(state.x() <= 1000.0 + 80.0 * tuning::pointer_max_multiplier);
              return 0;
            }
        """)

    def test_settings_scale_the_finger_cursor_but_not_touch_mode(self) -> None:
        run_harness(self, r"""
            #include "GHOST_IOSVirtualPointerState.hh"
            #undef NDEBUG
            #include <cassert>
            #include <cmath>
            double travel(GHOST_IOSPointerSettings settings, bool touch, double distance, double time)
            {
              GHOST_IOSVirtualPointerState state;
              state.initialize(0.0, 0.0, 2.0);
              state.setSettings(settings);
              state.setTouchMode(touch);
              state.beginRelative(0.0, 0.0, 1.0);
              state.moveRelativeTo(distance, 0.0, 1.0 + time);
              return state.x();
            }
            int main()
            {
              GHOST_IOSPointerSettings off;
              off.acceleration = false;
              assert(travel(off, false, 300.0, 0.01) == 300.0 && "same distance as the finger");
              assert(travel(off, false, 2.0, 1.0) == 2.0);
              GHOST_IOSPointerSettings half = off;
              half.speed = 0.5;
              assert(travel(half, false, 300.0, 0.01) == 150.0);
              GHOST_IOSPointerSettings twice;
              twice.speed = 2.0;
              assert(std::abs(travel(twice, false, 50.0, 0.01) -
                              2.0 * travel(GHOST_IOSPointerSettings(), false, 50.0, 0.01)) < 1e-9);
              assert(travel(twice, true, 300.0, 0.01) == 300.0 && "touch mode follows the finger");

              /* Damaged settings must not leave a cursor that cannot move. */
              assert(GHOST_IOSPointerSettings::validSpeed(0.0) == 1.0);
              assert(GHOST_IOSPointerSettings::validSpeed(-3.0) == 1.0);
              assert(GHOST_IOSPointerSettings::validSpeed(NAN) == 1.0);
              assert(GHOST_IOSPointerSettings::validSpeed(100.0) ==
                     GHOST_IOSPointerSettings::max_speed);
              return 0;
            }
        """)

    def test_a_pan_starts_without_the_distance_uikit_held_back(self) -> None:
        run_harness(self, r"""
            #include "GHOST_IOSVirtualPointerState.hh"
            #undef NDEBUG
            #include <cassert>
            int main()
            {
              GHOST_IOSVirtualPointerState state;
              GHOST_IOSPointerSettings settings;
              settings.acceleration = false;
              state.setSettings(settings);
              state.initialize(2000.0, 1000.0, 2.0);
              const double x = state.x();
              /* 10 points at 2x: exactly the distance UIKit waits for. */
              state.beginRelativePan(100.0, 100.0, 1.0, 120.0, 100.0, 1.5);
              assert(state.x() == x);
              state.moveRelativeTo(124.0, 100.0, 1.6);
              assert(state.x() == x + 4.0);
              state.endRelative();
              /* A busy app gets a whole swipe as one report. Keep everything past the slop. */
              state.beginRelativePan(100.0, 100.0, 2.0, 500.0, 100.0, 2.1);
              assert(state.x() == x + 4.0 + 380.0);
              return 0;
            }
        """)

    def test_each_blender_cursor_has_an_unambiguous_shape(self) -> None:
        run_harness(self, r"""
            #include "GHOST_IOSCursorShape.hh"
            #undef NDEBUG
            #include <cassert>
            #include <cstring>
            GHOST_IOSCursorShape shape(GHOST_TStandardCursor cursor)
            {
              GHOST_IOSCursorShape result = GHOST_IOSCursorShape::Bitmap;
              assert(GHOST_IOSCursorShape_fromStandard(cursor, result));
              return result;
            }
            int main()
            {
              assert(shape(GHOST_kStandardCursorDefault) == GHOST_IOSCursorShape::Arrow);
              assert(shape(GHOST_kStandardCursorLeftRight) == GHOST_IOSCursorShape::LeftRight);
              assert(shape(GHOST_kStandardCursorUpDown) == GHOST_IOSCursorShape::UpDown);
              assert(shape(GHOST_kStandardCursorText) == GHOST_IOSCursorShape::TextBeam);
              /* The arrow tip is where these act. */
              assert(shape(GHOST_kStandardCursorKnife) == GHOST_IOSCursorShape::ArrowKnife);
              assert(shape(GHOST_kStandardCursorBlade) == GHOST_IOSCursorShape::ArrowKnife);
              assert(shape(GHOST_kStandardCursorPencil) == GHOST_IOSCursorShape::ArrowBrush);
              assert(shape(GHOST_kStandardCursorEraser) == GHOST_IOSCursorShape::ArrowEraser);
              /* Blender must supply these pictures itself. */
              GHOST_IOSCursorShape unused;
              for (GHOST_TStandardCursor cursor : {GHOST_kStandardCursorCustom,
                                                   GHOST_kStandardCursorSlip,
                                                   GHOST_kStandardCursorVerticalSplit,
                                                   GHOST_kStandardCursorLeftHandle})
              {
                assert(!GHOST_IOSCursorShape_fromStandard(cursor, unused));
              }
              for (int i = 0; i <= int(GHOST_IOSCursorShape::Bitmap); i++) {
                assert(strlen(GHOST_IOSCursorShape_name(GHOST_IOSCursorShape(i))) > 0);
              }
              /* Dark over light content, without flickering around the middle. */
              assert(GHOST_IOSCursorShape_wantsDark(false, 0.9f));
              assert(!GHOST_IOSCursorShape_wantsDark(true, 0.1f));
              assert(!GHOST_IOSCursorShape_wantsDark(false, 0.5f));
              assert(GHOST_IOSCursorShape_wantsDark(true, 0.5f));
              return 0;
            }
        """)

    def test_pointer_bounds_wrap_on_both_axes_and_accumulate_modal_wraps(self) -> None:
        harness = textwrap.dedent(
            r"""
            #include "GHOST_IOSVirtualPointerState.hh"

            #include <cassert>

            int main()
            {
              GHOST_IOSVirtualPointerState state;
              state.initialize(200.0, 100.0, 2.0);

              state.warp(205.0, -3.0);
              state.wrapToBounds(0.0, 0.0, 200.0, 100.0, 2.0, true, true);
              assert(state.x() == 9.0);
              assert(state.y() == 93.0);

              state.warp(205.0, 105.0);
              const GHOST_IOSPointerWrapOffset wrap =
                  state.wrapToBounds(0.0, 0.0, 200.0, 100.0, 2.0, true, false);
              state.clampToBounds(0.0, 0.0, 200.0, 100.0);
              assert(state.x() == 9.0);
              assert(state.y() == 100.0);
              assert(wrap.x == 196.0);
              assert(wrap.y == 0.0);

              /* More than one screen of relative travel must still wrap correctly. */
              state.warp(610.0, 50.0);
              const GHOST_IOSPointerWrapOffset repeated_wrap =
                  state.wrapToBounds(0.0, 0.0, 200.0, 100.0, 2.0, true, false);
              assert(state.x() == 22.0);
              assert(repeated_wrap.x == 588.0);
              return 0;
            }
            """
        )

        with tempfile.TemporaryDirectory() as directory:
            temporary = Path(directory)
            source = temporary / "virtual_pointer_bounds_test.cc"
            executable = temporary / "virtual_pointer_bounds_test"
            source.write_text(harness)
            compile_result = subprocess.run(
                [
                    "xcrun",
                    "clang++",
                    "-std=c++17",
                    "-I",
                    str(POINTER_STATE_HEADER.parent),
                    str(source),
                    "-o",
                    str(executable),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
            subprocess.run([str(executable)], check=True)


class GhostVirtualPointerIntegrationTests(unittest.TestCase):
    def test_ios_build_owns_the_pointer_shim(self) -> None:
        cmake = GHOST_CMAKE.read_text()
        self.assertIn("intern/GHOST_IOSInputTuning.hh", cmake)
        self.assertIn("intern/GHOST_IOSVirtualPointer.hh", cmake)
        self.assertIn("intern/GHOST_IOSVirtualPointer.mm", cmake)

    def test_finger_motion_is_relative_and_does_not_hold_a_button(self) -> None:
        source = WINDOW_SOURCE.read_text()
        handler = source[source.rindex("- (void)handlePan:"): source.rindex("- (void)handlePan2f:")]
        self.assertIn("moveRelativeTo", handler)
        self.assertIn("getScaledTouchPoint", handler)
        self.assertNotIn("LEFT_BUTTON_DOWN", handler)
        self.assertNotIn("LEFT_BUTTON_UP", handler)

    def test_finger_tap_clicks_without_repositioning_the_cursor(self) -> None:
        source = WINDOW_SOURCE.read_text()
        handler = source[source.rindex("- (void)handleTap:"): source.rindex("- (void)handleTripleTap:")]
        direct_branch = handler[handler.index("else {"):]
        self.assertRegex(handler, r"virtual_pointer->click\(\s*GHOST_kButtonMaskLeft")
        self.assertNotIn("getScaledTouchPoint", direct_branch)
        self.assertNotIn("moveAbsolute", direct_branch)

    def test_double_tap_hold_has_an_explicit_left_drag_lifetime(self) -> None:
        source = WINDOW_SOURCE.read_text()
        self.assertIn("double_tap_drag_gesture_recognizer.numberOfTapsRequired = 1;", source)
        handler = source[
            source.rindex("- (void)beginLeftDragFrom:"): source.rindex("- (void)handleTwoFingerHold:")
        ]
        self.assertIn("button(GHOST_kButtonMaskLeft, true", handler)
        self.assertIn("moveRelativeTo", handler)
        self.assertIn("button(GHOST_kButtonMaskLeft, false", handler)

    def test_two_finger_hold_is_right_drag_at_virtual_cursor(self) -> None:
        source = WINDOW_SOURCE.read_text()
        handler = source[
            source.rindex("- (void)handleTwoFingerHold:"): source.rindex("- (void)handleTap2F:")
        ]
        self.assertIn("button(GHOST_kButtonMaskRight, true", handler)
        self.assertIn("moveRelativeTo", handler)
        self.assertIn("button(GHOST_kButtonMaskRight, false", handler)

    def test_pencil_and_hardware_pointer_feed_the_same_cursor(self) -> None:
        source = WINDOW_SOURCE.read_text()
        self.assertIn("handlePencilDrag:", source)
        self.assertIn("GHOST_IOSPointerSource::Pencil", source)
        self.assertIn("GHOST_IOSPointerSource::Hardware", source)
        self.assertIn("moveAbsolute", source)

    def test_system_cursor_polling_and_warp_use_the_pointer_shim(self) -> None:
        source = SYSTEM_SOURCE.read_text()
        self.assertIn("virtual_pointer_->getCursorPosition", source)
        self.assertIn("virtual_pointer_->warp", source)
        self.assertIn("virtual_pointer_->getButtons", source)

    def test_finger_pan_uses_touch_timestamps_and_processes_the_first_delta(self) -> None:
        source = WINDOW_SOURCE.read_text()
        recognizer = source[
            source.index("@interface GHOSTUIPanGestureRecognizer"):
            source.index("@interface GHOSTUIPinchGestureRecognizer")
        ]
        handler = source[
            source.rindex("- (void)handlePan:"): source.rindex("- (void)handlePencilDrag:")
        ]
        self.assertIn("getInitialTouchTimestamp", recognizer)
        self.assertIn("getTouchTimestamp", recognizer)
        self.assertIn("moveRelativeToAtTime", handler)
        began = handler[handler.index("UIGestureRecognizerStateBegan"):
                        handler.index("UIGestureRecognizerStateChanged")]
        self.assertIn("getScaledInitialTouchPoint", began)
        self.assertIn("getScaledTouchPoint", began)
        self.assertIn("beginRelativePan", began)

    def test_relative_pointer_motion_is_constrained_or_wrapped_in_the_ios_shim(self) -> None:
        source = POINTER_SOURCE.read_text()
        constraint = source[
            source.index("void constrainCursorForEvent"):
            source.index("void sendButtonEvent")
        ]
        self.assertIn("grab_mode_ == GHOST_kGrabWrap", source)
        self.assertIn("grab_mode_ == GHOST_kGrabHide", source)
        self.assertIn("getCursorGrabBounds", source)
        self.assertIn("wrapToBounds", source)
        self.assertIn("clampToBounds", source)
        self.assertIn("setCursorGrabAccum", source)
        wrap_branch = constraint[:constraint.index("return;")]
        self.assertIn("clampToBounds", wrap_branch)

    def test_ordinary_pointer_motion_stops_at_the_window_edges(self) -> None:
        source = POINTER_SOURCE.read_text()
        constraint = source[
            source.index("void constrainCursorForEvent"):
            source.index("void sendButtonEvent")
        ]
        ordinary_branch = constraint[constraint.index("return;") + len("return;") :]
        self.assertIn("clampToBounds", ordinary_branch)
        self.assertNotIn("wrapToBounds", ordinary_branch)

    def test_virtual_pointer_advertises_real_cursor_warp_support(self) -> None:
        source = SYSTEM_SOURCE.read_text()
        capabilities = source[
            source.index("GHOST_TCapabilityFlag GHOST_SystemIOS::getCapabilities()"):
            source.index("#pragma mark Event handlers")
        ]
        self.assertIn("GHOST_kCapabilityCursorWarp", capabilities)

    def test_hidden_modal_grab_restores_the_virtual_cursor(self) -> None:
        source = WINDOW_SOURCE.read_text()
        grab = source[
            source.index("GHOST_TSuccess GHOST_WindowIOS::setWindowCursorGrab"):
            source.index("GHOST_TSuccess GHOST_WindowIOS::setWindowCursorShape")
        ]
        self.assertIn("cursor_grab_init_pos_", grab)
        self.assertIn("system_ios_->getCursorPosition", grab)
        self.assertIn("system_ios_->setCursorPosition", grab)
        self.assertIn("cursor_grab_ == GHOST_kGrabHide", grab)
        self.assertLess(
            grab.index("virtualPointer()->setGrabMode(mode)"),
            grab.index("system_ios_->setCursorPosition"),
        )

    def test_fingers_get_a_drawn_cursor_and_mice_the_system_pointer(self) -> None:
        source = CURSOR_SOURCE.read_text()
        self.assertIn("CAShapeLayer", source)
        self.assertIn("systemPointerStyle", source)
        self.assertIn("beamWithPreferredLength", source)
        self.assertIn("hiddenPointerStyle", source)
        # Drawing stays out of the input shim, and neither knows about Blender's editors.
        pointer = POINTER_SOURCE.read_text()
        self.assertNotIn("CAShapeLayer", pointer)
        self.assertNotIn("UIBezierPath", pointer)
        for text in (source, pointer):
            self.assertNotIn("node editor", text.lower())
            self.assertNotIn("space_node", text)

    def test_blender_cursor_requests_reach_the_pointer(self) -> None:
        source = WINDOW_SOURCE.read_text()
        shape = source[source.index("GHOST_WindowIOS::setWindowCursorShape("):
                       source.index("GHOST_WindowIOS::getDPIHint")]
        self.assertIn("virtualPointer()->setCursorShape(this, shape)", shape)
        self.assertIn("virtualPointer()->setCursorBitmap(this, bitmap, size, hot_spot)", shape)
        self.assertIn("GHOST_kCapabilityCursorRGBA", SYSTEM_SOURCE.read_text())


if __name__ == "__main__":
    unittest.main()
