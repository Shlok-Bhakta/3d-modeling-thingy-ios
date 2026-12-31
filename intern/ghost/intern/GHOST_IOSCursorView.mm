/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 */

/* UIKit makes Clang request nullability qualifiers for every pointer in GHOST's C++ interfaces. */
#pragma clang diagnostic ignored "-Wnullability-completeness"

#include "GHOST_IOSCursorView.hh"

#import <QuartzCore/QuartzCore.h>
#import <UIKit/UIKit.h>

#include <cfloat>
#include <vector>

/* -------------------------------------------------------------------- */
/** \name Shapes
 *
 * Measured from the iPadOS 27 pointer. Paths are in points with the hot-spot at the origin.
 * \{ */

/** Corner radius of the arrow and the triangles. */
static constexpr CGFloat corner_radius = 1.0;

/** Opacity of the light and the dark pointer. Thin shapes are a little stronger. */
struct GHOST_IOSCursorOpacity {
  float light;
  float dark;
};
static constexpr GHOST_IOSCursorOpacity arrow_opacity = {0.53f, 0.47f};
static constexpr GHOST_IOSCursorOpacity thin_opacity = {0.62f, 0.55f};

static void GHOST_IOSCursorAddPolygon(UIBezierPath *path, const std::vector<CGPoint> &points)
{
  UIBezierPath *polygon = [UIBezierPath bezierPath];
  [polygon moveToPoint:points[0]];
  for (size_t i = 1; i < points.size(); i++) {
    [polygon addLineToPoint:points[i]];
  }
  [polygon closePath];
  /* Rounded corners: the polygon joined with its own rounded outline. */
  CGPathRef outline = CGPathCreateCopyByStrokingPath(
      polygon.CGPath, nullptr, corner_radius * 2.0, kCGLineCapRound, kCGLineJoinRound, 10.0);
  CGPathRef rounded = CGPathCreateCopyByUnioningPath(polygon.CGPath, outline, false);
  [path appendPath:[UIBezierPath bezierPathWithCGPath:rounded]];
  CGPathRelease(rounded);
  CGPathRelease(outline);
}

/** A triangle that points away from the hot-spot, \a gap points from it. */
static void GHOST_IOSCursorAddTriangle(UIBezierPath *path, const CGPoint direction, const CGFloat gap)
{
  const CGFloat base = gap + corner_radius;
  const CGFloat tip = base + 6.4;
  const CGFloat half = 3.2;
  const CGPoint side = CGPointMake(-direction.y, direction.x);
  GHOST_IOSCursorAddPolygon(
      path,
      {CGPointMake(direction.x * tip, direction.y * tip),
       CGPointMake(direction.x * base + side.x * half, direction.y * base + side.y * half),
       CGPointMake(direction.x * base - side.x * half, direction.y * base - side.y * half)});
}

