/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 * Speed and acceleration of the finger cursor. A mouse or trackpad follows iPadOS's own settings.
 */

#pragma once

#include "GHOST_IOSInputTuning.hh"

#include <algorithm>
#include <cmath>

struct GHOST_IOSPointerSettings {
  /** Multiplies every movement of the finger cursor. */
  double speed = 1.0;
  /** Off: the cursor always moves the same distance as the finger, times #speed. */
  bool acceleration = true;

  static constexpr double min_speed = 0.25;
  static constexpr double max_speed = 3.0;

  /** Saved settings can come from anywhere; a cursor that cannot move is hard to recover from. */
  static double validSpeed(const double speed)
  {
    return std::isfinite(speed) && speed > 0.0 ? std::clamp(speed, min_speed, max_speed) : 1.0;
  }
};

/** The stored settings, shared by every window. */
GHOST_IOSPointerSettings GHOST_IOSPointerSettings_get();
void GHOST_IOSPointerSettings_set(const GHOST_IOSPointerSettings &settings);

#ifdef __OBJC__
@class NSString;
@class UIView;
/** Posted on the main thread when the settings change. */
extern NSString *const GHOST_IOSPointerSettingsChanged;

/** Show the settings in a popover that points at \a source. */
void GHOST_IOSPointerSettings_present(UIView *source);
#endif
