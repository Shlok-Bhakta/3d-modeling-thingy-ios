/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 * Which iPadOS-style cursor stands for each of Blender's cursors, and where on it the action
 * happens. Blender already asks for the right cursor; this only decides how it looks on iOS.
 */

#pragma once

#include "GHOST_Types.hh"

#include <cstdint>

enum class GHOST_IOSCursorShape : uint8_t {
  Arrow,
  /* The arrow's tip stays the hot-spot, and an icon beside it names the tool. A picture of a
   * brush or scissors would leave people guessing which part of it acts. */
  ArrowKnife,
  ArrowBrush,
  ArrowEraser,
  TextBeam,
  Crosshair,
  Dot,
  LeftRight,
  UpDown,
  FourWay,
  PointLeft,
  PointRight,
  PointUp,
  PointDown,
  HandOpen,
  HandClosed,
  HandPoint,
  Eyedropper,
  ZoomIn,
  ZoomOut,
  Wait,
  Stop,
  /** Blender's own picture, for cursors iPadOS has no counterpart for. */
  Bitmap,
};

/**
 * \return false for cursors without an iPadOS-style shape. Blender then supplies its own picture.
 */
inline bool GHOST_IOSCursorShape_fromStandard(const GHOST_TStandardCursor cursor,
                                              GHOST_IOSCursorShape &r_shape)
{
  switch (cursor) {
    case GHOST_kStandardCursorDefault:
    case GHOST_kStandardCursorInfo:
    case GHOST_kStandardCursorHelp:
    case GHOST_kStandardCursorCopy:
    /* Blender's picture for "move" is the arrow too. */
    case GHOST_kStandardCursorMove:
      r_shape = GHOST_IOSCursorShape::Arrow;
      return true;
    case GHOST_kStandardCursorKnife:
    case GHOST_kStandardCursorBlade:
      r_shape = GHOST_IOSCursorShape::ArrowKnife;
      return true;
    case GHOST_kStandardCursorPencil:
      r_shape = GHOST_IOSCursorShape::ArrowBrush;
      return true;
    case GHOST_kStandardCursorEraser:
      r_shape = GHOST_IOSCursorShape::ArrowEraser;
      return true;
    case GHOST_kStandardCursorText:
      r_shape = GHOST_IOSCursorShape::TextBeam;
      return true;
    case GHOST_kStandardCursorCrosshair:
    case GHOST_kStandardCursorCrosshairA:
    case GHOST_kStandardCursorCrosshairC:
      r_shape = GHOST_IOSCursorShape::Crosshair;
      return true;
    case GHOST_kStandardCursorCrosshairB:
      r_shape = GHOST_IOSCursorShape::Dot;
      return true;
    case GHOST_kStandardCursorLeftRight:
    case GHOST_kStandardCursorEWScroll:
      r_shape = GHOST_IOSCursorShape::LeftRight;
      return true;
    case GHOST_kStandardCursorUpDown:
    case GHOST_kStandardCursorNSScroll:
      r_shape = GHOST_IOSCursorShape::UpDown;
      return true;
    case GHOST_kStandardCursorNSEWScroll:
      r_shape = GHOST_IOSCursorShape::FourWay;
      return true;
    case GHOST_kStandardCursorLeftArrow:
      r_shape = GHOST_IOSCursorShape::PointLeft;
      return true;
    case GHOST_kStandardCursorRightArrow:
      r_shape = GHOST_IOSCursorShape::PointRight;
      return true;
    case GHOST_kStandardCursorUpArrow:
      r_shape = GHOST_IOSCursorShape::PointUp;
      return true;
    case GHOST_kStandardCursorDownArrow:
      r_shape = GHOST_IOSCursorShape::PointDown;
      return true;
    case GHOST_kStandardCursorHandOpen:
      r_shape = GHOST_IOSCursorShape::HandOpen;
      return true;
    case GHOST_kStandardCursorHandClosed:
      r_shape = GHOST_IOSCursorShape::HandClosed;
      return true;
    case GHOST_kStandardCursorHandPoint:
      r_shape = GHOST_IOSCursorShape::HandPoint;
      return true;
    case GHOST_kStandardCursorEyedropper:
      r_shape = GHOST_IOSCursorShape::Eyedropper;
      return true;
    case GHOST_kStandardCursorZoomIn:
      r_shape = GHOST_IOSCursorShape::ZoomIn;
      return true;
    case GHOST_kStandardCursorZoomOut:
      r_shape = GHOST_IOSCursorShape::ZoomOut;
      return true;
    case GHOST_kStandardCursorWait:
      r_shape = GHOST_IOSCursorShape::Wait;
      return true;
    case GHOST_kStandardCursorStop:
    case GHOST_kStandardCursorDestroy:
      r_shape = GHOST_IOSCursorShape::Stop;
      return true;
    default:
      return false;
  }
}

/** A stable name, for tests and logs. */
inline const char *GHOST_IOSCursorShape_name(const GHOST_IOSCursorShape shape)
{
  switch (shape) {
    case GHOST_IOSCursorShape::Arrow:
      return "arrow";
    case GHOST_IOSCursorShape::ArrowKnife:
      return "arrow-knife";
    case GHOST_IOSCursorShape::ArrowBrush:
      return "arrow-brush";
    case GHOST_IOSCursorShape::ArrowEraser:
      return "arrow-eraser";
    case GHOST_IOSCursorShape::TextBeam:
      return "text-beam";
    case GHOST_IOSCursorShape::Crosshair:
      return "crosshair";
    case GHOST_IOSCursorShape::Dot:
      return "dot";
    case GHOST_IOSCursorShape::LeftRight:
      return "left-right";
    case GHOST_IOSCursorShape::UpDown:
      return "up-down";
    case GHOST_IOSCursorShape::FourWay:
      return "four-way";
    case GHOST_IOSCursorShape::PointLeft:
      return "point-left";
    case GHOST_IOSCursorShape::PointRight:
      return "point-right";
    case GHOST_IOSCursorShape::PointUp:
      return "point-up";
    case GHOST_IOSCursorShape::PointDown:
      return "point-down";
    case GHOST_IOSCursorShape::HandOpen:
      return "hand-open";
    case GHOST_IOSCursorShape::HandClosed:
      return "hand-closed";
    case GHOST_IOSCursorShape::HandPoint:
      return "hand-point";
    case GHOST_IOSCursorShape::Eyedropper:
      return "eyedropper";
    case GHOST_IOSCursorShape::ZoomIn:
      return "zoom-in";
    case GHOST_IOSCursorShape::ZoomOut:
      return "zoom-out";
    case GHOST_IOSCursorShape::Wait:
      return "wait";
    case GHOST_IOSCursorShape::Stop:
      return "stop";
    case GHOST_IOSCursorShape::Bitmap:
      return "bitmap";
  }
  return "";
}

/**
 * iPadOS shows a light pointer over dark content and a dark one over light content. Keep the
 * current choice around the middle, so the cursor doesn't flicker over a mid-gray viewport.
 */
inline bool GHOST_IOSCursorShape_wantsDark(const bool dark, const float backdrop_luminance)
{
  return backdrop_luminance > (dark ? 0.45f : 0.6f);
}