static UIBezierPath *GHOST_IOSCursorPath(const GHOST_IOSCursorShape shape)
{
  UIBezierPath *path = [UIBezierPath bezierPath];
  const CGPoint left = CGPointMake(-1.0, 0.0);
  const CGPoint right = CGPointMake(1.0, 0.0);
  const CGPoint up = CGPointMake(0.0, -1.0);
  const CGPoint down = CGPointMake(0.0, 1.0);
  switch (shape) {
    case GHOST_IOSCursorShape::Arrow:
    case GHOST_IOSCursorShape::ArrowKnife:
    case GHOST_IOSCursorShape::ArrowBrush:
    case GHOST_IOSCursorShape::ArrowEraser:
      GHOST_IOSCursorAddPolygon(path,
                                {CGPointMake(-0.2, -0.96),
                                 CGPointMake(10.36, 9.73),
                                 CGPointMake(4.3, 10.48),
                                 CGPointMake(-0.2, 13.73)});
      return path;
    case GHOST_IOSCursorShape::TextBeam:
      return [UIBezierPath bezierPathWithRoundedRect:CGRectMake(-1.5, -12.0, 3.0, 24.0)
                                        cornerRadius:1.5];
    case GHOST_IOSCursorShape::Crosshair:
      for (const CGPoint direction : {left, right, up, down}) {
        const CGFloat length = direction.x != 0.0 ? 7.0 : 2.0;
        const CGFloat height = direction.x != 0.0 ? 2.0 : 7.0;
        const CGRect arm = CGRectMake(direction.x * 7.5 - length * 0.5,
                                      direction.y * 7.5 - height * 0.5,
                                      length,
                                      height);
        [path appendPath:[UIBezierPath bezierPathWithRoundedRect:arm cornerRadius:1.0]];
      }
      /* Mark the exact spot. */
      [path appendPath:[UIBezierPath bezierPathWithOvalInRect:CGRectMake(-1.0, -1.0, 2.0, 2.0)]];
      return path;
    case GHOST_IOSCursorShape::Dot:
      return [UIBezierPath bezierPathWithOvalInRect:CGRectMake(-2.5, -2.5, 5.0, 5.0)];
    case GHOST_IOSCursorShape::LeftRight:
      GHOST_IOSCursorAddTriangle(path, left, 1.9);
      GHOST_IOSCursorAddTriangle(path, right, 1.9);
      return path;
    case GHOST_IOSCursorShape::UpDown:
      GHOST_IOSCursorAddTriangle(path, up, 1.9);
      GHOST_IOSCursorAddTriangle(path, down, 1.9);
      return path;
    case GHOST_IOSCursorShape::FourWay:
      for (const CGPoint direction : {left, right, up, down}) {
        GHOST_IOSCursorAddTriangle(path, direction, 4.9);
      }
      return path;
    case GHOST_IOSCursorShape::PointLeft:
      GHOST_IOSCursorAddTriangle(path, left, -4.0);
      return path;
    case GHOST_IOSCursorShape::PointRight:
      GHOST_IOSCursorAddTriangle(path, right, -4.0);
      return path;
    case GHOST_IOSCursorShape::PointUp:
      GHOST_IOSCursorAddTriangle(path, up, -4.0);
      return path;
    case GHOST_IOSCursorShape::PointDown:
      GHOST_IOSCursorAddTriangle(path, down, -4.0);
      return path;
    default:
      return nil;
  }
}

/** Where the action happens on an icon. */
enum class GHOST_IOSCursorHotSpot {
  Center,
  /** The pixel that reaches farthest in that direction: the tip of an eyedropper or finger. */
  TipBottomLeft,
  TipTopLeft,
  /** The middle of a magnifying glass's lens. */
  Lens,
  /** Not the hot-spot: the icon sits beside the arrow. */
  BesideArrow,
};

struct GHOST_IOSCursorSymbol {
  NSString *name;
  CGFloat point_size;
  GHOST_IOSCursorHotSpot hot_spot;
};

/** The SF Symbol for a shape, or a null name for shapes that are only a path. */
static GHOST_IOSCursorSymbol GHOST_IOSCursorSymbolFor(const GHOST_IOSCursorShape shape)
{
  switch (shape) {
    case GHOST_IOSCursorShape::ArrowKnife:
      return {@"scissors", 11.0, GHOST_IOSCursorHotSpot::BesideArrow};
    case GHOST_IOSCursorShape::ArrowBrush:
      return {@"paintbrush.pointed.fill", 11.0, GHOST_IOSCursorHotSpot::BesideArrow};
    case GHOST_IOSCursorShape::ArrowEraser:
      return {@"eraser.fill", 11.0, GHOST_IOSCursorHotSpot::BesideArrow};
    case GHOST_IOSCursorShape::HandOpen:
      return {@"hand.raised.fill", 16.0, GHOST_IOSCursorHotSpot::Center};
    case GHOST_IOSCursorShape::HandClosed:
      /* SF Symbols has no closed hand. Show that the hand holds something by shrinking it. */
      return {@"hand.raised.fill", 13.0, GHOST_IOSCursorHotSpot::Center};
    case GHOST_IOSCursorShape::HandPoint:
      return {@"hand.point.up.left.fill", 16.0, GHOST_IOSCursorHotSpot::TipTopLeft};
    case GHOST_IOSCursorShape::Eyedropper:
      return {@"eyedropper", 17.0, GHOST_IOSCursorHotSpot::TipBottomLeft};
    case GHOST_IOSCursorShape::ZoomIn:
      return {@"plus.magnifyingglass", 16.0, GHOST_IOSCursorHotSpot::Lens};
    case GHOST_IOSCursorShape::ZoomOut:
      return {@"minus.magnifyingglass", 16.0, GHOST_IOSCursorHotSpot::Lens};
    case GHOST_IOSCursorShape::Wait:
      return {@"hourglass", 16.0, GHOST_IOSCursorHotSpot::Center};
    case GHOST_IOSCursorShape::Stop:
      return {@"nosign", 16.0, GHOST_IOSCursorHotSpot::Center};
    default:
      return {nil, 0.0, GHOST_IOSCursorHotSpot::Center};
  }
}

