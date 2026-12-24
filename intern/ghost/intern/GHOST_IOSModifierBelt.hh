/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 * Native on-screen Shift, Ctrl, Alt, Cmd, Esc and Return keys for touch and Apple Pencil, and the
 * switch between the finger cursor and touch mode.
 */

#pragma once

#include "GHOST_IOSModifierLatch.hh"

/**
 * Belt keys that press and release like their hardware keys. Touch and Pencil users need them to
 * confirm or cancel tools that wait for Return or Esc, such as the knife.
 */
enum class GHOST_IOSBeltKey { Escape, Return };

#ifdef __OBJC__

#import <CoreGraphics/CoreGraphics.h>
#import <Foundation/Foundation.h>

@class UIView;

/** Distance from the bottom edge that clears Blender's status bar. */
inline constexpr CGFloat GHOST_IOS_BELT_BOTTOM_INSET = 40.0f;

/** Receives touches on the belt's keys. Timestamps are `UITouch.timestamp` seconds. */
@protocol GHOSTIOSModifierBeltDelegate <NSObject>
- (void)modifierBeltKey:(GHOST_IOSModifier)modifier
                   down:(BOOL)down
              timestamp:(NSTimeInterval)timestamp;
- (void)modifierBeltKeyCancelled:(GHOST_IOSModifier)modifier;
/** Esc or Return went down or up. A cancelled touch still reports the release. */
- (void)modifierBeltActionKey:(GHOST_IOSBeltKey)key down:(BOOL)down;
/** The belt was hidden, for example because a hardware keyboard connected. */
- (void)modifierBeltDidHide;
/** The touch mode key was tapped. */
- (void)modifierBeltSetTouchMode:(BOOL)enabled;
@end

/**
 * Add the belt to \a input_view. It starts collapsed to a small handle in the corner the user
 * last chose. \a bottom_left_inset keeps that corner clear of other native buttons. The delegate
 * is not retained.
 */
NSObject *GHOST_IOSModifierBelt_create(UIView *input_view,
                                       id<GHOSTIOSModifierBeltDelegate> delegate,
                                       CGFloat bottom_left_inset);
void GHOST_IOSModifierBelt_destroy(NSObject *belt);
bool GHOST_IOSModifierBelt_containsView(NSObject *belt, UIView *view);
/** Show each key's state, indexed by #GHOST_IOSModifier. */
void GHOST_IOSModifierBelt_setModes(NSObject *belt,
                                    const GHOST_IOSModifierMode modes[GHOST_IOS_MODIFIER_COUNT]);
/**
 * Fade the belt while the app-drawn finger cursor is over it, so the target under the belt stays
 * visible. \a point is in \a input_view points.
 */
void GHOST_IOSModifierBelt_setCursor(NSObject *belt, CGPoint point, bool visible);

#endif
