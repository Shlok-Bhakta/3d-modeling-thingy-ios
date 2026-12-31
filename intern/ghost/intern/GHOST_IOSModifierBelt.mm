/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 * Native on-screen Shift, Ctrl, Alt, Cmd, Esc and Return keys for touch and Apple Pencil, the
 * switch between the finger cursor and touch mode, and a link to the user guide.
 *
 * The belt is a small handle that can be dragged to any corner of the screen. Tapping it shows
 * the keys. Each modifier key can be held like a hardware key, tapped to apply to the next click,
 * or double tapped to stay on. The key logic lives in #GHOST_IOSModifierLatch; this file is only
 * the view. Esc and Return press and release like their hardware keys.
 */

#import <GameController/GameController.h>
#import <UIKit/UIKit.h>
#import <os/log.h>

#include "GHOST_IOSModifierBelt.hh"
#include "GHOST_IOSPointerSettings.hh"
#include "GHOST_IOSTouchMode.hh"

#include <cstdlib>
#include <cstring>

/** Corners, stored in user defaults. */
enum {
  GHOST_IOS_BELT_TOP_LEFT = 0,
  GHOST_IOS_BELT_TOP_RIGHT = 1,
  GHOST_IOS_BELT_BOTTOM_LEFT = 2,
  GHOST_IOS_BELT_BOTTOM_RIGHT = 3,
};

static NSString *const GHOST_IOSModifierBeltCorner = @"GHOST_IOSModifierBeltCorner";

static constexpr CGFloat belt_height = 52.0f;
static constexpr CGFloat belt_padding = 4.0f;
static constexpr CGFloat handle_size = 44.0f;
static constexpr CGFloat key_width = 58.0f;
static constexpr CGFloat edge_inset = 12.0f;
/** Opacity while the app's finger cursor is over the belt. */
static constexpr CGFloat cursor_over_alpha = 0.3f;

struct GHOST_IOSModifierKeyInfo {
  GHOST_IOSModifier modifier;
  NSString *symbol;
  NSString *title;
  NSString *identifier;
};

static const GHOST_IOSModifierKeyInfo GHOST_IOS_MODIFIER_KEYS[GHOST_IOS_MODIFIER_COUNT] = {
    {GHOST_IOSModifier::Shift, @"shift", @"Shift", @"blender_modifier_shift"},
    {GHOST_IOSModifier::Control, @"control", @"Ctrl", @"blender_modifier_control"},
    {GHOST_IOSModifier::Alt, @"option", @"Alt", @"blender_modifier_alt"},
    {GHOST_IOSModifier::Command, @"command", @"Cmd", @"blender_modifier_command"},
};

struct GHOST_IOSBeltActionKeyInfo {
  GHOST_IOSBeltKey key;
  NSString *symbol;
  NSString *title;
  NSString *identifier;
  NSString *hint;
};

static const GHOST_IOSBeltActionKeyInfo GHOST_IOS_ACTION_KEYS[] = {
    {GHOST_IOSBeltKey::Escape, @"escape", @"Esc", @"blender_key_escape",
     @"Cancels the current tool"},
    {GHOST_IOSBeltKey::Return, @"return", @"Return", @"blender_key_return",
     @"Confirms the current tool"},
};

static os_log_t GHOST_IOSModifierBeltLog()
{
  static os_log_t log = os_log_create("org.blender.ios", "modifier-belt");
  return log;
}

static NSString *GHOST_IOSModifierModeName(const GHOST_IOSModifierMode mode)
{
  switch (mode) {
    case GHOST_IOSModifierMode::Held:
      return @"held";
    case GHOST_IOSModifierMode::Latched:
      return @"latched";
    case GHOST_IOSModifierMode::Locked:
      return @"locked";
    case GHOST_IOSModifierMode::Off:
      break;
  }
  return @"off";
}

static UIImage *GHOST_IOSModifierSymbol(NSString *name, const CGFloat size)
{
  UIImageSymbolConfiguration *config = [UIImageSymbolConfiguration
      configurationWithPointSize:size
                          weight:UIImageSymbolWeightSemibold];
  return [UIImage systemImageNamed:name withConfiguration:config];
}

/* -------------------------------------------------------------------- */
/** \name Key
 * \{ */

@interface GHOSTIOSModifierKeyView : UIView {
  GHOST_IOSModifier modifier_;
  /** Esc and Return send key events instead of going through the latch. */
  bool is_action_;
  GHOST_IOSBeltKey action_;
  GHOST_IOSModifierMode mode_;
  id<GHOSTIOSModifierBeltDelegate> delegate_;
  UIImageView *icon_;
  UILabel *label_;
  UIView *lock_bar_;
  /** Not retained: only compared against the touches UIKit delivers. */
  UITouch *tracked_touch_;
}
- (instancetype)initWithKey:(const GHOST_IOSModifierKeyInfo &)info
                   delegate:(id<GHOSTIOSModifierBeltDelegate>)delegate;
