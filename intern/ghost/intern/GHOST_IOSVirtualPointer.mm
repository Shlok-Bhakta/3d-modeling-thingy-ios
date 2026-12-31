/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/* GHOST's cross-platform C++ interfaces intentionally do not carry Objective-C
 * nullability qualifiers. UIKit makes Clang request them for every pointer. */
#pragma clang diagnostic ignored "-Wnullability-completeness"

#include "GHOST_IOSVirtualPointer.hh"

#include "GHOST_ContextIOS.hh"
#include "GHOST_IOSCursorView.hh"
#include "GHOST_IOSPointerSettings.hh"
#include "GHOST_IOSTouchMode.hh"
#include "GHOST_SystemIOS.hh"
#include "GHOST_WindowIOS.hh"

#include "GHOST_EventButton.hh"
#include "GHOST_EventCursor.hh"
#include "GHOST_Rect.hh"

#import <GameController/GameController.h>
#import <QuartzCore/QuartzCore.h>
#import <UIKit/UIKit.h>

#include <algorithm>
#include <cmath>
#include <map>

class GHOST_IOSVirtualPointer::Impl {
 public:
  explicit Impl(GHOST_SystemIOS *system) : system_(system)
  {
    state_.setTouchMode(GHOST_IOSTouchMode_enabled());
    state_.setSettings(GHOST_IOSPointerSettings_get());
    mice_ = [[NSMutableSet alloc] init];
    const std::weak_ptr<int> lifetime = callback_lifetime_;
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    mouse_connect_observer_ = [[center
        addObserverForName:GCMouseDidConnectNotification object:nil queue:NSOperationQueue.mainQueue
        usingBlock:^(NSNotification *note) {
          if (!lifetime.expired()) {
            connectMouse((GCMouse *)note.object);
          }
        }] retain];
    mouse_disconnect_observer_ = [[center
        addObserverForName:GCMouseDidDisconnectNotification object:nil
        queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *note) {
          if (lifetime.expired()) {
            return;
          }
          disconnectMouse((GCMouse *)note.object);
          syncMouseButtons();
          updatePointerLockPreference();
        }] retain];
    pointer_lock_observer_ = [[center
        addObserverForName:UIPointerLockStateDidChangeNotification object:nil
        queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *note) {
          if (lifetime.expired()) {
            return;
          }
          if (window_ != nullptr && note.object == window_->rootWindow.windowScene.pointerLockState) {
            /* Keep a held press across a motion-mode transition. UIKit owns normal
             * buttons, including native controls; GameController owns captured input. */
            if (usesRelativeMouse()) {
              syncMouseButtons();
            }
            else if (!usesHardwareMouse()) {
              updateHardwareButtons(0);
            }
            updateCursorLayer();
          }
        }] retain];
    touch_mode_observer_ = [[center
        addObserverForName:GHOST_IOSTouchModeChanged object:nil
        queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *) {
          if (!lifetime.expired()) {
            state_.setTouchMode(GHOST_IOSTouchMode_enabled());
            updateCursorLayer();
          }
        }] retain];
    settings_observer_ = [[center
        addObserverForName:GHOST_IOSPointerSettingsChanged object:nil
        queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *) {
          if (!lifetime.expired()) {
            state_.setSettings(GHOST_IOSPointerSettings_get());
          }
        }] retain];
    for (GCMouse *mouse in GCMouse.mice) {
      connectMouse(mouse);
    }
  }

  ~Impl()
  {
    callback_lifetime_.reset();
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    for (id observer in @[mouse_connect_observer_, mouse_disconnect_observer_, pointer_lock_observer_,
                          touch_mode_observer_, settings_observer_]) {
      [center removeObserver:observer];
      [observer release];
    }
    for (GCMouse *mouse in mice_.allObjects) {
      disconnectMouse(mouse);
    }
    [mice_ release];
    detachWindow(window_);
  }

  bool usesHardwareMouse() const
  {
    return window_ != nullptr && mice_.count != 0 && window_->rootWindow.isKeyWindow &&
           window_->rootWindow.windowScene.activationState == UISceneActivationStateForegroundActive &&
           !window_->getUITextField().isFirstResponder &&
           window_->rootWindow.rootViewController.presentedViewController == nil;
  }

  bool wantsPointerLock() const
  {
    return usesHardwareMouse() && grab_mode_ != GHOST_kGrabDisable;
  }

  bool usesRelativeMouse() const
  {
    return usesHardwareMouse() && window_->rootWindow.windowScene.pointerLockState.isLocked;
  }

  void updatePointerLockPreference()
  {
    for (GCMouse *mouse in mice_) {
      updateMouseMotionHandler(mouse);
    }
    if (window_ != nullptr) {
      [window_->rootWindow.rootViewController setNeedsUpdateOfPrefersPointerLocked];
    }
  }

  void updateMouseMotionHandler(GCMouse *mouse)
  {
    /* Normal pointing is already delivered by UIKit with system acceleration.
     * Do not also queue high-rate raw motion on the UI thread and discard it. */
    if (window_ == nullptr || !window_->rootWindow.rootViewController.prefersPointerLocked) {
      mouse.mouseInput.mouseMovedHandler = nil;
      return;
    }
    const std::weak_ptr<int> lifetime = callback_lifetime_;
    mouse.mouseInput.mouseMovedHandler = ^(GCMouseInput *, float delta_x, float delta_y) {
      if (!lifetime.expired() && usesRelativeMouse()) {
        const double scale = window_->getWindowScaleFactor();
        state_.moveAbsolute(state_.x() + delta_x * scale,
                            state_.y() - delta_y * scale,
                            GHOST_IOSPointerSource::Hardware);
        sendCursorEvent(GHOST_TABLET_DATA_NONE);
      }
    };
  }

  void updateHardwareButtons(const unsigned int mask)
  {
    constexpr GHOST_TButton buttons[] = {
        GHOST_kButtonMaskLeft, GHOST_kButtonMaskRight, GHOST_kButtonMaskMiddle};
    for (int i = 0; i < 3; i++) {
      GHOST_IOSPointerButton state_button;
      stateButton(buttons[i], state_button);
      const bool down = (mask & (1u << i)) != 0;
      if (state_.setButton(state_button, down, GHOST_IOSPointerSource::Hardware)) {
        /* Use the visible cursor's position before the press, never a drag recognizer's
         * later location. This also establishes hover for gizmo hit testing. */
        state_.setSource(GHOST_IOSPointerSource::Hardware);
        sendCursorEvent(GHOST_TABLET_DATA_NONE);
        sendButtonEvent(buttons[i], down, GHOST_TABLET_DATA_NONE);
      }
    }
  }

  void syncMouseButtons()
  {
    unsigned int mask = 0;
    if (usesRelativeMouse()) {
      for (GCMouse *mouse in mice_) {
        GCMouseInput *input = mouse.mouseInput;
        mask |= input.leftButton.isPressed ? 1u : 0u;
        mask |= input.rightButton.isPressed ? 2u : 0u;
        mask |= input.middleButton.isPressed ? 4u : 0u;
      }
    }
    updateHardwareButtons(mask);
  }

  void connectMouse(GCMouse *mouse)
  {
    if (mouse.mouseInput == nil || [mice_ containsObject:mouse]) {
      return;
    }
    [mice_ addObject:mouse];
    mouse.handlerQueue = dispatch_get_main_queue();
    GCMouseInput *input = mouse.mouseInput;
    const std::weak_ptr<int> lifetime = callback_lifetime_;
    auto button_changed = ^(GCControllerButtonInput *, float, BOOL) {
      if (!lifetime.expired() && usesRelativeMouse()) {
        syncMouseButtons();
      }
    };
    input.leftButton.pressedChangedHandler = button_changed;
    input.rightButton.pressedChangedHandler = button_changed;
    input.middleButton.pressedChangedHandler = button_changed;
    /* UIKit owns scrolling in both motion modes. It distinguishes a discrete wheel
     * from a continuous trackpad and includes the modifiers for that scroll event. */
    updatePointerLockPreference();
  }

  void disconnectMouse(GCMouse *mouse)
  {
    GCMouseInput *input = mouse.mouseInput;
    input.mouseMovedHandler = nil;
    input.leftButton.pressedChangedHandler = nil;
    input.rightButton.pressedChangedHandler = nil;
    input.middleButton.pressedChangedHandler = nil;
    input.scroll.valueChangedHandler = nil;
    [mice_ removeObject:mouse];
  }

  void attachWindow(GHOST_WindowIOS *window)
  {
    if (window_ == window && cursor_view_ != nullptr) {
      state_.setBlenderVisibility(window_->getCursorVisibility());
      grab_mode_ = window_->getCursorGrabMode();
      updateCursorLayer();
      return;
    }

    detachWindow(window_);
    window_ = window;
    if (window_ == nullptr) {
      return;
    }

    const CGSize native_size = window_->getNativeWindowSize();
    state_.initialize(native_size.width, native_size.height, window_->getWindowScaleFactor());
    state_.setBlenderVisibility(window_->getCursorVisibility());
    grab_mode_ = window_->getCursorGrabMode();

    cursor_view_ = std::make_unique<GHOST_IOSCursorView>(window_->getView());
    showCursor();
    updatePointerLockPreference();
    updateCursorLayer();
  }

  void detachWindow(GHOST_WindowIOS *window)
  {
    if (window == nullptr || window != window_) {
      return;
    }

    cursor_view_.reset();
    window_ = nullptr;
  }

  /** Each window keeps its own cursor, because Blender only reports changes. */
  void setCursor(GHOST_WindowIOS *window,
                 const GHOST_IOSCursorShape shape,
                 const GHOST_IOSCursorBitmap &bitmap)
  {
    cursors_[window] = {shape, bitmap};
    if (window == window_) {
      showCursor();
      updateCursorLayer();
    }
  }

  void showCursor()
  {
    if (cursor_view_ != nullptr) {
      const Cursor &cursor = cursors_[window_];
      cursor_view_->setShape(cursor.shape, cursor.bitmap);
    }
  }

  /**
   * Check whether the content behind the app-drawn cursor is light or dark. The system pointer
   * does this itself. Reading pixels back costs a little GPU time, so do it at most once per
   * \a interval, plus once after the last change.
   */
  /** The cursor's surroundings, so a small white icon on a dark header doesn't make it dark. */
  static constexpr double backdrop_points = 24.0;

  void sampleBackdrop(const double interval)
  {
    if (window_ == nullptr || cursor_view_ == nullptr || !cursor_view_->drawn() ||
        sample_pending_)
    {
      return;
    }
    sample_pending_ = true;
    const double delay = std::max(0.0, last_sample_time_ + interval - CACurrentMediaTime());
    const std::weak_ptr<int> lifetime = callback_lifetime_;
    dispatch_after(
        dispatch_time(DISPATCH_TIME_NOW, int64_t(delay * NSEC_PER_SEC)),
        dispatch_get_main_queue(),
        ^{
          if (lifetime.expired()) {
            return;
          }
          sample_pending_ = false;
          last_sample_time_ = CACurrentMediaTime();
          /* iOS stops apps that use the GPU in the background. */
          if (window_ == nullptr || cursor_view_ == nullptr || !cursor_view_->drawn() ||
              UIApplication.sharedApplication.applicationState != UIApplicationStateActive)
          {
            return;
          }
          GHOST_WindowIOS *sampled_window = window_;
          static_cast<GHOST_ContextIOS *>(window_->getContext())
              ->samplePresentedLuminance(
                  state_.x(),
                  state_.y(),
                  backdrop_points * window_->getWindowScaleFactor(),
                  ^(const float luminance) {
                    if (!lifetime.expired() && window_ == sampled_window &&
                        cursor_view_ != nullptr)
                    {
                      cursor_view_->setBackdrop(luminance);
                    }
                  });
        });
  }

  void sendCursorEvent(const GHOST_TabletData &tablet)
  {
    if (window_ == nullptr) {
      return;
    }
    int32_t x = int32_t(std::lround(state_.x()));
    int32_t y = int32_t(std::lround(state_.y()));
    constrainCursorForEvent(x, y);
    system_->pushEvent(std::make_unique<GHOST_EventCursor>(
        system_->getMilliSeconds(), GHOST_kEventCursorMove, window_, x, y, tablet));
    updateCursorLayer();
  }

  void constrainCursorForEvent(int32_t &event_x, int32_t &event_y)
  {
    GHOST_Rect bounds;
    if (grab_mode_ == GHOST_kGrabWrap || grab_mode_ == GHOST_kGrabHide) {
      if (window_->getCursorGrabBounds(bounds) == GHOST_kSuccess) {
        int32_t left;
        int32_t top;
        int32_t right;
        int32_t bottom;
        window_->screenToClient(bounds.l_, bounds.t_, left, top);
        window_->screenToClient(bounds.r_, bounds.b_, right, bottom);
        bounds.set(left, top, right, bottom);
      }
      else {
        window_->getClientBounds(bounds);
      }

      const double margin = grab_mode_ == GHOST_kGrabHide ?
                                double(bounds.getWidth()) / 10.0 :
                                2.0;
      const GHOST_TAxisFlag axis = window_->getCursorGrabAxis();
      const GHOST_IOSPointerWrapOffset offset = state_.wrapToBounds(bounds.l_,
                                                                    bounds.t_,
                                                                    bounds.r_,
                                                                    bounds.b_,
                                                                    margin,
                                                                    axis & GHOST_kAxisX,
                                                                    axis & GHOST_kAxisY);
      /* UIKit has no hardware cursor to constrain the axes Blender did not request to wrap. */
      state_.clampToBounds(bounds.l_, bounds.t_, bounds.r_, bounds.b_);
      int32_t accumulated_x;
      int32_t accumulated_y;
      window_->getCursorGrabAccum(accumulated_x, accumulated_y);
      accumulated_x += int32_t(std::lround(offset.x));
      accumulated_y += int32_t(std::lround(offset.y));
      window_->setCursorGrabAccum(accumulated_x, accumulated_y);
      event_x = int32_t(std::lround(state_.x())) + accumulated_x;
      event_y = int32_t(std::lround(state_.y())) + accumulated_y;
      return;
    }

    /* Stop at the last pixel, so overshooting a menu at the edge still points at it. */
    window_->getClientBounds(bounds);
    state_.clampToBounds(bounds.l_, bounds.t_, bounds.r_ - 1, bounds.b_ - 1);
    event_x = int32_t(std::lround(state_.x()));
    event_y = int32_t(std::lround(state_.y()));
  }

  void sendButtonEvent(const GHOST_TButton button,
                       const bool down,
                       const GHOST_TabletData &tablet)
  {
    if (window_ == nullptr) {
      return;
    }
    if (down) {
      /* On-screen modifiers must reach Blender before the press they apply to. */
      window_->modifierBeltPointerButton(true);
    }
    system_->pushEvent(std::make_unique<GHOST_EventButton>(click_time_ms_ != 0 ?
                                                               click_time_ms_ :
                                                               system_->getMilliSeconds(),
                                                           down ? GHOST_kEventButtonDown :
                                                                  GHOST_kEventButtonUp,
                                                           window_,
                                                           button,
                                                           tablet));
    if (!down && !anyButtonDown()) {
      window_->modifierBeltPointerButton(false);
    }
  }

  bool anyButtonDown() const
  {
    return state_.buttonDown(GHOST_IOSPointerButton::Left) ||
           state_.buttonDown(GHOST_IOSPointerButton::Middle) ||
           state_.buttonDown(GHOST_IOSPointerButton::Right);
  }

  void updateCursorLayer()
  {
    if (cursor_view_ == nullptr || window_ == nullptr) {
      return;
    }

    const CGFloat scale = window_->getWindowScaleFactor();
    const CGPoint position = CGPointMake(state_.x() / scale, state_.y() / scale);
    /* The compositor moves the system pointer using iPad tracking and acceleration.
     * An app-rendered one would lag behind it when Blender is busy. */
    const bool system_pointer = state_.source() == GHOST_IOSPointerSource::Hardware &&
                                usesHardwareMouse() && !usesRelativeMouse();
    cursor_view_->update(
        position, state_.visible() && grab_mode_ != GHOST_kGrabHide, system_pointer);
    window_->modifierBeltCursorMoved(position.x, position.y, cursor_view_->drawn());
    sampleBackdrop(0.08);
  }

  static bool stateButton(const GHOST_TButton button, GHOST_IOSPointerButton &state_button)
  {
    switch (button) {
      case GHOST_kButtonMaskLeft:
        state_button = GHOST_IOSPointerButton::Left;
        return true;
      case GHOST_kButtonMaskMiddle:
        state_button = GHOST_IOSPointerButton::Middle;
        return true;
      case GHOST_kButtonMaskRight:
        state_button = GHOST_IOSPointerButton::Right;
        return true;
      default:
        return false;
    }
  }

  GHOST_SystemIOS *system_ = nullptr;
  GHOST_WindowIOS *window_ = nullptr;
  GHOST_IOSVirtualPointerState state_;
  /** Time for the button events of a click in progress, or 0 to use the current time. */
  uint64_t click_time_ms_ = 0;
  GHOST_TGrabCursorMode grab_mode_ = GHOST_kGrabDisable;
  struct Cursor {
    GHOST_IOSCursorShape shape = GHOST_IOSCursorShape::Arrow;
    GHOST_IOSCursorBitmap bitmap;
  };
  std::map<GHOST_WindowIOS *, Cursor> cursors_;
  std::unique_ptr<GHOST_IOSCursorView> cursor_view_;
  bool sample_pending_ = false;
  double last_sample_time_ = 0.0;
  NSMutableSet<GCMouse *> *mice_ = nil;
  id mouse_connect_observer_ = nil;
  id mouse_disconnect_observer_ = nil;
  id pointer_lock_observer_ = nil;
  id touch_mode_observer_ = nil;
  id settings_observer_ = nil;
  std::shared_ptr<int> callback_lifetime_ = std::make_shared<int>(0);
};

