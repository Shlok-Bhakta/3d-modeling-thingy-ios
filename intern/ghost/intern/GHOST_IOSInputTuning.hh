/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

/** Physical-input values expected to need tuning after testing on an iPad. */
namespace GHOST_IOSInputTuning {

/* The finger cursor follows the finger exactly around #pointer_unity_points_per_second. Slower
 * movement is reduced for precision, faster movement is multiplied to cross the screen. */
inline constexpr double pointer_precise_points_per_second = 15.0;
inline constexpr double pointer_unity_points_per_second = 120.0;
inline constexpr double pointer_acceleration_full_points_per_second = 1100.0;
inline constexpr double pointer_min_multiplier = 0.4;
inline constexpr double pointer_max_multiplier = 4.0;
/** Touch reports are uneven, so judge the speed over about this long. */
inline constexpr double pointer_velocity_smoothing_seconds = 0.03;
/** How far a finger moves before UIKit reports a pan. */
inline constexpr double pan_slop_points = 10.0;

inline constexpr double tap_drag_start_points = 4.0;
/** Must stay above Blender's own drag threshold, 3 points at the default interface scale. */
inline constexpr double drag_first_step_points = 6.0;

inline constexpr double two_finger_right_click_hold_seconds = 0.30;
inline constexpr double two_finger_right_click_slop_points = 14.0;

}  // namespace GHOST_IOSInputTuning