- (instancetype)initWithActionKey:(const GHOST_IOSBeltActionKeyInfo &)info
                         delegate:(id<GHOSTIOSModifierBeltDelegate>)delegate;
- (void)cancelTracking;
/** Stop sending events; the window is going away. */
- (void)detach;
- (void)setMode:(GHOST_IOSModifierMode)mode;
- (GHOST_IOSModifier)modifier;
@end

@implementation GHOSTIOSModifierKeyView

- (instancetype)initWithKey:(const GHOST_IOSModifierKeyInfo &)info
                   delegate:(id<GHOSTIOSModifierBeltDelegate>)delegate
{
  self = [self initWithSymbol:info.symbol
                        title:info.title
                   identifier:info.identifier
                         hint:@"Hold, tap for the next click, or double tap to keep on"
                     delegate:delegate];
  if (self != nil) {
    modifier_ = info.modifier;
  }
  return self;
}

- (instancetype)initWithActionKey:(const GHOST_IOSBeltActionKeyInfo &)info
                         delegate:(id<GHOSTIOSModifierBeltDelegate>)delegate
{
  self = [self initWithSymbol:info.symbol
                        title:info.title
                   identifier:info.identifier
                         hint:info.hint
                     delegate:delegate];
  if (self != nil) {
    is_action_ = true;
    action_ = info.key;
  }
  return self;
}

- (instancetype)initWithSymbol:(NSString *)symbol
                         title:(NSString *)title
                    identifier:(NSString *)identifier
                          hint:(NSString *)hint
                      delegate:(id<GHOSTIOSModifierBeltDelegate>)delegate
{
  self = [super initWithFrame:CGRectZero];
  if (self == nil) {
    return nil;
  }
  modifier_ = GHOST_IOSModifier::Shift;
  is_action_ = false;
  action_ = GHOST_IOSBeltKey::Escape;
  mode_ = GHOST_IOSModifierMode::Off;
  delegate_ = delegate;
  tracked_touch_ = nil;

  self.translatesAutoresizingMaskIntoConstraints = NO;
  self.layer.cornerRadius = 12.0f;
  self.layer.cornerCurve = kCACornerCurveContinuous;
  self.isAccessibilityElement = YES;
  self.accessibilityTraits = UIAccessibilityTraitButton;
  self.accessibilityLabel = title;
  self.accessibilityIdentifier = identifier;
  self.accessibilityHint = hint;

  icon_ = [[UIImageView alloc] initWithImage:GHOST_IOSModifierSymbol(symbol, 15.0f)];
  icon_.translatesAutoresizingMaskIntoConstraints = NO;
  icon_.contentMode = UIViewContentModeCenter;
  icon_.tintColor = UIColor.whiteColor;

  label_ = [[UILabel alloc] init];
  label_.translatesAutoresizingMaskIntoConstraints = NO;
  label_.text = title;
  label_.font = [UIFont systemFontOfSize:11.0f weight:UIFontWeightSemibold];
  label_.textColor = UIColor.whiteColor;
  label_.textAlignment = NSTextAlignmentCenter;

  /* Like the caps lock bar on the software keyboard. */
  lock_bar_ = [[UIView alloc] init];
  lock_bar_.translatesAutoresizingMaskIntoConstraints = NO;
  lock_bar_.backgroundColor = UIColor.whiteColor;
  lock_bar_.layer.cornerRadius = 1.0f;
  lock_bar_.hidden = YES;

  [self addSubview:icon_];
  [self addSubview:label_];
  [self addSubview:lock_bar_];
  [NSLayoutConstraint activateConstraints:@[
    [self.widthAnchor constraintEqualToConstant:key_width],
    [self.heightAnchor constraintEqualToConstant:handle_size],
    [icon_.centerXAnchor constraintEqualToAnchor:self.centerXAnchor],
    [icon_.topAnchor constraintEqualToAnchor:self.topAnchor constant:5.0f],
    [label_.centerXAnchor constraintEqualToAnchor:self.centerXAnchor],
    [label_.topAnchor constraintEqualToAnchor:icon_.bottomAnchor constant:1.0f],
    [lock_bar_.centerXAnchor constraintEqualToAnchor:self.centerXAnchor],
    [lock_bar_.bottomAnchor constraintEqualToAnchor:self.bottomAnchor constant:-3.0f],
    [lock_bar_.widthAnchor constraintEqualToConstant:14.0f],
    [lock_bar_.heightAnchor constraintEqualToConstant:2.0f],
  ]];
  [self setMode:GHOST_IOSModifierMode::Off];
  return self;
}

