/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 * Platform-neutral iPad trackpad pinch state.
 */

#pragma once

/**
 * Turns a trackpad pinch into magnify steps.
 *
 * A trackpad pinch has no touch locations, so the touchscreen's finger distance is unavailable.
 * UIKit only reports the pinch's scale since it began. Each step is the change since the last
 * scale, sized like the magnification steps that GHOST_SystemCocoa sends for a Mac trackpad.
 */
class GHOST_IOSTrackpadPinch {
 public:
  static constexpr double magnify_factor = 125.0;

  void begin(const double scale)
  {
    last_scale_ = scale;
  }

  double change(const double scale)
  {
    const double step = (scale - last_scale_) * magnify_factor;
    last_scale_ = scale;
    return step;
  }

 private:
  double last_scale_ = 1.0;
};