GHOST_IOSVirtualPointer::GHOST_IOSVirtualPointer(GHOST_SystemIOS *system)
    : impl_(std::make_unique<Impl>(system))
{
}

GHOST_IOSVirtualPointer::~GHOST_IOSVirtualPointer() = default;

void GHOST_IOSVirtualPointer::attachWindow(GHOST_WindowIOS *window)
{
  impl_->attachWindow(window);
}

void GHOST_IOSVirtualPointer::detachWindow(GHOST_WindowIOS *window)
{
  impl_->detachWindow(window);
  impl_->cursors_.erase(window);
}

bool GHOST_IOSVirtualPointer::setCursorShape(GHOST_WindowIOS *window,
                                             const GHOST_TStandardCursor cursor)
{
  GHOST_IOSCursorShape shape;
  if (!GHOST_IOSCursorShape_fromStandard(cursor, shape)) {
    return false;
  }
  impl_->setCursor(window, shape, GHOST_IOSCursorBitmap());
  return true;
}

void GHOST_IOSVirtualPointer::setCursorBitmap(GHOST_WindowIOS *window,
                                              const uint8_t *rgba,
                                              const int size[2],
                                              const int hot_spot[2])
{
  impl_->setCursor(
      window,
      GHOST_IOSCursorShape::Bitmap,
      GHOST_IOSCursorBitmap::fromRGBA(rgba, size, hot_spot, window->getWindowScaleFactor()));
}

