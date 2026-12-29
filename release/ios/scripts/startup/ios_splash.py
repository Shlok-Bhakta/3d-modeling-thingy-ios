# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""
Add the finger control choice and the user guide link to Blender's splash screen on iOS.

`creator_ios.cmake` installs this next to Blender's own startup scripts, so the splash menus
themselves stay as they are upstream.
"""

import bpy
from bpy.props import EnumProperty

import _ios_touch_mode

# The same page as the Help key in `GHOST_IOSModifierBelt.mm`.
GUIDE_URL = "https://shlok-bhakta.github.io/3d-modeling-thingy-ios/"


def _finger_controls_get(_self):
    return int(_ios_touch_mode.enabled())


def _finger_controls_set(_self, value):
    _ios_touch_mode.set_enabled(bool(value))


def _guide_link(layout):
    layout.operator("wm.url_open", text="How to Use This App", icon='URL').url = GUIDE_URL


def _quick_setup_column(layout):
    split = layout.split(factor=0.20)  # The same margins as Quick Setup.
    split.label()
    return split.split(factor=0.73).column()


def _draw_finger_controls(self, context):
    col = _quick_setup_column(self.layout)
    col.use_property_split = True
    col.use_property_decorate = False
    col.row().prop(context.window_manager, "ios_finger_controls", expand=True)


def _draw_quick_setup_guide(self, _context):
    _guide_link(_quick_setup_column(self.layout))


def _draw_splash(self, _context):
    _guide_link(self.layout)
    self.layout.separator()


def register():
    bpy.types.WindowManager.ios_finger_controls = EnumProperty(
        name="Finger",
        items=(
            ('CURSOR', "Cursor", "Drag to move a cursor, then tap anywhere to click. Best for small targets"),
            ('TOUCH', "Touch", "Tap and drag things directly"),
        ),
        get=_finger_controls_get,
        set=_finger_controls_set,
        options={'SKIP_SAVE'},
    )
    bpy.types.WM_MT_splash_quick_setup.prepend(_draw_finger_controls)
    bpy.types.WM_MT_splash_quick_setup.append(_draw_quick_setup_guide)
    bpy.types.WM_MT_splash.append(_draw_splash)


def unregister():
    bpy.types.WM_MT_splash.remove(_draw_splash)
    bpy.types.WM_MT_splash_quick_setup.remove(_draw_quick_setup_guide)
    bpy.types.WM_MT_splash_quick_setup.remove(_draw_finger_controls)
    del bpy.types.WindowManager.ios_finger_controls
