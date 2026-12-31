/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 * Draws the app's cursor in the style of the iPadOS pointer, and styles the real system pointer
 * of a mouse or trackpad to match.
 *
 * iPadOS only shows its pointer while a pointing device is connected, so the finger cursor has to
 * be drawn here. Everything is main-thread only.
 */

#pragma once

#include "GHOST_IOSCursorShape.hh"

#include <memory>

#import <CoreGraphics/CoreGraphics.h>

@class UIView;

/** A cursor picture supplied by Blender. Sizes are in points. */
struct GHOST_IOSCursorBitmap {
  std::shared_ptr<CGImage> image;
  CGSize size = CGSizeZero;
  CGPoint hot_spot = CGPointZero;

  /** Copy \a rgba, 8 bits per channel with straight alpha and the first row at the top. */
  static GHOST_IOSCursorBitmap fromRGBA(const uint8_t *rgba,
                                        const int size[2],
                                        const int hot_spot[2],
                                        double scale);
};

class GHOST_IOSCursorView {
 public:
  explicit GHOST_IOSCursorView(UIView *view);
  ~GHOST_IOSCursorView();
  GHOST_IOSCursorView(const GHOST_IOSCursorView &) = delete;
  GHOST_IOSCursorView &operator=(const GHOST_IOSCursorView &) = delete;

  void setShape(GHOST_IOSCursorShape shape, const GHOST_IOSCursorBitmap &bitmap);

  /**
   * \param position: The hot-spot in view points.
   * \param visible: Whether Blender wants a cursor at all.
   * \param system_pointer: A mouse or trackpad drives the cursor, and iPadOS can show a pointer.
   */
  void update(CGPoint position, bool visible, bool system_pointer);

  /** Whether the app draws the cursor itself right now. */
  bool drawn() const;

  bool dark() const;
  /** \param backdrop_luminance: Brightness behind the cursor, 0 to 1. */
  void setBackdrop(float backdrop_luminance);

 private:
  class Impl;
  std::unique_ptr<Impl> impl_;
};