void GHOST_IOSVirtualPointer::contentChanged(GHOST_WindowIOS *window)
{
  if (window == impl_->window_) {
    impl_->sampleBackdrop(0.25);
  }
}

void GHOST_IOSVirtualPointer::beginRelative(const double finger_x, const double finger_y)
{
  beginRelativeAtTime(finger_x, finger_y, CACurrentMediaTime());
}

void GHOST_IOSVirtualPointer::beginRelativeAtTime(const double finger_x,
                                                  const double finger_y,
                                                  const double timestamp_seconds)
{
  impl_->state_.beginRelative(finger_x, finger_y, timestamp_seconds);
  impl_->updateCursorLayer();
}

void GHOST_IOSVirtualPointer::beginRelativePan(const double initial_x,
                                               const double initial_y,
                                               const double initial_timestamp_seconds,
                                               const double finger_x,
                                               const double finger_y,
                                               const double timestamp_seconds)
{
  impl_->state_.beginRelativePan(
      initial_x, initial_y, initial_timestamp_seconds, finger_x, finger_y, timestamp_seconds);
  impl_->sendCursorEvent(GHOST_TABLET_DATA_NONE);
}

double GHOST_IOSVirtualPointer::relativeGain(const double distance,
                                             const double elapsed_seconds) const
{
  return impl_->state_.relativeGain(distance, elapsed_seconds);
}

