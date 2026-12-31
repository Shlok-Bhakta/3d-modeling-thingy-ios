/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 */

#pragma clang diagnostic ignored "-Wnullability-completeness"

#include "GHOST_IOSPointerSettings.hh"

#import <UIKit/UIKit.h>

NSString *const GHOST_IOSPointerSettingsChanged = @"GHOST_IOSPointerSettingsChanged";

static NSString *const GHOST_IOSPointerSpeedKey = @"GHOST_IOSPointerSpeed";
static NSString *const GHOST_IOSPointerAccelerationKey = @"GHOST_IOSPointerAcceleration";

GHOST_IOSPointerSettings GHOST_IOSPointerSettings_get()
{
  NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
  GHOST_IOSPointerSettings settings;
  settings.speed = GHOST_IOSPointerSettings::validSpeed(
      [defaults doubleForKey:GHOST_IOSPointerSpeedKey]);
  if ([defaults objectForKey:GHOST_IOSPointerAccelerationKey] != nil) {
    settings.acceleration = [defaults boolForKey:GHOST_IOSPointerAccelerationKey];
  }
  return settings;
}

void GHOST_IOSPointerSettings_set(const GHOST_IOSPointerSettings &settings)
{
  NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
  [defaults setDouble:GHOST_IOSPointerSettings::validSpeed(settings.speed)
               forKey:GHOST_IOSPointerSpeedKey];
  [defaults setBool:settings.acceleration forKey:GHOST_IOSPointerAccelerationKey];
  [NSNotificationCenter.defaultCenter postNotificationName:GHOST_IOSPointerSettingsChanged
                                                    object:nil];
}

/* -------------------------------------------------------------------- */
/** \name Popover
 * \{ */

@interface GHOSTIOSPointerSettingsController
    : UIViewController <UIPopoverPresentationControllerDelegate>
{
  UISlider *slider_;
  UILabel *speed_label_;
  UISwitch *acceleration_switch_;
}
@end

@implementation GHOSTIOSPointerSettingsController

- (instancetype)init
{
  self = [super initWithNibName:nil bundle:nil];
  if (self != nil) {
    self.modalPresentationStyle = UIModalPresentationPopover;
    self.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
  }
  return self;
}

- (void)dealloc
{
  [slider_ release];
  [speed_label_ release];
  [acceleration_switch_ release];
  [super dealloc];
}

static UILabel *GHOST_IOSPointerSettingsLabel(NSString *text)
{
  UILabel *label = [[[UILabel alloc] init] autorelease];
  label.text = text;
  label.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
  return label;
}

static UIStackView *GHOST_IOSPointerSettingsRow(NSArray<UIView *> *views)
{
  UIStackView *row = [[[UIStackView alloc] initWithArrangedSubviews:views] autorelease];
  row.axis = UILayoutConstraintAxisHorizontal;
  row.alignment = UIStackViewAlignmentCenter;
  row.distribution = UIStackViewDistributionEqualSpacing;
  row.spacing = 12.0;
  return row;
}

