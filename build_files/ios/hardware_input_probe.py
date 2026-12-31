# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe real Blender input and tool outcomes on a dedicated test simulator.

The launcher supplies PROBE_DIRECTORY in this script's globals. Input enters
through SimulatorKit HID, never through Blender's operator or event simulation.
"""
import json
import os
from pathlib import Path
import time
import traceback

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

folder = Path(PROBE_DIRECTORY)
folder.mkdir(parents=True, exist_ok=True)
window = bpy.context.window_manager.windows[0]
input_window = window
events = []
ticks = 0
double_clicks = 0
stall_seconds = 0
pointer = None
case = 'cube'
number_field = False
bpy.context.preferences.view.show_splash = False
performance = dict(cpu_count=os.cpu_count(), thread_mode=bpy.context.scene.render.threads_mode,
                   render_threads=bpy.context.scene.render.threads,
                   cycles=bpy.app.build_options.cycles,
                   cycles_device=bpy.context.scene.cycles.device)
try:
    import _cycles
    performance['cycles_devices'] = list(_cycles.available_devices('METAL'))
    performance['compute_device_type'] = bpy.context.preferences.addons['cycles'].preferences.compute_device_type
except Exception as error:
    performance['device_error'] = str(error)


class INPUT_PT_sidebar(bpy.types.Panel):
    bl_label = 'Mouse input regression'
    bl_idname = 'INPUT_PT_sidebar'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Mouse test'

    def draw(self, context):
        if number_field:
            # A tall field covers the sidebar click target used by the other fixtures.
            row = self.layout.row()
            row.scale_y = 5
            row.prop(context.scene, 'frame_end')
        for index in range(60):
            self.layout.prop(context.preferences.inputs, 'use_emulate_numpad',
                             text=f'Preference {index + 1}')


def view_context():
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return area, region


def setup(kind):
    global case, events
    case = kind
    events = []
    area, region = view_context()
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    if kind == 'pose':
        obj = bpy.data.objects.get('Input test armature')
        if obj is None:
            bpy.ops.object.armature_add()
            obj = bpy.context.object
            obj.name = 'Input test armature'
        obj.select_set(True)
        obj.show_in_front = True
        window.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='POSE')
        bone = obj.data.bones[0]
        obj.pose.bones[0].select = True
        obj.data.bones.active = bone
        obj.pose.bones[0].location = (0, 0, 0)
    else:
        obj = bpy.data.objects['Cube']
        obj.select_set(True)
        window.view_layer.objects.active = obj
        obj.location = (0, 0, 0)
        obj.rotation_euler = (0, 0, 0)
        obj.scale = (1, 1, 1)
    bpy.data.objects['Cube'].hide_set(kind == 'pose')
    armature = bpy.data.objects.get('Input test armature')
    if armature:
        armature.hide_set(kind != 'pose')
    space = area.spaces.active
    space.shading.type = 'SOLID'
    space.show_region_ui = False
    space.region_3d.view_perspective = 'ORTHO'
    space.region_3d.view_rotation = Quaternion((1, 0, 0, 0))
    space.region_3d.view_location = (0, 0, 0)
    space.region_3d.view_distance = 10
    space.show_gizmo = True
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.wm.tool_set_by_id(name='builtin.move')
    area.tag_redraw()


class INPUT_OT_probe(bpy.types.Operator):
    bl_idname = 'wm.ios_input_probe'
    bl_label = 'iOS input regression observer'

    def modal(self, context, event):
        global pointer, stall_seconds
        pointer = [event.mouse_x, event.mouse_y]
        if event.type not in {'TIMER', 'TIMER_REPORT'}:
            events.append(dict(t=time.monotonic(), type=event.type, value=event.value, x=event.mouse_x,
                               y=event.mouse_y, shift=event.shift, ctrl=event.ctrl,
                               alt=event.alt, oskey=event.oskey))
            del events[:-150]
        if stall_seconds and event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            # Stand in for a heavy scene that takes a while to redraw after a click.
            seconds, stall_seconds = stall_seconds, 0
            time.sleep(seconds)
        return {'PASS_THROUGH'}

    def invoke(self, context, event):
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}


class INPUT_OT_double_click(bpy.types.Operator):
    bl_idname = 'wm.ios_input_double_click'
    bl_label = 'Count double-clicks'

    def execute(self, context):
        global double_clicks
        double_clicks += 1
        return {'FINISHED'}


def sample_impl():
    global ticks, input_window, number_field, stall_seconds
    ticks += 1
    command = folder / 'command.json'
    if command.exists():
        options = json.loads(command.read_text())
        command.unlink()
        if 'setup' in options:
            setup(options['setup'])
        if 'orbit_method' in options:
            bpy.context.preferences.inputs.view_rotate_method = options['orbit_method']
        if 'scroll_direction' in options:
            bpy.context.preferences.inputs.touchpad_scroll_direction = options['scroll_direction']
        if 'stall' in options:
            stall_seconds = options['stall']
        if 'warp' in options:
            window.cursor_warp(*options['warp'])
        if options.get('sidebar'):
            area, _ = view_context()
            area.spaces.active.show_region_ui = True
            area.tag_redraw()
        if options.get('sidebar_category'):
            area, _ = view_context()
            next(r for r in area.regions if r.type == 'UI').active_panel_category = 'Mouse test'
            area.tag_redraw()
        if options.get('number_field'):
            number_field = True
            view_context()[0].tag_redraw()
        if 'tool' in options:
            area, region = view_context()
            if options['tool'].startswith('builtin.knife') and bpy.context.object.mode != 'EDIT':
                bpy.ops.object.mode_set(mode='EDIT')
            with bpy.context.temp_override(window=window, area=area, region=region):
                bpy.ops.wm.tool_set_by_id(name=options['tool'])
        if 'cursor' in options:
            window.cursor_modal_set(options['cursor'])
        if 'background' in options:
            space = view_context()[0].spaces.active
            space.shading.background_type = 'VIEWPORT'
            space.shading.background_color = [options['background']] * 3
            space.overlay.show_overlays = False
        if options.get('preferences'):
            bpy.context.preferences.active_section = 'INPUT'
            bpy.ops.screen.userpref_show('INVOKE_DEFAULT')
            input_window = next(w for w in bpy.context.window_manager.windows if w != window)
            prefs_area = next(a for a in input_window.screen.areas if a.type == 'PREFERENCES')
            prefs_region = next(r for r in prefs_area.regions if r.type == 'WINDOW')
            with bpy.context.temp_override(window=input_window, area=prefs_area, region=prefs_region):
                bpy.ops.wm.ios_input_probe('INVOKE_DEFAULT')
        if options.get('file_browser'):
            bpy.ops.wm.open_mainfile('INVOKE_DEFAULT')
        if options.get('close_window'):
            with bpy.context.temp_override(window=input_window):
                bpy.ops.wm.window_close()
        if options.get('cycles'):
            bpy.context.scene.render.engine = 'CYCLES'
            bpy.context.scene.cycles.preview_samples = 1
            bpy.context.scene.cycles.use_preview_denoising = False
            view_context()[0].spaces.active.shading.type = 'RENDERED'
        if options.get('graph_editor'):
            next(a for a in window.screen.areas if a.type == 'DOPESHEET_EDITOR').type = 'GRAPH_EDITOR'
        if options.get('clear'):
            events.clear()
    area, region = view_context()
    view = area.spaces.active.region_3d
    origin = location_3d_to_region_2d(region, view, Vector((0, 0, 0)))
    obj = window.view_layer.objects.active
    location = list(obj.pose.bones[0].location if obj.mode == 'POSE' else obj.location)
    if len(bpy.context.window_manager.windows) == 1:
        input_window = bpy.context.window_manager.windows[0]
    state = dict(t=time.time(), pid=os.getpid(), ticks=ticks, case=case,
                 width=input_window.width, height=input_window.height,
                 pointer=pointer, events=events, location=location, mode=obj.mode,
                 object_rotation=list(obj.rotation_euler), object_scale=list(obj.scale),
                 rotation=list(view.view_rotation), distance=view.view_distance,
                 view_location=list(view.view_location),
                 origin=[region.x + origin.x, region.y + origin.y],
                 region=[region.x, region.y, region.width, region.height])
    sidebar = next((r for r in area.regions if r.type == 'UI' and r.width > 1), None)
    state['sidebar'] = ([sidebar.x, sidebar.y, sidebar.width, sidebar.height] if sidebar else None)
    state['sidebar_view'] = list(sidebar.view2d.region_to_view(0, 0)) if sidebar else None
    state['double_clicks'] = double_clicks
    state['checkbox'] = bpy.context.preferences.inputs.use_emulate_numpad
    state['performance'] = performance
    state['window_count'] = len(bpy.context.window_manager.windows)
    state['render_engine'] = bpy.context.scene.render.engine
    state['shading_type'] = area.spaces.active.shading.type
    state['frame_current'] = bpy.context.scene.frame_current
    state['frame_end'] = bpy.context.scene.frame_end
    state['areas'] = [[a.type, a.x, a.y, a.width, a.height] for a in window.screen.areas]
    timeline_area = next((a for a in window.screen.areas
                          if a.type in {'DOPESHEET_EDITOR', 'GRAPH_EDITOR'}), None)
    timeline = next((r for r in timeline_area.regions if r.type == 'WINDOW'), None) if timeline_area else None
    state['timeline'] = ([timeline.x, timeline.y, timeline.width, timeline.height] if timeline else None)
    state['timeline_view'] = list(timeline.view2d.region_to_view(0, 0)) if timeline else None
    temporary = folder / 'state.new'
    temporary.write_text(json.dumps(state))
    temporary.replace(folder / 'state.json')
    return .05


def sample():
    try:
        return sample_impl()
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc())
        return None


def start():
    setup('cube')
    bpy.utils.register_class(INPUT_OT_probe)
    bpy.utils.register_class(INPUT_PT_sidebar)
    # Modal operators see a double-click as a press, so count it through a keymap.
    bpy.utils.register_class(INPUT_OT_double_click)
    keymap = bpy.context.window_manager.keyconfigs.addon.keymaps.new('3D View', space_type='VIEW_3D')
    keymap.keymap_items.new('wm.ios_input_double_click', 'LEFTMOUSE', 'DOUBLE_CLICK')
    area, region = view_context()
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.wm.ios_input_probe('INVOKE_DEFAULT')
    bpy.app.timers.register(sample)


bpy.app.timers.register(start, first_interval=1)