- (void)dealloc
{
  [icon_ release];
  [label_ release];
  [lock_bar_ release];
  [super dealloc];
}

- (GHOST_IOSModifier)modifier
{
  return modifier_;
}

- (void)setMode:(GHOST_IOSModifierMode)mode
{
  mode_ = mode;
  switch (mode) {
    case GHOST_IOSModifierMode::Off:
      self.backgroundColor = [UIColor colorWithWhite:1.0f alpha:0.10f];
      break;
    case GHOST_IOSModifierMode::Latched:
      self.backgroundColor = [UIColor.systemBlueColor colorWithAlphaComponent:0.5f];
      break;
    case GHOST_IOSModifierMode::Held:
    case GHOST_IOSModifierMode::Locked:
      self.backgroundColor = UIColor.systemBlueColor;
      break;
  }
  lock_bar_.hidden = mode != GHOST_IOSModifierMode::Locked;
  self.accessibilityValue = GHOST_IOSModifierModeName(mode);
}

- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
  (void)event;
  if (tracked_touch_ != nil) {
    return;
  }
  tracked_touch_ = touches.anyObject;
  if (is_action_) {
    [self setMode:GHOST_IOSModifierMode::Held];
    [delegate_ modifierBeltActionKey:action_ down:YES];
    return;
  }
  [delegate_ modifierBeltKey:modifier_ down:YES timestamp:tracked_touch_.timestamp];
}

/** Release an action key whose touch ended or was cancelled. */
- (void)releaseActionKey
{
  [self setMode:GHOST_IOSModifierMode::Off];
  [delegate_ modifierBeltActionKey:action_ down:NO];
}

- (void)touchesEnded:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
  (void)event;
  if (tracked_touch_ == nil || ![touches containsObject:tracked_touch_]) {
    return;
  }
  const NSTimeInterval timestamp = tracked_touch_.timestamp;
  tracked_touch_ = nil;
  if (is_action_) {
    [self releaseActionKey];
    return;
  }
  [delegate_ modifierBeltKey:modifier_ down:NO timestamp:timestamp];
}

- (void)touchesCancelled:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
  (void)event;
  if (tracked_touch_ == nil || ![touches containsObject:tracked_touch_]) {
    return;
  }
  [self cancelTracking];
}

- (void)cancelTracking
{
  if (tracked_touch_ == nil) {
    return;
  }
  tracked_touch_ = nil;
  if (is_action_) {
    /* Blender already has the press, so the key must come back up. */
    [self releaseActionKey];
    return;
  }
  [delegate_ modifierBeltKeyCancelled:modifier_];
}

- (void)detach
{
  tracked_touch_ = nil;
  delegate_ = nil;
}

- (BOOL)accessibilityActivate
{
  if (is_action_) {
    [delegate_ modifierBeltActionKey:action_ down:YES];
    [delegate_ modifierBeltActionKey:action_ down:NO];
    return YES;
  }
  /* VoiceOver activation is a tap: apply the key to the next click. */
  const NSTimeInterval now = NSProcessInfo.processInfo.systemUptime;
  [delegate_ modifierBeltKey:modifier_ down:YES timestamp:now];
  [delegate_ modifierBeltKey:modifier_ down:NO timestamp:now];
  return YES;
}

@end

/** \} */

/* -------------------------------------------------------------------- */
/** \name Touch Mode and Help Keys
 * \{ */

/** The user guide. Its front page links to the common questions. */
static NSString *const GHOST_IOSHelpURL = @"https://shlok-bhakta.github.io/3d-modeling-thingy-ios/";

static UIButton *GHOST_IOSBeltButton(NSString *identifier, NSString *label, NSString *hint)
{
  UIButton *button = [UIButton buttonWithType:UIButtonTypeCustom];
  button.translatesAutoresizingMaskIntoConstraints = NO;
  button.accessibilityIdentifier = identifier;
  button.accessibilityLabel = label;
  button.accessibilityHint = hint;
  [NSLayoutConstraint activateConstraints:@[
    [button.widthAnchor constraintEqualToConstant:key_width],
    [button.heightAnchor constraintEqualToConstant:handle_size],
  ]];
  return button;
}