/** Find the opaque pixel of \a image that reaches farthest towards \a direction. */
static CGPoint GHOST_IOSCursorTip(CGImageRef image, const CGPoint direction)
{
  const size_t width = CGImageGetWidth(image);
  const size_t height = CGImageGetHeight(image);
  std::vector<uint8_t> alpha(width * height, 0);
  CGContextRef context = CGBitmapContextCreate(
      alpha.data(), width, height, 8, width, nullptr, kCGImageAlphaOnly);
  if (context == nullptr) {
    return CGPointZero;
  }
  CGContextDrawImage(context, CGRectMake(0.0, 0.0, width, height), image);
  CGContextRelease(context);
  CGPoint tip = CGPointZero;
  CGFloat best = -FLT_MAX;
  for (size_t y = 0; y < height; y++) {
    for (size_t x = 0; x < width; x++) {
      const CGFloat reach = x * direction.x + y * direction.y;
      if (alpha[y * width + x] > 127 && reach > best) {
        best = reach;
        tip = CGPointMake(x + 0.5, y + 0.5);
      }
    }
  }
  return tip;
}

/** Draw a symbol. \param r_frame: Its place around the hot-spot, in points. */
static UIImage *GHOST_IOSCursorSymbolImage(const GHOST_IOSCursorSymbol &symbol,
                                           UIColor *color,
                                           CGRect &r_frame)
{
  UIImageSymbolConfiguration *configuration = [UIImageSymbolConfiguration
      configurationWithPointSize:symbol.point_size
                          weight:UIImageSymbolWeightSemibold];
  UIImage *source = [[UIImage systemImageNamed:symbol.name withConfiguration:configuration]
      imageWithTintColor:color
           renderingMode:UIImageRenderingModeAlwaysOriginal];
  if (source == nil) {
    return nil;
  }
  const CGSize size = source.size;
  UIGraphicsImageRenderer *renderer = [[[UIGraphicsImageRenderer alloc] initWithSize:size]
      autorelease];
  UIImage *image = [renderer imageWithActions:^(UIGraphicsImageRendererContext *) {
    [source drawInRect:CGRectMake(0.0, 0.0, size.width, size.height)];
  }];

  CGPoint hot_spot = CGPointMake(size.width * 0.5, size.height * 0.5);
  switch (symbol.hot_spot) {
    case GHOST_IOSCursorHotSpot::Center:
      break;
    case GHOST_IOSCursorHotSpot::TipBottomLeft:
    case GHOST_IOSCursorHotSpot::TipTopLeft: {
      const CGFloat down = symbol.hot_spot == GHOST_IOSCursorHotSpot::TipBottomLeft ? 1.0 : -1.0;
      hot_spot = GHOST_IOSCursorTip(image.CGImage, CGPointMake(-1.0, down));
      hot_spot.x /= image.scale;
      hot_spot.y /= image.scale;
      break;
    }
    case GHOST_IOSCursorHotSpot::Lens:
      hot_spot = CGPointMake(size.width * 0.42, size.height * 0.42);
      break;
    case GHOST_IOSCursorHotSpot::BesideArrow:
      hot_spot = CGPointMake(-9.5, -13.0);
      break;
  }
  r_frame = CGRectMake(-hot_spot.x, -hot_spot.y, size.width, size.height);
  return image;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name System Pointer
 * \{ */

/** The iPadOS pointer for a shape, or nil if the app has to draw it. */
static UIPointerStyle *GHOST_IOSCursorSystemStyle(const GHOST_IOSCursorShape shape)
{
  switch (shape) {
    case GHOST_IOSCursorShape::Arrow:
    case GHOST_IOSCursorShape::ArrowKnife:
    case GHOST_IOSCursorShape::ArrowBrush:
    case GHOST_IOSCursorShape::ArrowEraser:
      return [UIPointerStyle systemPointerStyle];
    case GHOST_IOSCursorShape::TextBeam:
      return [UIPointerStyle styleWithShape:[UIPointerShape beamWithPreferredLength:24.0
                                                                               axis:UIAxisVertical]
                            constrainedAxes:UIAxisNeither];
    default: {
      UIBezierPath *path = GHOST_IOSCursorPath(shape);
      return path == nil ? nil :
                           [UIPointerStyle styleWithShape:[UIPointerShape shapeWithPath:path]
                                          constrainedAxes:UIAxisNeither];
    }
  }
}

@interface GHOSTIOSPointerStyler : NSObject <UIPointerInteractionDelegate>
/** The style to show, or nil to hide the system pointer. */
@property(nonatomic, retain) UIPointerStyle *style;
/** What #style shows, for tests. Empty while the system pointer is hidden. */
@property(nonatomic, copy) NSString *systemShapeName;
@end

@implementation GHOSTIOSPointerStyler

- (UIPointerStyle *)pointerInteraction:(UIPointerInteraction *)interaction
                        styleForRegion:(UIPointerRegion *)region
{
  (void)interaction;
  (void)region;
  return self.style != nil ? self.style : [UIPointerStyle hiddenPointerStyle];
}

- (void)dealloc
{
  [_style release];
  [_systemShapeName release];
  [super dealloc];
}

@end

/** \} */

/* -------------------------------------------------------------------- */
/** \name Cursor View
 * \{ */

GHOST_IOSCursorBitmap GHOST_IOSCursorBitmap::fromRGBA(const uint8_t *rgba,
                                                      const int size[2],
                                                      const int hot_spot[2],
                                                      const double scale)
{
  GHOST_IOSCursorBitmap bitmap;
  CFDataRef data = CFDataCreate(kCFAllocatorDefault, rgba, CFIndex(size[0]) * size[1] * 4);
  CGDataProviderRef provider = CGDataProviderCreateWithCFData(data);
  CGColorSpaceRef color_space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
  CGImageRef image = CGImageCreate(size[0],
                                   size[1],
                                   8,
                                   32,
                                   size_t(size[0]) * 4,
                                   color_space,
                                   CGBitmapInfo(kCGImageAlphaLast) | kCGBitmapByteOrder32Big,
                                   provider,
                                   nullptr,
                                   true,
                                   kCGRenderingIntentDefault);
  CGColorSpaceRelease(color_space);
  CGDataProviderRelease(provider);
  CFRelease(data);
  bitmap.image = std::shared_ptr<CGImage>(image, CGImageRelease);
  bitmap.size = CGSizeMake(size[0] / scale, size[1] / scale);
  bitmap.hot_spot = CGPointMake(hot_spot[0] / scale, hot_spot[1] / scale);
  return bitmap;
}

class GHOST_IOSCursorView::Impl {
 public:
  explicit Impl(UIView *view) : view_([view retain])
  {
    /* A group, so an arrow and its icon are translucent together. */
    root_ = [[CALayer layer] retain];
    root_.zPosition = 100000.0;
    root_.allowsGroupOpacity = YES;
    root_.hidden = YES;
    shape_layer_ = [[CAShapeLayer layer] retain];
    shape_layer_.contentsScale = UIScreen.mainScreen.scale;
    image_layer_ = [[CALayer layer] retain];
    image_layer_.contentsScale = UIScreen.mainScreen.scale;
    [root_ addSublayer:shape_layer_];
    [root_ addSublayer:image_layer_];
    [view_.layer addSublayer:root_];

    styler_ = [[GHOSTIOSPointerStyler alloc] init];
    styler_.systemShapeName = @"";
    interaction_ = [[UIPointerInteraction alloc] initWithDelegate:styler_];
    [view_ addInteraction:interaction_];
    redraw();
  }

  ~Impl()
  {
    [view_ removeInteraction:interaction_];
    [interaction_ release];
    [styler_ release];
    [root_ removeFromSuperlayer];
    [image_layer_ release];
    [shape_layer_ release];
    [root_ release];
    [view_ release];
  }

  void redraw()
  {
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    UIColor *color = dark_ ? UIColor.blackColor : UIColor.whiteColor;
    UIBezierPath *path = GHOST_IOSCursorPath(shape_);
    shape_layer_.path = path.CGPath;
    shape_layer_.fillColor = color.CGColor;

    const GHOST_IOSCursorSymbol symbol = GHOST_IOSCursorSymbolFor(shape_);
    image_layer_.contents = nil;
    if (shape_ == GHOST_IOSCursorShape::Bitmap && bitmap_.image) {
      image_layer_.contents = (id)bitmap_.image.get();
      image_layer_.frame = CGRectMake(-bitmap_.hot_spot.x,
                                      -bitmap_.hot_spot.y,
                                      bitmap_.size.width,
                                      bitmap_.size.height);
    }
    else if (symbol.name != nil) {
      CGRect frame = CGRectZero;
      UIImage *image = GHOST_IOSCursorSymbolImage(symbol, color, frame);
      image_layer_.contents = (id)image.CGImage;
      image_layer_.frame = frame;
    }

    const bool is_arrow = shape_ <= GHOST_IOSCursorShape::ArrowEraser;
    const GHOST_IOSCursorOpacity &opacity = is_arrow ? arrow_opacity : thin_opacity;
    root_.opacity = shape_ == GHOST_IOSCursorShape::Bitmap ? 1.0f :
                    dark_                                  ? opacity.dark :
                                                             opacity.light;
    /* Simulator tests read these. */
    [root_ setValue:@(GHOST_IOSCursorShape_name(shape_)) forKey:@"blenderCursorShape"];
    [root_ setValue:@(dark_) forKey:@"blenderCursorDark"];
    [CATransaction commit];
  }

  /** \return whether iPadOS shows its own pointer. */
  bool updateSystemPointer(const bool wanted)
  {
    UIPointerStyle *style = nil;
    if (wanted) {
      if (system_shape_ == shape_ && styler_.style != nil) {
        return true;
      }
      style = GHOST_IOSCursorSystemStyle(shape_);
    }
    if (style == nil && styler_.style == nil) {
      return false;
    }
    system_shape_ = shape_;
    styler_.style = style;
    styler_.systemShapeName = style != nil ? @(GHOST_IOSCursorShape_name(shape_)) : @"";
    [interaction_ invalidate];
    return style != nil;
  }

  UIView *view_ = nil;
  CALayer *root_ = nil;
  CAShapeLayer *shape_layer_ = nil;
  CALayer *image_layer_ = nil;
  GHOSTIOSPointerStyler *styler_ = nil;
  UIPointerInteraction *interaction_ = nil;
  GHOST_IOSCursorShape shape_ = GHOST_IOSCursorShape::Arrow;
  /** The shape of the system pointer while #GHOSTIOSPointerStyler.style is set. */
  GHOST_IOSCursorShape system_shape_ = GHOST_IOSCursorShape::Arrow;
  GHOST_IOSCursorBitmap bitmap_;
  bool dark_ = false;
};

GHOST_IOSCursorView::GHOST_IOSCursorView(UIView *view) : impl_(std::make_unique<Impl>(view)) {}

GHOST_IOSCursorView::~GHOST_IOSCursorView() = default;

void GHOST_IOSCursorView::setShape(const GHOST_IOSCursorShape shape,
                                   const GHOST_IOSCursorBitmap &bitmap)
{
  if (shape == impl_->shape_ && bitmap.image == impl_->bitmap_.image) {
    return;
  }
  impl_->shape_ = shape;
  impl_->bitmap_ = bitmap;
  impl_->redraw();
}

void GHOST_IOSCursorView::update(const CGPoint position,
                                 const bool visible,
                                 const bool system_pointer)
{
  const bool system_shown = impl_->updateSystemPointer(visible && system_pointer);
  [CATransaction begin];
  [CATransaction setDisableActions:YES];
  impl_->root_.position = position;
  impl_->root_.hidden = !visible || system_shown;
  [CATransaction commit];
}

bool GHOST_IOSCursorView::drawn() const
{
  return !impl_->root_.hidden;
}

bool GHOST_IOSCursorView::dark() const
{
  return impl_->dark_;
}

void GHOST_IOSCursorView::setBackdrop(const float backdrop_luminance)
{
  const bool dark = GHOST_IOSCursorShape_wantsDark(impl_->dark_, backdrop_luminance);
  if (dark == impl_->dark_) {
    return;
  }
  impl_->dark_ = dark;
  impl_->redraw();
}

/** \} */