void GHOST_IOSVirtualPointer::moveRelativeTo(const double finger_x,
                                             const double finger_y,
                                             const GHOST_TabletData &tablet)
{
  moveRelativeToAtTime(finger_x, finger_y, CACurrentMediaTime(), tablet);
}

void GHOST_IOSVirtualPointer::moveRelativeToAtTime(const double finger_x,
                                                   const double finger_y,
                                                   const double timestamp_seconds,
                                                   const GHOST_TabletData &tablet)
{
  impl_->state_.moveRelativeTo(finger_x, finger_y, timestamp_seconds);
  impl_->sendCursorEvent(tablet);
}

void GHOST_IOSVirtualPointer::endRelative()
{
  impl_->state_.endRelative();
}

void GHOST_IOSVirtualPointer::moveAbsolute(const double x,
                                           const double y,
                                           const GHOST_IOSPointerSource source,
                                           const GHOST_TabletData &tablet)
{
  const bool jump = source == GHOST_IOSPointerSource::Finger &&
                    (x != impl_->state_.x() || y != impl_->state_.y());
  impl_->state_.moveAbsolute(x, y, source);
  impl_->sendCursorEvent(tablet);
  if (jump) {
    impl_->system_->pointerJumped();
  }
}

void GHOST_IOSVirtualPointer::warp(const double x, const double y)
{
  impl_->state_.warp(x, y);
  impl_->sendCursorEvent(GHOST_TABLET_DATA_NONE);
}

