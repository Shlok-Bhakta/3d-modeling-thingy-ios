/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "GHOST_IOSInputTuning.hh"
#include "GHOST_IOSPointerSettings.hh"

#include <algorithm>
#include <cmath>
#include <cstdint>

enum class GHOST_IOSPointerSource : uint8_t {
  Finger,
  Pencil,
  Hardware,
};

enum class GHOST_IOSPointerButton : uint8_t {
  Left,
  Middle,
  Right,
};

struct GHOST_IOSPointerWrapOffset {
  double x = 0.0;
  double y = 0.0;
};

/** Pure acceleration math, kept independent of UIKit so it can be tested directly. */
class GHOST_IOSPointerAcceleration {
 public:
  /** \return How far the cursor moves for each point the finger moves at this speed. */
  static double multiplier(const double points_per_second)
  {
    namespace tuning = GHOST_IOSInputTuning;
    if (points_per_second < tuning::pointer_unity_points_per_second) {
      const double factor = smoothstep(tuning::pointer_precise_points_per_second,
                                       tuning::pointer_unity_points_per_second,
                                       points_per_second);
      return tuning::pointer_min_multiplier + (1.0 - tuning::pointer_min_multiplier) * factor;
    }
    const double factor = smoothstep(tuning::pointer_unity_points_per_second,
                                     tuning::pointer_acceleration_full_points_per_second,
                                     points_per_second);
    return 1.0 + (tuning::pointer_max_multiplier - 1.0) * factor;
  }

  /** Reset at the start of a movement. */
  void begin()
  {
    has_velocity_ = false;
  }

  /** Add a movement and return its multiplier. */
  double step(const double delta_x,
              const double delta_y,
              const double elapsed_seconds,
              const double input_scale)
  {
    if (elapsed_seconds > 0.0 && input_scale > 0.0) {
      const double velocity = std::hypot(delta_x, delta_y) / input_scale / elapsed_seconds;
      const double weight = has_velocity_ ?
                                1.0 -
                                    std::exp(
                                        -elapsed_seconds /
                                        GHOST_IOSInputTuning::pointer_velocity_smoothing_seconds) :
                                1.0;
      velocity_ += (velocity - velocity_) * weight;
      has_velocity_ = true;
    }
    return multiplier(has_velocity_ ? velocity_ : 0.0);
  }

 private:
  static double smoothstep(const double low, const double high, const double value)
  {
    const double factor = std::clamp((value - low) / (high - low), 0.0, 1.0);
    return factor * factor * (3.0 - 2.0 * factor);
  }

  double velocity_ = 0.0;
  bool has_velocity_ = false;
};

/** Platform-neutral state for the iOS virtual pointer. */
class GHOST_IOSVirtualPointerState {
 public:
  void initialize(const double width, const double height, const double input_scale)
  {
    input_scale_ = input_scale > 0.0 ? input_scale : 1.0;
    if (!initialized_) {
      x_ = width * 0.5;
      y_ = height * 0.5;
      initialized_ = true;
    }
  }

  void beginRelative(const double finger_x, const double finger_y, const double timestamp_seconds)
  {
    finger_x_ = finger_x;
    finger_y_ = finger_y;
    last_relative_time_seconds_ = timestamp_seconds;
    relative_active_ = true;
    acceleration_.begin();
    source_ = GHOST_IOSPointerSource::Finger;
  }

  /**
   * Begin a movement that UIKit reports late, once the finger has left a small circle around where
   * it landed. Start at the edge of that circle, or the cursor would first jump by its radius. The
   * rest of the distance counts: a busy app can receive a whole swipe as its first report.
   */
  void beginRelativePan(const double initial_x,
                        const double initial_y,
                        const double initial_timestamp_seconds,
                        const double finger_x,
                        const double finger_y,
                        const double timestamp_seconds)
  {
    const double distance = std::hypot(finger_x - initial_x, finger_y - initial_y);
    const double slop = GHOST_IOSInputTuning::pan_slop_points * input_scale_;
    const double factor = distance > slop ? slop / distance : 1.0;
    beginRelative(initial_x + (finger_x - initial_x) * factor,
                  initial_y + (finger_y - initial_y) * factor,
                  initial_timestamp_seconds +
                      (timestamp_seconds - initial_timestamp_seconds) * factor);
    moveRelativeTo(finger_x, finger_y, timestamp_seconds);
  }

  void moveRelativeTo(const double finger_x, const double finger_y, const double timestamp_seconds)
  {
    if (!relative_active_) {
      beginRelative(finger_x, finger_y, timestamp_seconds);
      return;
    }
    const double delta_x = finger_x - finger_x_;
    const double delta_y = finger_y - finger_y_;
    /* In touch mode the pointer stays under the finger. */
    double multiplier = 1.0;
    if (!touch_mode_) {
      multiplier = settings_.speed;
      if (settings_.acceleration) {
        multiplier *= acceleration_.step(
            delta_x, delta_y, timestamp_seconds - last_relative_time_seconds_, input_scale_);
      }
    }
    x_ += delta_x * multiplier;
    y_ += delta_y * multiplier;
    finger_x_ = finger_x;
    finger_y_ = finger_y;
    last_relative_time_seconds_ = timestamp_seconds;
    initialized_ = true;
    source_ = GHOST_IOSPointerSource::Finger;
  }

