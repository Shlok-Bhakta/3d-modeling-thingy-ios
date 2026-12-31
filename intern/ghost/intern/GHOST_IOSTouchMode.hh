/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 * Choice between the finger cursor (default) and touch mode, where a finger acts where it lands.
 */

#pragma once

#include <cmath>

/** The stored choice, shared by every window. */
bool GHOST_IOSTouchMode_enabled();
void GHOST_IOSTouchMode_setEnabled(bool enabled);

/** Whether there is a button at a place in the window, in pixels from its top left. */
using GHOST_IOSTouchModeButtonAt = bool (*)(double x, double y);

/**
 * Quick Setup asks for the choice, so new users don't know yet that a tap clicks at the cursor.
 * Until it closes, a tap on one of its buttons presses that button.
 * \param button_at: Finds the buttons, or null once Quick Setup has closed.
 */
void GHOST_IOSTouchMode_setSetup(GHOST_IOSTouchModeButtonAt button_at);
bool GHOST_IOSTouchMode_duringSetup();

/**
 * Whether a tap in cursor mode acts where it lands instead of at the cursor.
 * \param aimed: The user has moved the cursor since the last tap that did. Tapping beside the
 * buttons then clicks at the cursor, the way it works after setup.
 */
bool GHOST_IOSTouchMode_tapsDirectly(double x, double y, bool aimed);

#ifdef __OBJC__
@class NSString;
/** Posted on the main thread when the stored choice changes. */
extern NSString *const GHOST_IOSTouchModeChanged;
#endif

/**
 * A second tap never lands on the same pixel, and Blender only accepts a double-click that barely
 * moved. Reuse the first tap's position when the second one is close enough in time and distance.
 * Keep the distance well below the height of a button, so quick taps on two of them stay separate.
 */
class GHOST_IOSTouchTap {
 public:
  void snap(double &x, double &y, const double timestamp_seconds, const double input_scale)
  {
    const bool repeated = has_last_ && timestamp_seconds - time_ <= max_interval_seconds &&
                          std::hypot(x - x_, y - y_) <= max_distance_points * input_scale;
    if (repeated) {
      x = x_;
      y = y_;
    }
    x_ = x;
    y_ = y;
    time_ = timestamp_seconds;
    has_last_ = true;
  }

 private:
  static constexpr double max_interval_seconds = 0.35;
  static constexpr double max_distance_points = 12.0;

  double x_ = 0.0;
  double y_ = 0.0;
  double time_ = 0.0;
  bool has_last_ = false;
};