void GHOST_IOSVirtualPointer::setSource(const GHOST_IOSPointerSource source)
{
  impl_->state_.setSource(source);
  impl_->updateCursorLayer();
}

bool GHOST_IOSVirtualPointer::touchMode() const
{
  return impl_->state_.touchMode();
}

void GHOST_IOSVirtualPointer::button(const GHOST_TButton button,
                                     const bool down,
                                     const GHOST_TabletData &tablet)
{
  GHOST_IOSPointerButton state_button;
  if (Impl::stateButton(button, state_button) && !impl_->state_.setButton(state_button, down)) {
    return;
  }
  impl_->sendButtonEvent(button, down, tablet);
}

void GHOST_IOSVirtualPointer::click(const GHOST_TButton button,
                                    const GHOST_TabletData &tablet)
{
  this->button(button, true, tablet);
  this->button(button, false, tablet);
}

void GHOST_IOSVirtualPointer::click(const GHOST_TButton button,
                                    const GHOST_TabletData &tablet,
                                    const uint64_t time_ms)
{
  impl_->click_time_ms_ = time_ms;
  this->click(button, tablet);
  impl_->click_time_ms_ = 0;
}

void GHOST_IOSVirtualPointer::clearButtons()
{
  for (GHOST_TButton button : {GHOST_kButtonMaskLeft, GHOST_kButtonMaskMiddle, GHOST_kButtonMaskRight}) {
    GHOST_IOSPointerButton state_button;
    Impl::stateButton(button, state_button);
    if (impl_->state_.buttonDown(state_button)) {
      impl_->sendButtonEvent(button, false, GHOST_TABLET_DATA_NONE);
    }
  }
  impl_->state_.clearButtons();
  if (impl_->window_ != nullptr) {
    impl_->window_->modifierBeltPointerButton(false);
  }
}