  /** The gain for a movement of \a distance pixels that starts now. */
  double relativeGain(const double distance, const double elapsed_seconds) const
  {
    if (touch_mode_) {
      return 1.0;
    }
    GHOST_IOSPointerAcceleration acceleration;
    return settings_.speed * (settings_.acceleration ?
                                  acceleration.step(distance, 0.0, elapsed_seconds, input_scale_) :
                                  1.0);
  }

  void endRelative()
  {
    relative_active_ = false;
  }

  void moveAbsolute(const double x, const double y, const GHOST_IOSPointerSource source)
  {
    x_ = x;
    y_ = y;
    initialized_ = true;
    source_ = source;
    relative_active_ = false;
  }

  void warp(const double x, const double y)
  {
    x_ = x;
    y_ = y;
    initialized_ = true;
  }

  void clampToBounds(const double left,
                     const double top,
                     const double right,
                     const double bottom)
  {
    if (right < left || bottom < top) {
      return;
    }
    x_ = std::clamp(x_, left, right);
    y_ = std::clamp(y_, top, bottom);
  }

  GHOST_IOSPointerWrapOffset wrapToBounds(const double left,
                                          const double top,
                                          const double right,
                                          const double bottom,
                                          const double margin,
                                          const bool wrap_x,
                                          const bool wrap_y)
  {
    GHOST_IOSPointerWrapOffset offset;
    const double width = right - left;
    const double height = bottom - top;
    const double horizontal_span = width - margin * 2.0;
    const double vertical_span = height - margin * 2.0;
    const double old_x = x_;
    const double old_y = y_;

    if (wrap_x && horizontal_span > 0.0) {
      while (x_ - margin < left) {
        x_ += horizontal_span;
      }
      while (x_ + margin > right) {
        x_ -= horizontal_span;
      }
    }
    if (wrap_y && vertical_span > 0.0) {
      while (y_ - margin < top) {
        y_ += vertical_span;
      }
      while (y_ + margin > bottom) {
        y_ -= vertical_span;
      }
    }

    offset.x = old_x - x_;
    offset.y = old_y - y_;
    return offset;
  }

  void setSource(const GHOST_IOSPointerSource source)
  {
    source_ = source;
  }

  GHOST_IOSPointerSource source() const
  {
    return source_;
  }

  bool setButton(const GHOST_IOSPointerButton button, const bool down)
  {
    return setButton(button, down, source_);
  }

  bool setButton(const GHOST_IOSPointerButton button,
                 const bool down,
                 const GHOST_IOSPointerSource source)
  {
    const bool was_down = buttonDown(button);
    buttons_[static_cast<uint8_t>(source)][static_cast<uint8_t>(button)] = down;
    return was_down != buttonDown(button);
  }

  bool buttonDown(const GHOST_IOSPointerButton button) const
  {
    for (const auto &source_buttons : buttons_) {
      if (source_buttons[static_cast<uint8_t>(button)]) {
        return true;
      }
    }
    return false;
  }

  void clearButtons()
  {
    for (auto &source_buttons : buttons_) {
      for (bool &button : source_buttons) {
        button = false;
      }
    }
  }

  void setBlenderVisibility(const bool visible)
  {
    blender_visible_ = visible;
  }

  void setSettings(const GHOST_IOSPointerSettings &settings)
  {
    settings_ = settings;
  }

  /** Fingers point directly, like the Pencil: no arrow and no acceleration. */
  void setTouchMode(const bool enabled)
  {
    touch_mode_ = enabled;
  }

  bool touchMode() const
  {
    return touch_mode_;
  }

  bool visible() const
  {
    return blender_visible_ && source_ != GHOST_IOSPointerSource::Pencil &&
           !(touch_mode_ && source_ == GHOST_IOSPointerSource::Finger);
  }

  double x() const
  {
    return x_;
  }

  double y() const
  {
    return y_;
  }

 private:
  double x_ = 0.0;
  double y_ = 0.0;
  double finger_x_ = 0.0;
  double finger_y_ = 0.0;
  double last_relative_time_seconds_ = 0.0;
  double input_scale_ = 1.0;
  bool buttons_[3][3] = {};
  bool initialized_ = false;
  bool relative_active_ = false;
  bool blender_visible_ = true;
  bool touch_mode_ = false;
  GHOST_IOSPointerAcceleration acceleration_;
  GHOST_IOSPointerSettings settings_;
  GHOST_IOSPointerSource source_ = GHOST_IOSPointerSource::Finger;
};