static void GHOST_IOSBeltButtonUpdate(UIButton *button,
                                      NSString *symbol,
                                      NSString *title,
                                      const bool highlighted)
{
  UIButtonConfiguration *configuration = [UIButtonConfiguration plainButtonConfiguration];
  configuration.image = GHOST_IOSModifierSymbol(symbol, 15.0f);
  configuration.imagePlacement = NSDirectionalRectEdgeTop;
  configuration.imagePadding = 1.0f;
  configuration.contentInsets = NSDirectionalEdgeInsetsZero;
  configuration.baseForegroundColor = UIColor.whiteColor;
  configuration.attributedTitle = [[[NSAttributedString alloc]
      initWithString:title
          attributes:@{
            NSFontAttributeName : [UIFont systemFontOfSize:11.0f weight:UIFontWeightSemibold]
          }] autorelease];
  configuration.cornerStyle = UIButtonConfigurationCornerStyleFixed;
  configuration.background.cornerRadius = 12.0f;
  configuration.background.backgroundColor = highlighted ?
                                                 UIColor.systemBlueColor :
                                                 [UIColor colorWithWhite:1.0f alpha:0.10f];
  button.configuration = configuration;
}

/** Show the mode in use, not the one a tap switches to. */
static void GHOST_IOSTouchModeButtonUpdate(UIButton *button)
{
  const bool enabled = GHOST_IOSTouchMode_enabled();
  GHOST_IOSBeltButtonUpdate(button,
                            enabled ? @"hand.tap" : @"cursorarrow",
                            enabled ? @"Touch" : @"Cursor",
                            enabled);
  button.accessibilityValue = enabled ? @"on" : @"off";
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Belt
 * \{ */

@interface GHOSTIOSModifierBeltView : UIView {
  id<GHOSTIOSModifierBeltDelegate> delegate_;
  UIVisualEffectView *background_;
  UIStackView *stack_;
  UIView *handle_;
  UIImageView *handle_icon_;
  NSArray<GHOSTIOSModifierKeyView *> *keys_;
  /** #keys_ followed by Esc and Return, in belt order. */
  NSArray<GHOSTIOSModifierKeyView *> *all_keys_;
  UIButton *touch_mode_button_;
  UIButton *help_button_;
  CGFloat bottom_left_inset_;
  NSArray<NSLayoutConstraint *> *corner_constraints_;
  UIPanGestureRecognizer *pan_;
  UITapGestureRecognizer *tap_;
  id keyboard_connect_observer_;
  id keyboard_disconnect_observer_;
  id touch_mode_observer_;
  NSInteger corner_;
  GHOST_IOSModifierMode modes_[GHOST_IOS_MODIFIER_COUNT];
  BOOL expanded_;
  BOOL cursor_over_;
}
- (instancetype)initWithInputView:(UIView *)input_view
                         delegate:(id<GHOSTIOSModifierBeltDelegate>)delegate
                  bottomLeftInset:(CGFloat)bottom_left_inset;
- (void)teardown;
- (void)setModes:(const GHOST_IOSModifierMode *)modes;
- (void)setCursor:(CGPoint)point visible:(bool)visible;
@end

@implementation GHOSTIOSModifierBeltView

- (instancetype)initWithInputView:(UIView *)input_view
                         delegate:(id<GHOSTIOSModifierBeltDelegate>)delegate
                  bottomLeftInset:(CGFloat)bottom_left_inset
{
  self = [super initWithFrame:CGRectZero];
  if (self == nil) {
    return nil;
  }
  delegate_ = delegate;
  bottom_left_inset_ = bottom_left_inset;
  expanded_ = NO;
  cursor_over_ = NO;
  for (GHOST_IOSModifierMode &mode : modes_) {
    mode = GHOST_IOSModifierMode::Off;
  }
  corner_constraints_ = nil;

  NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
  corner_ = [defaults objectForKey:GHOST_IOSModifierBeltCorner] != nil ?
                [defaults integerForKey:GHOST_IOSModifierBeltCorner] :
                GHOST_IOS_BELT_BOTTOM_RIGHT;
  corner_ = MAX(GHOST_IOS_BELT_TOP_LEFT, MIN(GHOST_IOS_BELT_BOTTOM_RIGHT, corner_));

  self.translatesAutoresizingMaskIntoConstraints = NO;
  self.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
  self.accessibilityIdentifier = @"blender_modifier_belt";
  self.layer.shadowColor = UIColor.blackColor.CGColor;
  self.layer.shadowOpacity = 0.3f;
  self.layer.shadowRadius = 8.0f;
  self.layer.shadowOffset = CGSizeMake(0.0f, 2.0f);

  background_ = [[UIVisualEffectView alloc]
      initWithEffect:[UIBlurEffect effectWithStyle:UIBlurEffectStyleSystemThinMaterialDark]];
  background_.translatesAutoresizingMaskIntoConstraints = NO;
  background_.layer.cornerRadius = belt_height * 0.5f;
  background_.layer.cornerCurve = kCACornerCurveContinuous;
  background_.clipsToBounds = YES;
  background_.userInteractionEnabled = NO;
  [self addSubview:background_];

  handle_ = [[UIView alloc] init];
  handle_.translatesAutoresizingMaskIntoConstraints = NO;
  handle_.layer.cornerRadius = handle_size * 0.5f;
  handle_.isAccessibilityElement = YES;
  handle_.accessibilityTraits = UIAccessibilityTraitButton;
  handle_.accessibilityLabel = @"Keys and tools";
  handle_.accessibilityHint =
      @"Tap to show Shift, Ctrl, Alt, Cmd, Esc, Return, touch mode and help. Drag to move to "
      @"another corner.";
  handle_.accessibilityIdentifier = @"blender_modifier_belt_handle";
  handle_icon_ = [[UIImageView alloc] init];
  handle_icon_.translatesAutoresizingMaskIntoConstraints = NO;
  handle_icon_.contentMode = UIViewContentModeCenter;
  handle_icon_.tintColor = UIColor.whiteColor;
  [handle_ addSubview:handle_icon_];

  NSMutableArray<GHOSTIOSModifierKeyView *> *keys = [NSMutableArray array];
  for (const GHOST_IOSModifierKeyInfo &info : GHOST_IOS_MODIFIER_KEYS) {
    GHOSTIOSModifierKeyView *key = [[[GHOSTIOSModifierKeyView alloc] initWithKey:info
                                                                         delegate:delegate]
        autorelease];
    key.hidden = YES;
    [keys addObject:key];
  }
  keys_ = [keys copy];
  for (const GHOST_IOSBeltActionKeyInfo &info : GHOST_IOS_ACTION_KEYS) {
    GHOSTIOSModifierKeyView *key = [[[GHOSTIOSModifierKeyView alloc] initWithActionKey:info
                                                                               delegate:delegate]
        autorelease];
    key.hidden = YES;
    [keys addObject:key];
  }
  all_keys_ = [keys copy];

  touch_mode_button_ = [GHOST_IOSBeltButton(
      @"blender_touch_mode",
      @"Touch mode",
      @"Switches between the finger cursor and acting where you touch. Touch and hold for cursor "
      @"speed and acceleration.") retain];
  touch_mode_button_.hidden = YES;
  [touch_mode_button_ addTarget:self
                         action:@selector(handleTouchMode)
               forControlEvents:UIControlEventTouchUpInside];
  [touch_mode_button_
      addGestureRecognizer:[[[UILongPressGestureRecognizer alloc]
                               initWithTarget:self
                                       action:@selector(handlePointerSettings:)] autorelease]];
  GHOST_IOSTouchModeButtonUpdate(touch_mode_button_);

  help_button_ = [GHOST_IOSBeltButton(
      @"blender_help", @"Help", @"Opens the user guide in your browser") retain];
  help_button_.hidden = YES;
  [help_button_ addTarget:self
                   action:@selector(handleHelp)
         forControlEvents:UIControlEventTouchUpInside];
  GHOST_IOSBeltButtonUpdate(help_button_, @"questionmark.circle", @"Help", false);

  stack_ = [[UIStackView alloc] init];
  stack_.translatesAutoresizingMaskIntoConstraints = NO;
  stack_.axis = UILayoutConstraintAxisHorizontal;
  stack_.alignment = UIStackViewAlignmentCenter;
  stack_.spacing = belt_padding;
  [self addSubview:stack_];

  [NSLayoutConstraint activateConstraints:@[
    [background_.leadingAnchor constraintEqualToAnchor:self.leadingAnchor],
    [background_.trailingAnchor constraintEqualToAnchor:self.trailingAnchor],
    [background_.topAnchor constraintEqualToAnchor:self.topAnchor],
    [background_.bottomAnchor constraintEqualToAnchor:self.bottomAnchor],
    [stack_.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:belt_padding],
    [stack_.trailingAnchor constraintEqualToAnchor:self.trailingAnchor constant:-belt_padding],
    [stack_.centerYAnchor constraintEqualToAnchor:self.centerYAnchor],
    [self.heightAnchor constraintEqualToConstant:belt_height],
    [handle_.widthAnchor constraintEqualToConstant:handle_size],
    [handle_.heightAnchor constraintEqualToConstant:handle_size],
    [handle_icon_.centerXAnchor constraintEqualToAnchor:handle_.centerXAnchor],
    [handle_icon_.centerYAnchor constraintEqualToAnchor:handle_.centerYAnchor],
  ]];

  tap_ = [[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(handleTap:)];
  pan_ = [[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(handlePan:)];
  pan_.maximumNumberOfTouches = 1;
  [handle_ addGestureRecognizer:tap_];
  [handle_ addGestureRecognizer:pan_];

  [input_view addSubview:self];
  [self arrangeForCorner];
  [self activateCornerConstraints];
  [self updateHandle];

  NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
  GHOSTIOSModifierBeltView *belt = self;
  void (^keyboard_changed)(NSNotification *) = ^(NSNotification *) {
    [belt updateKeyboardVisibility];
  };
  keyboard_connect_observer_ = [[center addObserverForName:GCKeyboardDidConnectNotification
                                                    object:nil
                                                     queue:NSOperationQueue.mainQueue
                                                usingBlock:keyboard_changed] retain];
  keyboard_disconnect_observer_ = [[center addObserverForName:GCKeyboardDidDisconnectNotification
                                                       object:nil
                                                        queue:NSOperationQueue.mainQueue
                                                   usingBlock:keyboard_changed] retain];
  /* Every window has its own belt. */
  touch_mode_observer_ = [[center
      addObserverForName:GHOST_IOSTouchModeChanged
                  object:nil
                   queue:NSOperationQueue.mainQueue
              usingBlock:^(NSNotification *) {
                GHOST_IOSTouchModeButtonUpdate(belt->touch_mode_button_);
              }] retain];
  [self updateKeyboardVisibility];
  return self;
}

- (void)handleTouchMode
{
  GHOST_IOSTouchMode_setEnabled(!GHOST_IOSTouchMode_enabled());
}

- (void)handlePointerSettings:(UILongPressGestureRecognizer *)sender
{
  if (sender.state == UIGestureRecognizerStateBegan) {
    GHOST_IOSPointerSettings_present(touch_mode_button_);
  }
}

- (void)handleHelp
{
  [self setExpanded:NO];
  [UIApplication.sharedApplication openURL:[NSURL URLWithString:GHOST_IOSHelpURL]
                                   options:@{}
                         completionHandler:nil];
}

- (void)teardown
{
  NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
  if (touch_mode_observer_ != nil) {
    [center removeObserver:touch_mode_observer_];
    [touch_mode_observer_ release];
    touch_mode_observer_ = nil;
  }
  [touch_mode_button_ removeTarget:self action:NULL forControlEvents:UIControlEventAllEvents];
  [help_button_ removeTarget:self action:NULL forControlEvents:UIControlEventAllEvents];
  /* A key's touch can end after the window closed. */
  for (GHOSTIOSModifierKeyView *key in all_keys_) {
    [key detach];
  }
  if (keyboard_connect_observer_ != nil) {
    [center removeObserver:keyboard_connect_observer_];
    [keyboard_connect_observer_ release];
    keyboard_connect_observer_ = nil;
  }
  if (keyboard_disconnect_observer_ != nil) {
    [center removeObserver:keyboard_disconnect_observer_];
    [keyboard_disconnect_observer_ release];
    keyboard_disconnect_observer_ = nil;
  }
  [handle_ removeGestureRecognizer:tap_];
  [handle_ removeGestureRecognizer:pan_];
  delegate_ = nil;
  [self removeFromSuperview];
}

- (void)dealloc
{
  [background_ release];
  [stack_ release];
  [handle_ release];
  [handle_icon_ release];
  [keys_ release];
  [all_keys_ release];
  [touch_mode_button_ release];
  [help_button_ release];
  [corner_constraints_ release];
  [pan_ release];
  [tap_ release];
  [super dealloc];
}

- (BOOL)isLeftCorner
{
  return corner_ == GHOST_IOS_BELT_TOP_LEFT || corner_ == GHOST_IOS_BELT_BOTTOM_LEFT;
}

- (BOOL)isTopCorner
{
  return corner_ == GHOST_IOS_BELT_TOP_LEFT || corner_ == GHOST_IOS_BELT_TOP_RIGHT;
}

/** Keep the handle against the screen edge so the keys open towards the middle. */
- (void)arrangeForCorner
{
  for (UIView *view in [[stack_.arrangedSubviews copy] autorelease]) {
    [stack_ removeArrangedSubview:view];
    [view removeFromSuperview];
  }
  /* Help and touch mode go at the far end, away from the keys that are used while working. */
  if ([self isLeftCorner]) {
    [stack_ addArrangedSubview:handle_];
  }
  else {
    [stack_ addArrangedSubview:help_button_];
    [stack_ addArrangedSubview:touch_mode_button_];
  }
  for (GHOSTIOSModifierKeyView *key in all_keys_) {
    [stack_ addArrangedSubview:key];
  }
  if ([self isLeftCorner]) {
    [stack_ addArrangedSubview:touch_mode_button_];
    [stack_ addArrangedSubview:help_button_];
  }
  else {
    [stack_ addArrangedSubview:handle_];
  }
}

- (void)activateCornerConstraints
{
  UIView *parent = self.superview;
  if (parent == nil) {
    return;
  }
  if (corner_constraints_ != nil) {
    [NSLayoutConstraint deactivateConstraints:corner_constraints_];
    [corner_constraints_ release];
  }
  UILayoutGuide *safe_area = parent.safeAreaLayoutGuide;
  NSLayoutConstraint *horizontal =
      [self isLeftCorner] ?
          [self.leadingAnchor constraintEqualToAnchor:safe_area.leadingAnchor
                                             constant:edge_inset] :
          [self.trailingAnchor constraintEqualToAnchor:safe_area.trailingAnchor
                                              constant:-edge_inset];
  NSLayoutConstraint *vertical =
      [self isTopCorner] ?
          [self.topAnchor constraintEqualToAnchor:safe_area.topAnchor constant:edge_inset] :
          [self.bottomAnchor constraintEqualToAnchor:safe_area.bottomAnchor
                                            constant:[self isLeftCorner] ?
                                                         -bottom_left_inset_ :
                                                         -GHOST_IOS_BELT_BOTTOM_INSET];
  corner_constraints_ = [@[ horizontal, vertical ] retain];
  [NSLayoutConstraint activateConstraints:corner_constraints_];
}

- (void)updateHandle
{
  NSString *symbol = @"wrench.and.screwdriver";
  bool any_active = false;
  if (expanded_) {
    symbol = [self isLeftCorner] ? @"chevron.left" : @"chevron.right";
  }
  else {
    /* Show which key is on while the keys are tucked away. */
    for (const GHOST_IOSModifierKeyInfo &info : GHOST_IOS_MODIFIER_KEYS) {
      if (modes_[int(info.modifier)] != GHOST_IOSModifierMode::Off) {
        symbol = info.symbol;
        any_active = true;
        break;
      }
    }
  }
  handle_icon_.image = GHOST_IOSModifierSymbol(symbol, 18.0f);
  handle_.backgroundColor = any_active ? UIColor.systemBlueColor : UIColor.clearColor;
  handle_.accessibilityValue = expanded_ ? @"expanded" : @"collapsed";
}

- (void)setExpanded:(BOOL)expanded
{
  if (expanded_ == expanded) {
    return;
  }
  expanded_ = expanded;
  if (!expanded) {
    /* A finger still on a key must not stay held once the key is gone. */
    for (GHOSTIOSModifierKeyView *key in all_keys_) {
      [key cancelTracking];
    }
  }
  [UIView animateWithDuration:0.25
                        delay:0.0
       usingSpringWithDamping:0.9f
        initialSpringVelocity:0.0f
                      options:UIViewAnimationOptionAllowUserInteraction
                   animations:^{
                     for (GHOSTIOSModifierKeyView *key in all_keys_) {
                       key.hidden = !expanded;
                       key.alpha = expanded ? 1.0f : 0.0f;
                     }
                     for (UIButton *button in @[ touch_mode_button_, help_button_ ]) {
                       button.hidden = !expanded;
                       button.alpha = expanded ? 1.0f : 0.0f;
                     }
                     [self.superview layoutIfNeeded];
                   }
                   completion:nil];
  [self updateHandle];
}

- (void)handleTap:(UITapGestureRecognizer *)sender
{
  if (sender.state == UIGestureRecognizerStateEnded) {
    [self setExpanded:!expanded_];
  }
}

- (void)handlePan:(UIPanGestureRecognizer *)sender
{
  UIView *parent = self.superview;
  if (parent == nil) {
    return;
  }
  const CGPoint translation = [sender translationInView:parent];
  if (sender.state == UIGestureRecognizerStateBegan ||
      sender.state == UIGestureRecognizerStateChanged)
  {
    self.transform = CGAffineTransformMakeTranslation(translation.x, translation.y);
    return;
  }
  if (sender.state != UIGestureRecognizerStateEnded &&
      sender.state != UIGestureRecognizerStateCancelled)
  {
    return;
  }

  /* Snap to the corner of the quarter the belt was dropped in. */
  const CGRect dropped = self.frame;
  const CGRect safe = parent.safeAreaLayoutGuide.layoutFrame;
  const CGPoint center = CGPointMake(CGRectGetMidX(dropped), CGRectGetMidY(dropped));
  const BOOL left = center.x < CGRectGetMidX(safe);
  const BOOL top = center.y < CGRectGetMidY(safe);
  corner_ = top ? (left ? GHOST_IOS_BELT_TOP_LEFT : GHOST_IOS_BELT_TOP_RIGHT) :
                  (left ? GHOST_IOS_BELT_BOTTOM_LEFT : GHOST_IOS_BELT_BOTTOM_RIGHT);
  [NSUserDefaults.standardUserDefaults setInteger:corner_ forKey:GHOST_IOSModifierBeltCorner];

  self.transform = CGAffineTransformIdentity;
  [self arrangeForCorner];
  [self activateCornerConstraints];
  [self updateHandle];
  [parent layoutIfNeeded];
  /* Start the animation where the finger let go. */
  const CGRect settled = self.frame;
  self.transform = CGAffineTransformMakeTranslation(CGRectGetMinX(dropped) - CGRectGetMinX(settled),
                                                    CGRectGetMinY(dropped) - CGRectGetMinY(settled));
  [UIView animateWithDuration:0.35
                        delay:0.0
       usingSpringWithDamping:0.82f
        initialSpringVelocity:0.0f
                      options:UIViewAnimationOptionAllowUserInteraction
                   animations:^{
                     self.transform = CGAffineTransformIdentity;
                   }
                   completion:nil];
}

- (void)setModes:(const GHOST_IOSModifierMode *)modes
{
  for (GHOSTIOSModifierKeyView *key in keys_) {
    const int index = int(key.modifier);
    modes_[index] = modes[index];
    [key setMode:modes_[index]];
  }
  [self updateHandle];
}

- (void)setCursor:(CGPoint)point visible:(bool)visible
{
  const BOOL over = visible && !self.hidden &&
                    CGRectContainsPoint(CGRectInset(self.frame, -6.0f, -6.0f), point);
  if (over == cursor_over_) {
    return;
  }
  cursor_over_ = over;
  [UIView animateWithDuration:0.15
                        delay:0.0
                      options:UIViewAnimationOptionAllowUserInteraction |
                              UIViewAnimationOptionBeginFromCurrentState
                   animations:^{
                     self.alpha = over ? cursor_over_alpha : 1.0f;
                   }
                   completion:nil];
}

- (void)updateKeyboardVisibility
{
  /* `GHOST_IOS_MODIFIER_BELT=always` keeps the keys with a keyboard attached. The Simulator
   * always reports one, so UI tests use this too. */
  const char *belt_mode = getenv("GHOST_IOS_MODIFIER_BELT");
  const bool always = belt_mode != nullptr && strcmp(belt_mode, "always") == 0;
  const BOOL hide = !always && GCKeyboard.coalescedKeyboard != nil;
  if (self.hidden == hide) {
    return;
  }
  os_log_info(GHOST_IOSModifierBeltLog(),
              "Modifier keys %{public}s: hardware keyboard %{public}s",
              hide ? "hidden" : "shown",
              hide ? "connected" : "disconnected");
  self.hidden = hide;
  if (hide) {
    [self setExpanded:NO];
    [delegate_ modifierBeltDidHide];
  }
}

@end

/** \} */

/* -------------------------------------------------------------------- */
/** \name C API
 * \{ */

NSObject *GHOST_IOSModifierBelt_create(UIView *input_view,
                                       id<GHOSTIOSModifierBeltDelegate> delegate,
                                       const CGFloat bottom_left_inset)
{
  if (input_view == nil) {
    return nil;
  }
  return [[GHOSTIOSModifierBeltView alloc] initWithInputView:input_view
                                                   delegate:delegate
                                            bottomLeftInset:bottom_left_inset];
}

void GHOST_IOSModifierBelt_destroy(NSObject *belt)
{
  if (belt == nil) {
    return;
  }
  [(GHOSTIOSModifierBeltView *)belt teardown];
  [belt release];
}

bool GHOST_IOSModifierBelt_containsView(NSObject *belt, UIView *view)
{
  if (belt == nil || view == nil) {
    return false;
  }
  return [view isDescendantOfView:(GHOSTIOSModifierBeltView *)belt];
}

void GHOST_IOSModifierBelt_setModes(NSObject *belt,
                                    const GHOST_IOSModifierMode modes[GHOST_IOS_MODIFIER_COUNT])
{
  [(GHOSTIOSModifierBeltView *)belt setModes:modes];
}

void GHOST_IOSModifierBelt_setCursor(NSObject *belt, CGPoint point, bool visible)
{
  [(GHOSTIOSModifierBeltView *)belt setCursor:point visible:visible];
}

/** \} */