void GHOST_IOSVirtualPointer::hardwareButtons(const unsigned int mask)
{
  impl_->updateHardwareButtons(mask);
}

bool GHOST_IOSVirtualPointer::hasHardwareMouse() const
{
  return impl_->mice_.count != 0;
}

bool GHOST_IOSVirtualPointer::usesHardwareMouse() const
{
  return impl_->usesHardwareMouse();
}

bool GHOST_IOSVirtualPointer::usesRelativeMouse() const
{
  return impl_->usesRelativeMouse();
}

bool GHOST_IOSVirtualPointer::wantsPointerLock() const
{
  return impl_->wantsPointerLock();
}

void GHOST_IOSVirtualPointer::getButtons(GHOST_Buttons &buttons) const
{
  buttons.clear();
  buttons.set(GHOST_kButtonMaskLeft,
              impl_->state_.buttonDown(GHOST_IOSPointerButton::Left));
  buttons.set(GHOST_kButtonMaskMiddle,
              impl_->state_.buttonDown(GHOST_IOSPointerButton::Middle));
  buttons.set(GHOST_kButtonMaskRight,
              impl_->state_.buttonDown(GHOST_IOSPointerButton::Right));
}

void GHOST_IOSVirtualPointer::getClientPosition(double &x, double &y) const
{
  x = impl_->state_.x();
  y = impl_->state_.y();
}

GHOST_TSuccess GHOST_IOSVirtualPointer::getCursorPosition(int32_t &screen_x,
                                                          int32_t &screen_y) const
{
  if (impl_->window_ == nullptr) {
    return GHOST_kFailure;
  }
  impl_->window_->clientToScreen(int32_t(std::lround(impl_->state_.x())),
                                int32_t(std::lround(impl_->state_.y())),
                                screen_x,
                                screen_y);
  return GHOST_kSuccess;
}

void GHOST_IOSVirtualPointer::setBlenderVisibility(const bool visible)
{
  impl_->state_.setBlenderVisibility(visible);
  impl_->updateCursorLayer();
}

void GHOST_IOSVirtualPointer::setGrabMode(const GHOST_TGrabCursorMode mode)
{
  impl_->grab_mode_ = mode;
  impl_->updatePointerLockPreference();
  impl_->updateCursorLayer();
}