- (void)viewDidLoad
{
  [super viewDidLoad];
  /* The slider is logarithmic, so slower and faster get equal room around 1x. */
  slider_ = [[UISlider alloc] init];
  slider_.minimumValue = std::log2(GHOST_IOSPointerSettings::min_speed);
  slider_.maximumValue = std::log2(GHOST_IOSPointerSettings::max_speed);
  slider_.accessibilityIdentifier = @"blender_pointer_speed";
  slider_.accessibilityLabel = @"Cursor speed";
  slider_.minimumValueImage = [UIImage systemImageNamed:@"tortoise.fill"];
  slider_.maximumValueImage = [UIImage systemImageNamed:@"hare.fill"];
  [slider_ addTarget:self
                action:@selector(changed)
      forControlEvents:UIControlEventValueChanged];

  speed_label_ = [GHOST_IOSPointerSettingsLabel(@"") retain];
  speed_label_.textColor = UIColor.secondaryLabelColor;
  speed_label_.accessibilityIdentifier = @"blender_pointer_speed_value";

  acceleration_switch_ = [[UISwitch alloc] init];
  acceleration_switch_.accessibilityIdentifier = @"blender_pointer_acceleration";
  acceleration_switch_.accessibilityLabel = @"Acceleration";
  [acceleration_switch_ addTarget:self
                           action:@selector(changed)
                 forControlEvents:UIControlEventValueChanged];

  UILabel *note = GHOST_IOSPointerSettingsLabel(
      @"Slow movements are more precise and fast ones go farther. Turn it off to always move the "
      @"same distance as your finger.");
  note.font = [UIFont preferredFontForTextStyle:UIFontTextStyleFootnote];
  note.textColor = UIColor.secondaryLabelColor;
  note.numberOfLines = 0;

  UIButton *reset = [UIButton buttonWithType:UIButtonTypeSystem];
  [reset setTitle:@"Reset" forState:UIControlStateNormal];
  reset.accessibilityIdentifier = @"blender_pointer_reset";
  [reset addTarget:self action:@selector(reset) forControlEvents:UIControlEventTouchUpInside];

  UIStackView *stack = [[[UIStackView alloc] initWithArrangedSubviews:@[
    GHOST_IOSPointerSettingsRow(@[ GHOST_IOSPointerSettingsLabel(@"Cursor speed"), speed_label_ ]),
    slider_,
    GHOST_IOSPointerSettingsRow(
        @[ GHOST_IOSPointerSettingsLabel(@"Acceleration"), acceleration_switch_ ]),
    note,
    reset,
  ]] autorelease];
  stack.axis = UILayoutConstraintAxisVertical;
  stack.spacing = 12.0;
  stack.translatesAutoresizingMaskIntoConstraints = NO;
  [self.view addSubview:stack];
  UILayoutGuide *safe_area = self.view.safeAreaLayoutGuide;
  [NSLayoutConstraint activateConstraints:@[
    [stack.leadingAnchor constraintEqualToAnchor:safe_area.leadingAnchor constant:16.0],
    [stack.trailingAnchor constraintEqualToAnchor:safe_area.trailingAnchor constant:-16.0],
    [stack.topAnchor constraintEqualToAnchor:safe_area.topAnchor constant:16.0],
    [stack.widthAnchor constraintEqualToConstant:288.0],
  ]];
  const CGSize size = [stack systemLayoutSizeFittingSize:CGSizeMake(288.0, 0.0)
                           withHorizontalFittingPriority:UILayoutPriorityRequired
                                 verticalFittingPriority:UILayoutPriorityFittingSizeLevel];
  self.preferredContentSize = CGSizeMake(320.0, size.height + 32.0);
  [self show:GHOST_IOSPointerSettings_get()];
}

- (void)show:(GHOST_IOSPointerSettings)settings
{
  slider_.value = std::log2(settings.speed);
  acceleration_switch_.on = settings.acceleration;
  speed_label_.text = [NSString stringWithFormat:@"%.2g×", settings.speed];
  slider_.accessibilityValue = speed_label_.text;
}

- (void)changed
{
  GHOST_IOSPointerSettings settings;
  settings.speed = std::exp2(slider_.value);
  if (std::abs(settings.speed - 1.0) < 0.06) {
    settings.speed = 1.0;
  }
  settings.acceleration = acceleration_switch_.on;
  GHOST_IOSPointerSettings_set(settings);
  speed_label_.text = [NSString stringWithFormat:@"%.2g×", settings.speed];
  slider_.accessibilityValue = speed_label_.text;
}

- (void)reset
{
  GHOST_IOSPointerSettings_set(GHOST_IOSPointerSettings());
  [self show:GHOST_IOSPointerSettings()];
}

/** Stay a small popover on iPhone instead of covering the screen. */
- (UIModalPresentationStyle)adaptivePresentationStyleForPresentationController:
                                (UIPresentationController *)controller
                                                               traitCollection:
                                                                   (UITraitCollection *)traits
{
  (void)controller;
  (void)traits;
  return UIModalPresentationNone;
}

@end

void GHOST_IOSPointerSettings_present(UIView *source)
{
  UIViewController *presenter = source.window.rootViewController;
  if (presenter == nil || presenter.presentedViewController != nil) {
    return;
  }
  GHOSTIOSPointerSettingsController *controller = [[[GHOSTIOSPointerSettingsController alloc] init]
      autorelease];
  UIPopoverPresentationController *popover = controller.popoverPresentationController;
  popover.sourceView = source;
  popover.sourceRect = source.bounds;
  popover.delegate = controller;
  [presenter presentViewController:controller animated:YES completion:nil];
}

/** \} */
