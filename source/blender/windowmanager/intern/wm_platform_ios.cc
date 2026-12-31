/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "BKE_appdir.hh"
#include "BKE_blendfile.hh"
#include "BKE_context.hh"
#include "BKE_global.hh"
#include "BKE_main.hh"
#include "BKE_preferences.h"
#include "BLI_fileops.hh"
#include "BLI_listbase.hh"
#include "BLI_path_utils.hh"
#include "BLI_rect.hh"
#include "BLI_string.hh"
#include "BLI_timer.hh"
#include "BLI_utildefines.hh"
#include "BPY_extern_run.hh"
#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"
#include "DNA_windowmanager_types.h"
#include "WM_api.hh"

#include "UI_interface.hh"
#include "interface_intern.hh"

#include <algorithm>
#include <cstdint>
#include <optional>
#include <string>

/* `GHOST_IOSTouchMode.hh`, which is private to GHOST. */
void GHOST_IOSTouchMode_setSetup(bool (*button_at)(double x, double y));

namespace blender {

/**
 * iPadOS scrolls naturally unless the user turns that off, and UIKit does not say which it uses.
 * Touchpad Scroll Direction defaults to Traditional, which reverses trackpad orbit and panning on
 * most iPads. Switch it to Natural once, then keep whatever the user picks afterwards.
 *
 * iOS usually ends Blender without a normal quit, so preferences are not saved on exit. Save
 * now, and only mark the change as done once the preferences are on disk.
 *
 * Until this version has saved preferences, only change the value in memory. Writing them would
 * hide Quick Setup's Load Previous Settings after an app update; Quick Setup saves the value
 * when the user continues.
 */
static void wm_init_ios_trackpad_scroll_direction()
{
  const std::optional<std::string> config_dir = BKE_appdir_folder_id_create(BLENDER_USER_CONFIG,
                                                                            nullptr);
  if (!config_dir) {
    return;
  }
  char marker[FILE_MAX];
  BLI_path_join(marker, sizeof(marker), config_dir->c_str(), "ios_trackpad_scroll_direction");
  if (BLI_exists(marker)) {
    return;
  }
  if (U.trackpad_scroll_direction != USER_TRACKPAD_SCROLL_DIR_NATURAL) {
    U.trackpad_scroll_direction = USER_TRACKPAD_SCROLL_DIR_NATURAL;
    /* Factory startup must not overwrite the saved preferences. */
    if (G.background || (G.f & G_FLAG_USERPREF_NO_SAVE_ON_EXIT)) {
      return;
    }
    char userpref[FILE_MAX];
    BLI_path_join(userpref, sizeof(userpref), config_dir->c_str(), BLENDER_USERPREF_FILE);
    if (!BLI_exists(userpref)) {
      return;
    }
    if (!BKE_blendfile_userdef_write_all(nullptr)) {
      return;
    }
  }
  BLI_file_touch(marker);
}

/**
 * The app is not Blender and must not show Blender's splash artwork and logo. Point the
 * existing `BLENDER_CUSTOM_SPLASH` override at the app's own image, installed by
 * `creator_ios.cmake`. The splash opens after this runs. An explicit override still wins.
 */
static bool wm_ios_splash_needs_compact_image()
{
  const wmWindowManager *wm = static_cast<const wmWindowManager *>(G_MAIN->wm.first());
  const wmWindow *win = wm ? static_cast<const wmWindow *>(wm->windows.first()) : nullptr;
  if (win == nullptr) {
    return false;
  }
  /* `wm_block_splash_create` sizes the image by its width. Quick Setup needs up to 13 rows more. */
  const int2 window_size = WM_window_native_pixel_size(win);
  const float width = std::min(ui::style_get_dpi()->widget.points * 45 * UI_SCALE_FAC,
                               window_size.x * 0.7f);
  return width * 0.36f + UI_UNIT_Y * 13 > window_size.y;
}

static void wm_init_ios_splash_image()
{
  const std::optional<std::string> datafiles = BKE_appdir_folder_id(BLENDER_DATAFILES, "ios");
  if (!datafiles) {
    return;
  }
  char splash[FILE_MAX];
  /* The full image pushes Quick Setup's Continue button off the shortest iPhone screens. */
  BLI_path_join(splash,
                sizeof(splash),
                datafiles->c_str(),
                wm_ios_splash_needs_compact_image() ? "splash_compact.png" : "splash.png");
  if (BLI_exists(splash)) {
    BLI_setenv_if_new("BLENDER_CUSTOM_SPLASH", splash);
  }
}

static bool wm_ios_popup_is_open(const wmWindowManager *wm)
{
  for (const wmWindow &win : wm->windows) {
    const bScreen *screen = WM_window_get_active_screen(&win);
    for (const ARegion &region : screen->regionbase) {
      if (region.regiontype == RGN_TYPE_TEMPORARY) {
        return true;
      }
    }
  }
  return false;
}

/** Whether Quick Setup, or a menu opened from it, has a button here. */
static bool wm_ios_setup_button_at(const double x, const double y)
{
  const wmWindowManager *wm = static_cast<const wmWindowManager *>(G_MAIN->wm.first());
  const wmWindow *win = wm ? static_cast<const wmWindow *>(wm->windows.first()) : nullptr;
  if (win == nullptr) {
    return false;
  }
  /* Blender counts from the bottom. */
  const int2 position(int(x), WM_window_native_pixel_size(win).y - 1 - int(y));
  rcti rect;
  BLI_rcti_init(&rect, position.x, position.x + 1, position.y, position.y + 1);
  for (const ARegion &region : WM_window_get_active_screen(win)->regionbase) {
    if (region.regiontype != RGN_TYPE_TEMPORARY) {
      continue;
    }
    /* The splash picture is a button too, but pressing it does nothing. */
    const ui::Button *but = ui::region_but_find_rect_over(&region, &rect);
    if (but != nullptr && but->type != ui::ButtonType::Image) {
      return true;
    }
  }
  return false;
}

static double wm_ios_setup_touch_poll(uintptr_t /*uuid*/, void * /*user_data*/)
{
  /* Continue saves the preferences and keeps the splash open, Esc only closes it. */
  const wmWindowManager *wm = static_cast<const wmWindowManager *>(G_MAIN->wm.first());
  if (wm && !bke::preferences::exists() && wm_ios_popup_is_open(wm)) {
    return 0.1;
  }
  GHOST_IOSTouchMode_setSetup(nullptr);
  return -1.0;
}

/**
 * In cursor mode a tap clicks at the cursor, so a new user's tap on Quick Setup's buttons,
 * including the one that turns the cursor off, would miss. Let taps press them while it is open.
 * `ios_splash.py` draws the choice.
 */
static void wm_init_ios_setup_touch()
{
  /* The same conditions as `wm_init_splash_show_on_startup_check` and the splash's Quick Setup.
   * Factory startup is for tests, which rely on the stored choice. */
  if (G.background || (G.f & G_FLAG_USERPREF_NO_SAVE_ON_EXIT) ||
      (U.uiflag & USER_SPLASH_DISABLE) || bke::preferences::exists())
  {
    return;
  }
  GHOST_IOSTouchMode_setSetup(wm_ios_setup_button_at);
  BLI_timer_register(reinterpret_cast<uintptr_t>(wm_ios_setup_touch_poll),
                     wm_ios_setup_touch_poll,
                     nullptr,
                     nullptr,
                     1.0,
                     true);
}

static void wm_init_ios_cycles_smoke(bContext *C)
{
  const char *requested_device = BLI_getenv("BLENDER_IOS_CYCLES_SMOKE");
  if (requested_device == nullptr) {
    return;
  }
  const bool use_metal = STREQ(requested_device, "METAL");

  /* Run only after startup scripts have registered the Cycles render engine. This exercises the
   * embedded module, CPU-device discovery, scene synchronization, TBB task runtime, CPU kernels,
   * and image output rather than treating a successful import as render acceptance. */
  const bool ok = BPY_run_string_exec(
      C,
      nullptr,
      "import bpy, _cycles, os, tempfile\n"
      "_ios_cycles_target = ('METAL' if "
      "os.environ.get('BLENDER_IOS_CYCLES_SMOKE', '').upper() == 'METAL' else 'CPU')\n"
      "_ios_cycles_devices = _cycles.available_devices("
      "_ios_cycles_target if _ios_cycles_target == 'METAL' else 'NONE')\n"
      "assert any(device[1] == _ios_cycles_target for device in _ios_cycles_devices), "
      "_ios_cycles_devices\n"
      "_ios_cycles_scene = bpy.context.scene\n"
      "_ios_cycles_preferences = None\n"
      "_ios_cycles_previous_compute_type = None\n"
      "_ios_cycles_previous_device_uses = []\n"
      "if _ios_cycles_target == 'METAL':\n"
      "    _ios_cycles_preferences = bpy.context.preferences.addons['cycles'].preferences\n"
      "    _ios_cycles_previous_compute_type = _ios_cycles_preferences.compute_device_type\n"
      "    _ios_cycles_preferences.compute_device_type = 'METAL'\n"
      "    _ios_cycles_metal_devices = _ios_cycles_preferences.get_devices_for_type('METAL')\n"
      "    _ios_cycles_previous_device_uses = [(device, device.use) "
      "for device in _ios_cycles_metal_devices]\n"
      "    for device in _ios_cycles_metal_devices:\n"
      "        device.use = (device.type == 'METAL')\n"
      "_ios_cycles_previous = (\n"
      "    _ios_cycles_scene.render.engine,\n"
      "    _ios_cycles_scene.render.resolution_x,\n"
      "    _ios_cycles_scene.render.resolution_y,\n"
      "    _ios_cycles_scene.render.resolution_percentage,\n"
      "    _ios_cycles_scene.render.filepath,\n"
      "    _ios_cycles_scene.render.image_settings.file_format,\n"
      "    _ios_cycles_scene.cycles.device,\n"
      "    _ios_cycles_scene.cycles.samples,\n"
      "    _ios_cycles_scene.cycles.use_adaptive_sampling,\n"
      "    _ios_cycles_scene.cycles.use_denoising,\n"
      ")\n"
      "_ios_cycles_path = os.path.join(tempfile.gettempdir(), 'blender-ios-cycles-smoke.png')\n"
      "try:\n"
      "    _ios_cycles_scene.render.engine = 'CYCLES'\n"
      "    _ios_cycles_scene.cycles.device = "
      "('GPU' if _ios_cycles_target == 'METAL' else 'CPU')\n"
      "    _ios_cycles_scene.cycles.samples = 1\n"
      "    _ios_cycles_scene.cycles.use_adaptive_sampling = False\n"
      "    _ios_cycles_scene.cycles.use_denoising = False\n"
      "    _ios_cycles_scene.render.resolution_x = 8\n"
      "    _ios_cycles_scene.render.resolution_y = 8\n"
      "    _ios_cycles_scene.render.resolution_percentage = 100\n"
      "    _ios_cycles_scene.render.filepath = _ios_cycles_path\n"
      "    _ios_cycles_scene.render.image_settings.file_format = 'PNG'\n"
      "    assert bpy.ops.render.render(write_still=True) == {'FINISHED'}\n"
      "    assert os.path.getsize(_ios_cycles_path) > 64\n"
      "finally:\n"
      "    if os.path.exists(_ios_cycles_path):\n"
      "        os.remove(_ios_cycles_path)\n"
      "    (_ios_cycles_scene.render.engine,\n"
      "     _ios_cycles_scene.render.resolution_x,\n"
      "     _ios_cycles_scene.render.resolution_y,\n"
      "     _ios_cycles_scene.render.resolution_percentage,\n"
      "     _ios_cycles_scene.render.filepath,\n"
      "     _ios_cycles_scene.render.image_settings.file_format,\n"
      "     _ios_cycles_scene.cycles.device,\n"
      "     _ios_cycles_scene.cycles.samples,\n"
      "     _ios_cycles_scene.cycles.use_adaptive_sampling,\n"
      "     _ios_cycles_scene.cycles.use_denoising) = _ios_cycles_previous\n"
      "    for device, previous_use in _ios_cycles_previous_device_uses:\n"
      "        device.use = previous_use\n"
      "    if _ios_cycles_preferences is not None:\n"
      "        _ios_cycles_preferences.compute_device_type = _ios_cycles_previous_compute_type\n"
      "    if _ios_cycles_target == 'METAL':\n"
      "        del _ios_cycles_metal_devices\n"
      "del _ios_cycles_devices, _ios_cycles_path, _ios_cycles_previous, _ios_cycles_scene\n"
      "del _ios_cycles_preferences, _ios_cycles_previous_compute_type\n"
      "del _ios_cycles_previous_device_uses\n"
      "del _ios_cycles_target\n");

  if (ok) {
    fprintf(stderr,
            "BLENDER_IOS_CYCLES_READY=%s-render\n",
            use_metal ? "metal" : "cpu");
  }
  else {
    fprintf(stderr, "BLENDER_IOS_CYCLES_FAILED\n");
  }
}

void wm_init_ios_after_homefile(bContext *C)
{
  wm_init_ios_trackpad_scroll_direction();
  wm_init_ios_splash_image();
  wm_init_ios_setup_touch();
  wm_init_ios_cycles_smoke(C);
}

}  // namespace blender
