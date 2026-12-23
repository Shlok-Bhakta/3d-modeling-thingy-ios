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
