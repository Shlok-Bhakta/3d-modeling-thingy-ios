#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run real mouse HID through UIKit/GameController and assert Blender outcomes."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import plistlib
import signal
import tempfile
import subprocess
import time


HERE = Path(__file__).resolve().parent
CASES = ('middle', 'gizmos', 'touch', 'keyboard', 'pan', 'zoom', 'wheel', 'wheel-shift',
         'wheel-ctrl', 'wheel-shift-ctrl', 'wheel-alt', 'cursor', 'cursor-load', 'click',
         'cursor-shape', 'touch-cursor',
         'sidebar', 'preferences', 'idle', 'button-chord', 'text-return', 'area-resize',
         'touch-orbit-direction', 'child-escape', 'touch-mode', 'touch-fast-drag',
         'layout-german', 'layout-french', 'layout-dvorak', 'layout-russian')
# #89: iOS's name for each hardware layout, and the HID usage of the key that carries each label.
# Russian has no Latin letters, so its keys act as the US key in the same position.
LAYOUTS = {
    'layout-german': ('German', dict(g=0x0a, y=0x1d, z=0x1c, minus=0x38)),
    'layout-french': ('French', dict(g=0x0a, y=0x1c, z=0x1a, minus=0x2e)),
    'layout-dvorak': ('Dvorak', dict(g=0x18, y=0x17, z=0x38, minus=0x34)),
    'layout-russian': ('Russian', dict(g=0x0a, y=0x1c, z=0x1d, minus=0x2d)),
}
RUSSIAN_LABELS = dict(g='п', y='н', z='я', minus='-')
# With the finger cursor, two-finger gestures act on the editor under the cursor by design. This
# case reproduces the TestFlight report that asks for them to act under the fingers instead,
# which is what touch mode does.
OPT_IN_CASES = ('touch-orbit-cursor',)
TOUCH_CASES = {'touch', 'touch-cursor', 'touch-fast-drag', 'touch-mode', 'touch-orbit-cursor',
               'touch-orbit-direction'}


def run(*args, **kwargs):
    result = subprocess.run(list(map(str, args)), text=True, capture_output=True, **kwargs)
    if result.returncode:
        raise RuntimeError(f'{args[:3]} failed ({result.returncode}):\n' +
                           result.stdout + result.stderr)
    return result


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return None


def wait_for(predicate, description, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.05)
    raise RuntimeError(f'timed out waiting for {description}')


def window_to_touch(point, width, height):
    """Map a Blender window pixel (origin bottom left) to a normalized HID touch point."""
    return [point[0] / width, 1 - point[1] / height]


def two_finger_drag(center, width, height, dy, steps=12, spread=60):
    """Two parallel fingers around a window pixel, dragged vertically by dy pixels."""
    def contacts(offset):
        return [window_to_touch((center[0] + dx, center[1] + offset), width, height)
                for dx in (-spread / 2, spread / 2)]
    events = [dict(points=contacts(0), phase=1, wait=.1)]
    events += [dict(points=contacts(dy * (i + 1) / steps), phase=6, wait=.03) for i in range(steps)]
    events += [dict(points=contacts(dy), phase=2, wait=.05)]
    return events


def finger_tap(point, width, height):
    # The HID helper waits before each event.
    contact = [window_to_touch(point, width, height)]
    return [dict(points=contact, phase=1, wait=.1), dict(points=contact, phase=2, wait=.06)]


def finger_drag(start, end, width, height, steps=12):
    at = lambda t: [window_to_touch([a + (b - a) * t for a, b in zip(start, end)], width, height)]
    return ([dict(points=at(0), phase=1, wait=.1)] +
            [dict(points=at((i + 1) / steps), phase=6, wait=.03) for i in range(steps)] +
            [dict(points=at(1), phase=2, wait=.1)])


def vertical_border(areas, left_type='VIEW_3D'):
    """Return the window point on the vertical edge between an area and its right neighbor."""
    left = next(a for a in areas if a[0] == left_type)
    _, x, y, width, height = left
    edge = x + width
    neighbors = [a for a in areas if a is not left and abs(a[1] - edge) <= 20 and
                 a[2] < y + height and a[2] + a[4] > y]
    if not neighbors:
        raise RuntimeError(f'no area touches the right edge of {left_type}: {areas}')
    right = max(neighbors, key=lambda a: a[4])
    top = min(y + height, right[2] + right[4])
    bottom = max(y, right[2])
    return [int((edge + right[1]) / 2), int((top + bottom) / 2)]


def horizontal_border(areas, upper_type='VIEW_3D'):
    """Return the window point on the edge between an area and the one below it."""
    upper = next(a for a in areas if a[0] == upper_type)
    _, x, y, width, _height = upper
    lower = next((a for a in areas if a is not upper and abs(a[2] + a[4] - y) <= 20 and
                  a[1] < x + width and a[1] + a[3] > x), None)
    if lower is None:
        raise RuntimeError(f'no area touches the bottom edge of {upper_type}: {areas}')
    return [int(x + width / 2), int((y + lower[2] + lower[4]) / 2)]


# What the cursor has to look like for each toolbar tool. Knife and brush keep the arrow, whose tip
# is where the tool acts, and add an icon.
# The knife enters Edit Mode, where Blender asks for a crosshair unless the tool has its own cursor.
TOOL_SHAPES = (('builtin.annotate', 'arrow-brush'), ('builtin.annotate_eraser', 'arrow-eraser'),
               ('builtin.cursor', 'arrow'), ('builtin.knife', 'arrow-knife'),
               ('builtin.select_box', 'crosshair'))

# Every cursor Blender can ask for. Pictures of its own have no iPadOS counterpart.
BLENDER_CURSORS = {
    'DEFAULT': 'arrow', 'WAIT': 'wait', 'CROSSHAIR': 'crosshair', 'MOVE_X': 'left-right',
    'MOVE_Y': 'up-down', 'KNIFE': 'arrow-knife', 'TEXT': 'text-beam', 'PAINT_BRUSH': 'arrow-brush',
    'PAINT_CROSS': 'crosshair', 'DOT': 'dot', 'ERASER': 'arrow-eraser', 'HAND': 'hand-open',
    'HAND_POINT': 'hand-point', 'HAND_CLOSED': 'hand-closed', 'SCROLL_X': 'left-right',
    'SCROLL_Y': 'up-down', 'SCROLL_XY': 'four-way', 'EYEDROPPER': 'eyedropper',
    'PICK_AREA': 'bitmap', 'STOP': 'stop', 'COPY': 'arrow', 'CROSS': 'crosshair',
    'MUTE': 'bitmap', 'ZOOM_IN': 'zoom-in', 'ZOOM_OUT': 'zoom-out',
}


def vertical_wheel_reports(before, samples):
    reports = {}
    for sample in samples:
        # GameController's raw scroll axes rotate with the device. UIKit already
        # delivers view-oriented scrolling; normalize this independent observer
        # to the scene orientation before comparing it with Blender's events.
        axis, sign = {1: ('y', 1), 2: ('y', -1), 3: ('x', -1), 4: ('x', 1)}[
            sample['platform'].get('interface_orientation', 1)]
        for report in sample['platform'].get('scroll_events', []):
            if report['time'] >= before['t'] and report[axis] != 0:
                reports[report['sequence']] = report[axis] * sign
    return list(reports.values())


def assert_wheel_zoom(before, after, samples, expected_reports=3):
    wheel_y = vertical_wheel_reports(before, samples)
    if len(wheel_y) != expected_reports:
        raise RuntimeError(f'OS received {len(wheel_y)} of {expected_reports} wheel reports; invalid HID setup')
    # The OS may invert physical scroll deltas for Natural Scrolling. Check the
    # delivered delta, then let Blender's ordinary wheel keymap control zoom.
    direction = 1 if wheel_y[0] > 0 else -1
    assert all(y * direction > 0 for y in wheel_y), 'fixture mixed wheel directions'
    assert (after['distance'] - before['distance']) * direction < -.01, \
        'plain mouse wheel did not zoom in the expected direction'
    assert before['rotation'] == after['rotation'], 'plain mouse wheel rotated the viewport'
    assert before['view_location'] == after['view_location'], 'plain mouse wheel panned the viewport'
    event_type = 'WHEELUPMOUSE' if direction > 0 else 'WHEELDOWNMOUSE'
    wheel_events = [e['type'] for e in after['events'] if e['type'].startswith('WHEEL')]
    assert wheel_events == [event_type] * expected_reports, \
        'each wheel tick must arrive once as a native Blender wheel event'
    assert not any(e['type'] == 'TRACKPADPAN' for e in after['events']), \
        'mouse wheel also generated trackpad scrolling'
    assert before['pointer'] == after['pointer'], 'wheel moved the cursor'


def assert_modified_wheel(before, after, samples, modifiers):
    reports = vertical_wheel_reports(before, samples)
    if len(reports) != 1:
        raise RuntimeError('OS did not deliver exactly one vertical wheel report; invalid HID setup')
    wheel = [e for e in after['events'] if e['type'].startswith('WHEEL')]
    assert len(wheel) == 1, 'modified wheel did not deliver exactly one wheel event'
    expected_type = 'WHEELUPMOUSE' if reports[0] > 0 else 'WHEELDOWNMOUSE'
    assert wheel[0]['type'] == expected_type, 'modifier changed the wheel axis or direction'
    for flag in ('shift', 'ctrl', 'alt', 'oskey'):
        assert bool(wheel[0][flag]) == (flag in modifiers), f'{flag} was incorrect on the wheel event'


def assert_layout_keys(case, after, samples):
    """G, Y, 1, -, Enter then G, Z, 1, Enter, typed by label, must move to Y -1 and Z +1."""
    layout, usages = LAYOUTS[case]
    labels = RUSSIAN_LABELS if case == 'layout-russian' else dict(g='g', y='y', z='z', minus='-')
    platform = samples[-1]['platform']
    assert not platform.get('layout_error'), f"invalid fixture: {platform['layout_error']}"
    typed = {press['usage']: press['label'] for press in platform['key_presses']}
    expected = {usage: labels[name] for name, usage in usages.items()}
    assert {usage: typed.get(usage) for usage in expected} == expected, \
        f'invalid fixture: iOS did not apply the {layout} layout: {typed}'
    location = [round(value, 3) for value in after['location']]
    assert location == [0, -1, 1], \
        f'{layout}: keys labelled G, Y, -, Z moved the object to {location}, not [0, -1, 1]'


def headed_simulator_available():
    """Xcode 27.3 ships DeviceHub instead of Simulator.app, and DeviceHub does not provide the
    accessory service that delivers a held Alt with wheel events."""
    developer = Path(run('xcode-select', '-p').stdout.strip())
    return (developer / 'Applications' / 'Simulator.app').is_dir()


def exercise(app: Path, device: str, output: Path, case, kind, method, skip_install=False,
             record=False, wheel_delta=1, wheel_reports=3, modifier_side='left', orientation='default'):
    output.mkdir(parents=True, exist_ok=True)
    bundle = plistlib.loads((app / 'Info.plist').read_bytes())['CFBundleIdentifier']
    if record or case == 'wheel-alt':
        # Establish the headed Simulator's accessory service before connecting
        # the test mouse. Alt-scroll also needs this headed accessory service.
        run('open', '-a', 'Simulator', '--args', '-CurrentDeviceUDID', device)
    if not skip_install:
        run('xcrun', 'simctl', 'install', device, app)
    subprocess.run(['xcrun', 'simctl', 'terminate', device, bundle],
                   capture_output=True, text=True)
    # The belt's switch is covered by simulator_modifier_belt.py. Always write the setting, so a
    # case never inherits it from the one before.
    run('xcrun', 'simctl', 'spawn', device, 'defaults', 'write', bundle, 'GHOST_IOSTouchMode',
        '-bool', 'YES' if case == 'touch-mode' else 'NO')
    container = Path(run('xcrun', 'simctl', 'get_app_container', device, bundle, 'data').stdout.strip())
    folder = container / 'tmp' / 'input-regression'
    folder.mkdir(exist_ok=True)
    state_file = folder / 'state.json'
    error_file = folder / 'error.txt'
    platform_file = container / 'tmp' / 'hardware-os.json'
    state_file.unlink(missing_ok=True)
    platform_file.unlink(missing_ok=True)
    error_file.unlink(missing_ok=True)
    (folder / 'command.json').unlink(missing_ok=True)
    helper = output / 'hardware-hid'
    run('xcrun', 'clang', '-fobjc-arc', '-framework', 'Foundation', '-framework', 'AppKit',
        HERE / 'simulator_gesture_hid.m', '-o', helper)
    observer = folder / 'hardware-observer.dylib'
    run('xcrun', '--sdk', 'iphonesimulator', 'clang', '-target',
        'arm64-apple-ios18.0-simulator', '-fobjc-arc', '-dynamiclib',
        '-framework', 'Foundation', '-framework', 'GameController', '-framework', 'UIKit',
        HERE / 'tests' / 'hardware_input_observer.m', '-o', observer)
    source = f'PROBE_DIRECTORY={str(folder)!r}\n' + (HERE / 'hardware_input_probe.py').read_text()
    environment = dict(os.environ, SIMCTL_CHILD_DYLD_INSERT_LIBRARIES=str(observer))
    if orientation == 'landscape':
        environment['SIMCTL_CHILD_BLENDER_INPUT_LANDSCAPE'] = '1'
    if case in LAYOUTS:
        environment['SIMCTL_CHILD_BLENDER_KEYBOARD_LAYOUT'] = LAYOUTS[case][0]
    launch = run('xcrun', 'simctl', 'launch', '--terminate-running-process',
                 f'--stdout={folder / "app-stdout.log"}', f'--stderr={folder / "app-stderr.log"}',
                 device, bundle, '--factory-startup', '--python-exit-code', '7',
                 '--python-expr', f'exec({source!r})', env=environment, timeout=90)
    (output / 'launch.log').write_text(launch.stdout + launch.stderr)
    app_pid = int(launch.stdout.strip().rsplit(':', 1)[1])

    def ready():
        state = read_json(state_file)
        platform = read_json(platform_file)
        if platform and platform.get('geometry_error'):
            raise RuntimeError(platform['geometry_error'])
        return state if (state and state.get('pid') == app_pid and state['ticks'] > 8 and
                         (orientation != 'landscape' or state['width'] > state['height']) and
                         platform and platform.get('pid') == app_pid) else None

    before = wait_for(ready, 'Blender and the OS accessory observer', timeout=90)
    hid_environment = dict(os.environ, DEVELOPER_DIR=run('xcode-select', '-p').stdout.strip())
    if case not in TOUCH_CASES:
        # Wait for the OS accessory before replaying button transitions.
        run(helper, device, input=json.dumps([dict(mouse=[0, 0])]), env=hid_environment)
        wait_for(lambda: (s := read_json(platform_file)) and s['mice'], 'the OS mouse connection')

    def fresh(tick):
        def check():
            if error_file.exists():
                raise RuntimeError(error_file.read_text())
            state = read_json(state_file)
            return state if state and state['ticks'] > tick + 4 else None
        return wait_for(check, 'fresh Blender frame')

    def configure(**options):
        tick = read_json(state_file)['ticks']
        temporary = folder / 'command.new'
        temporary.write_text(json.dumps(options))
        temporary.replace(folder / 'command.json')
        wait_for(lambda: not (folder / 'command.json').exists(), 'fixture configuration')
        return fresh(tick)

    def wait_until_responsive(ticks=10, longest=.2, timeout=60):
        # A launch or a busy Mac can stall the app's main thread, and UIKit then delivers a whole
        # gesture as one jump. Start each gesture only once Blender ticks steadily.
        steady, last, deadline = 0, read_json(state_file), time.monotonic() + timeout
        while steady < ticks:
            if time.monotonic() > deadline:
                raise RuntimeError('Blender never became responsive; the Mac may be overloaded')
            time.sleep(.03)
            state = read_json(state_file)
            if state and last and state['ticks'] != last['ticks']:
                steady = steady + 1 if state['t'] - last['t'] < longest else 0
            last = state or last

    def replay(events):
        wait_until_responsive()
        samples = []
        with (output / 'hid.log').open('w') as log:
            process = subprocess.Popen([str(helper), device, '--existing-mouse'], stdin=subprocess.PIPE,
                                       stdout=log, stderr=log, text=True, env=hid_environment)
            process.stdin.write(json.dumps(events))
            process.stdin.close()
            deadline = time.monotonic() + 45
            while process.poll() is None and time.monotonic() < deadline:
                platform = read_json(platform_file)
                state = read_json(state_file)
                if platform and state:
                    samples.append(dict(platform=platform, state=state))
                time.sleep(.05)
            if process.poll() is None:
                process.kill()
                process.wait()
                raise RuntimeError('HID helper did not finish')
            if process.returncode:
                raise RuntimeError((output / 'hid.log').read_text())
        if not samples:
            raise RuntimeError('no state samples while sending HID')
        after = fresh(samples[-1]['state']['ticks'])
        samples.append(dict(platform=read_json(platform_file), state=after))
        return after, samples

    def assert_case(name, before, events, assertion):
        after, samples = replay(events)
        result = dict(before=before, after=after, samples=samples, result='FAIL')
        try:
            assertion(before, after, samples)
            result['result'] = 'PASS'
        finally:
            (output / f'{name}.json').write_text(json.dumps(result, indent=2) + '\n')
        print(f'PASS: {name}', flush=True)
        return after

    before = configure(setup=kind, orbit_method=method, clear=True)
    center = [int(before['origin'][0]), int(before['origin'][1])]
    if case in {'gizmos', 'touch', 'touch-fast-drag'}:
        center[0] += 190
    before = configure(warp=center, clear=True)
    if not before['pointer'] or any(abs(a-b) > 2 for a,b in zip(before['pointer'], center)):
        raise RuntimeError('virtual cursor did not reach the fixture target')

    def point_at(target):
        # A real system pointer cannot be warped by Blender. Move the HID mouse
        # to the target and observe the resulting UIKit/Blender position instead.
        if read_json(platform_file)['locked']:
            return configure(warp=target, clear=True)
        state, _ = replay([dict(mouse=[1, 1], wait=.1)])
        for _ in range(40):
            native = read_json(platform_file).get('native_pointer')
            if native is None:
                # A Blender warp is not evidence that the OS pointer arrived.
                state, _ = replay([dict(mouse=[8, 8], wait=.1)])
                continue
            position = [native[0], state['height'] - native[1]]
            dx = target[0] - position[0]
            dy = position[1] - target[1]
            if max(abs(dx), abs(dy)) <= 3:
                return configure(clear=True)
            state, _ = replay([dict(mouse=[max(-80, min(80, dx / 4)),
                                           max(-80, min(80, dy / 4))], wait=.1)])
        raise RuntimeError(f'HID mouse did not reach {target}; last position {state["pointer"]}')

    if case not in TOUCH_CASES:
        before = point_at(center)

    recorder = None
    recording = None
    if record:
        recording = tempfile.TemporaryDirectory(prefix='blender-input-video-', dir='/tmp')
        recorder = subprocess.Popen(['xcrun', 'simctl', 'io', device, 'recordVideo',
                                     '--codec=h264', '--force', recording.name + '/demo.mp4'],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
    try:
        if case == 'idle':
            def idled(b, a, samples):
                assert samples[-1]['platform']['preferred_fps'] <= 30, \
                    'idle app keeps requesting maximum display callbacks'
                assert a['ticks'] > b['ticks'], 'idle pacing stopped Blender timers'
            before = configure(clear=True)
            before = assert_case('idle', before, [dict(idle=True, wait=1.5)], idled)
            after, samples = replay([dict(mouse=[1, 1], wait=.1)])
            assert samples[-1]['platform']['preferred_fps'] == samples[-1]['platform']['maximum_fps'], \
                'input did not restore the maximum display rate'
            assert after['pointer'] != before['pointer'], 'input did not move the cursor after idle'
            print('PASS: input wakes idle app', flush=True)

        elif case in {'cursor', 'cursor-load'}:
            if case == 'cursor-load':
                temporary = folder / 'command.new'
                temporary.write_text(json.dumps(dict(cycles=True)))
                temporary.replace(folder / 'command.json')
            after, samples = replay([dict(mouse=[2, 1], wait=.02) for _ in range(20)] +
                                    [dict(mouse=[-2, -1], wait=.02) for _ in range(20)])
            assert all(not s['platform']['locked'] for s in samples), \
                'ordinary pointing captures raw input and bypasses iPad tracking and acceleration'
            assert samples[-1]['platform']['raw_motion_callbacks'] == samples[0]['platform']['raw_motion_callbacks'], \
                'normal pointing still dispatches unused raw mouse callbacks on the main queue'
            if case == 'cursor':
                positions = [s['platform']['native_pointer'][0] for s in samples
                             if s['platform']['native_pointer']]
                if not positions or max(positions) - min(positions) < 10:
                    raise RuntimeError('OS pointer did not move through the fixture; invalid HID setup')
            shown = samples[-1]['platform']['cursor']
            assert shown.get('system_shape') == 'arrow' and shown.get('app_shape') == '', \
                f'the iPadOS arrow is not used for system pointing: {shown}'
            native = samples[-1]['platform']['native_pointer']
            expected = [native[0], after['height'] - native[1]]
            assert max(abs(a - b) for a, b in zip(after['pointer'], expected)) <= 3, \
                'Blender hit position is out of sync with the native pointer'
            if case == 'cursor-load':
                assert after['render_engine'] == 'CYCLES' and after['shading_type'] == 'RENDERED', \
                    'load fixture did not enter the rendered Cycles viewport'
            (output / 'cursor.json').write_text(json.dumps(dict(before=before, after=after,
                                                              samples=samples, result='PASS'), indent=2))
            print('PASS: cursor uses system tracking', flush=True)

        elif case == 'cursor-shape':
            # #95: the pointer has to show what the thing under it does.
            failures = []
            def expect(name, target, expected, key='system_shape'):
                point_at(target)
                time.sleep(.3)
                shown = read_json(platform_file)['cursor']
                run('xcrun', 'simctl', 'io', device, 'screenshot', output / f'{name}.png')
                print(f'{name}: {shown}', flush=True)
                if shown.get(key) != expected:
                    failures.append(f'{name}: expected {key} {expected}, got {shown}')
            areas = configure(clear=True)['areas']
            expect('viewport', center, 'arrow')
            expect('vertical-edge', vertical_border(areas), 'left-right')
            expect('horizontal-edge', horizontal_border(areas), 'up-down')
            expect('viewport-again', center, 'arrow')
            configure(sidebar=True, number_field=True)
            x, y, width, height = configure(sidebar_category=True, clear=True)['sidebar']
            expect('number-field', [int(x + width * .4), int(y + height - 85)], 'left-right')
            assert not failures, '; '.join(failures)
            print('PASS: the pointer follows what is under it', flush=True)

        elif case == 'touch-cursor':
            # The finger cursor: shapes, precise nudges, and screen edges.
            failures = []
            width, height = before['width'], before['height']
            shown = lambda: read_json(platform_file)['cursor']
            def settle(name):
                time.sleep(.5)
                run('xcrun', 'simctl', 'io', device, 'screenshot', output / f'{name}.png')
                print(f'{name}: {shown()}', flush=True)
            def expect(name, key, expected):
                settle(name)
                if shown().get(key) != expected:
                    failures.append(f'{name}: expected {key} {expected}, got {shown()}')
            areas = before['areas']
            for name, target, shape in (('vertical-edge', vertical_border(areas), 'left-right'),
                                        ('horizontal-edge', horizontal_border(areas), 'up-down'),
                                        ('viewport', center, 'arrow')):
                configure(warp=target, clear=True)
                expect(name, 'app_shape', shape)
            for tool, shape in TOOL_SHAPES:
                configure(tool=tool)
                configure(warp=[center[0] + 40, center[1]], clear=True)
                configure(warp=center, clear=True)
                expect(tool.replace('builtin.', 'tool-'), 'app_shape', shape)
            # The white ball of the editor menu's icon is small, so it must not turn the cursor dark
            # on the dark header around it.
            _, x, y, _, area_height = next(a for a in areas if a[0] == 'VIEW_3D')
            configure(warp=[x + 58, y + area_height - 22], clear=True)
            expect('white-icon', 'app_dark', False)
            for name, value, dark in (('light-background', .95, True), ('dark-background', .02, False)):
                configure(background=value)
                configure(warp=[center[0] + 260, center[1] + 200], clear=True)
                expect(name, 'app_dark', dark)
            for cursor, shape in BLENDER_CURSORS.items():
                configure(cursor=cursor)
                expect(f'cursor-{cursor.lower()}', 'app_shape', shape)
            configure(cursor='DEFAULT')

            # A slow 16 point nudge. iOS reports nothing for the first 10 points, and the cursor
            # must not jump by that distance once it does.
            scale = 2
            start = [width * .4, height * .5]
            before = configure(warp=center, clear=True)
            nudged, _ = replay(finger_drag(start, [start[0] + 16 * scale, start[1]], width, height,
                                           steps=32) + [dict(idle=True, wait=.3)])
            moved = (nudged['pointer'][0] - before['pointer'][0]) / scale
            print(f'16 point nudge moved the cursor {moved} points', flush=True)
            if not 1 <= moved <= 7:
                failures.append(f'a slow 16 point nudge moved the cursor {moved} points')

            # Overshooting the top edge stops there instead of coming back at the bottom.
            before = configure(warp=[center[0], height - 60], clear=True)
            stopped, _ = replay(finger_drag(start, [start[0], start[1] + 500], width, height,
                                            steps=20) + [dict(idle=True, wait=.3)])
            print(f'overshoot ended at {stopped["pointer"]} of {height}', flush=True)
            if stopped['pointer'][1] < height - 10:
                failures.append(f'overshooting the top edge wrapped to {stopped["pointer"]}')
            assert not failures, '; '.join(failures)
            print('PASS: finger cursor', flush=True)

        elif case == 'button-chord':
            before = configure(preferences=True, clear=True)
            before = point_at([int(before['width'] * .5), int(before['height'] * .3)])
            after, samples = replay([dict(mouse=[0, 0], buttons=1, wait=.3),
                                     dict(mouse=[0, 0], buttons=3, wait=.3),
                                     dict(mouse=[0, 0], buttons=2, wait=.3),
                                     dict(mouse=[0, 0], wait=.3)])
            (output / 'button-chord.json').write_text(json.dumps(dict(before=before, after=after,
                                                                      samples=samples), indent=2))
            edges = [(e['type'], e['value']) for e in after['events']
                     if e['type'] in {'LEFTMOUSE', 'RIGHTMOUSE'} and e['value'] in {'PRESS', 'RELEASE'}]
            assert edges == [('LEFTMOUSE', 'PRESS'), ('RIGHTMOUSE', 'PRESS'),
                             ('LEFTMOUSE', 'RELEASE'), ('RIGHTMOUSE', 'RELEASE')], \
                f'overlapping button holds produced {edges}'
            print('PASS: overlapping button holds', flush=True)

        elif case == 'preferences':
            before = configure(preferences=True, clear=True)
            (output / 'preferences-setup.json').write_text(json.dumps(before, indent=2))
            run('xcrun', 'simctl', 'io', device, 'screenshot', '/tmp/issue58-preferences.png')
            (output / 'preferences.png').write_bytes(Path('/tmp/issue58-preferences.png').read_bytes())
            target = [int(before['width'] * .555), int(before['height'] * .96)]
            before = point_at(target)
            for index in range(3):
                def preference_clicked(b, a, samples):
                    edges = [e['value'] for e in a['events']
                             if e['type'] == 'LEFTMOUSE' and e['value'] in {'PRESS', 'RELEASE'}]
                    assert edges == ['PRESS', 'RELEASE'], f'checkbox click produced {edges}'
                    assert a['checkbox'] != b['checkbox'], 'Preferences checkbox toggled back on release'
                assert_case(f'preferences-click-{index + 1}', before,
                            [dict(mouse=[0, 0], buttons=1, wait=.4),
                             dict(mouse=[0, 0], wait=.5)], preference_clicked)
                before = configure(clear=True)
            before = point_at([int(before['width'] * .029), int(before['height'] * .066)])
            def native_close(b, a, samples):
                assert a['window_count'] == 1, 'native Preferences close button did not close the window'
                assert not any(e['type'] == 'LEFTMOUSE' and e['value'] == 'PRESS'
                               for e in a['events']), 'native close click also reached Blender'
            assert_case('native-close', before, [dict(mouse=[0, 0], buttons=1, wait=.4),
                                               dict(mouse=[0, 0], wait=.5)], native_close)

        elif case == 'touch-fast-drag':
            # Tap, then press and drag without waiting. The second press starts the drag however
            # soon it moves, instead of moving the cursor.
            width, height = before['width'], before['height']
            grip = [width * .5, height * .5]
            def fast_dragged(b, a, samples):
                edges = [e['value'] for e in a['events']
                         if e['type'] == 'LEFTMOUSE' and e['value'] in {'PRESS', 'RELEASE'}]
                assert edges[:1] == ['PRESS'] and len(edges) <= 2, f'expected one drag, got {edges}'
                assert a['location'][0] - b['location'][0] > .05, 'fast drag did not move the gizmo'
                assert max(abs(v) for v in a['location'][1:]) < .01, 'fast drag missed the X axis'
            # SimulatorKit drops moves that are closer together than about 16 ms.
            for step in (.02, .04):
                drag = finger_drag(grip, [grip[0] + 160, grip[1]], width, height, steps=8)
                for event in drag[1:-1]:
                    event['wait'] = step
                before = configure(setup=kind, clear=True)
                before = configure(warp=center, clear=True)
                assert_case(f'touch-fast-drag-{int(step * 1000)}ms', before,
                            finger_tap(grip, width, height) + drag + [dict(idle=True, wait=.6)],
                            fast_dragged)

            # Three quick taps are a double-click with the finger cursor.
            before = configure(warp=[int(width * .2), int(height * .4)], clear=True)
            def tripled(b, a, samples):
                assert a['double_clicks'] == b['double_clicks'] + 1, 'triple tap did not double-click'
            assert_case('touch-triple-tap', before,
                        finger_tap(grip, width, height) * 3 + [dict(idle=True, wait=.6)], tripled)

        elif case == 'touch-mode':
            # Fingers act where they land, wherever the pointer was before.
            width, height = before['width'], before['height']
            near = lambda e, point: max(abs(e['x'] - point[0]), abs(e['y'] - point[1])) <= 4
            presses = lambda s: [e for e in s['events'] if e['type'] == 'LEFTMOUSE' and
                                 e['value'] == 'PRESS']
            settle = [dict(idle=True, wait=.6)]
            rx, ry, rw, rh = before['region']
            away = [int(rx + rw * .25), int(ry + rh * .3)]

            grip = [before['origin'][0] + 190, before['origin'][1]]
            before = configure(warp=away, clear=True)
            def dragged(b, a, samples):
                assert len(presses(a)) == 1 and near(presses(a)[0], grip), \
                    f'one-finger drag did not press where it began: {presses(a)}, expected {grip}'
                assert a['location'][0] - b['location'][0] > .05, 'drag did not move the gizmo'
                assert max(abs(v) for v in a['location'][1:]) < .01, 'drag missed the X axis'
            assert_case('touch-mode-gizmo', before,
                        finger_drag(grip, [grip[0] + 160, grip[1]], width, height), dragged)

            before = configure(sidebar=True)
            before = configure(sidebar_category=True, warp=away, clear=True)
            x, y, w, h = before['sidebar']
            checkbox = [int(x + w * .4), int(y + h - 85)]
            def tapped(b, a, samples):
                assert presses(a) and near(presses(a)[0], checkbox), \
                    f'tap clicked at {presses(a)}, expected {checkbox}'
                assert a['checkbox'] != b['checkbox'], 'tap did not toggle the checkbox under it'
            assert_case('touch-mode-tap', before, finger_tap(checkbox, width, height) + settle, tapped)

            # The pointer is still on the sidebar, which must not scroll.
            before = configure(clear=True)
            def orbited(b, a, samples):
                assert b['sidebar_view'] == a['sidebar_view'], 'the sidebar scrolled'
                assert b['rotation'] != a['rotation'], 'two-finger drag did not orbit the viewport'
            assert_case('touch-mode-orbit', before,
                        two_finger_drag([rx + rw * .3, ry + rh * .5], width, height, -180), orbited)

            # Two quick taps are one double-click, even though a finger never lands twice on the
            # same pixel.
            def doubled(b, a, samples):
                assert a['double_clicks'] == b['double_clicks'] + 1, 'two quick taps did not double-click'
            double_tap = (finger_tap(away, width, height) +
                          finger_tap([away[0] + 14, away[1] - 12], width, height) + settle)
            before = configure(clear=True)
            assert_case('touch-mode-double-tap', before, double_tap, doubled)

            # The same taps while Blender is busy with the first one, as in a heavy scene.
            before = configure(clear=True, stall=.8)
            assert_case('touch-mode-busy-double-tap', before, double_tap + settle * 2, doubled)
            run('xcrun', 'simctl', 'io', device, 'screenshot', '/tmp/blender-touch-mode.png')
            (output / 'touch-mode.png').write_bytes(Path('/tmp/blender-touch-mode.png').read_bytes())

        elif case == 'child-escape':
            # TestFlight: Esc in the file browser closes its window while the key is still down.
            # UIKit sends the release to the closed window, which crashed Blender.
            def closed(b, a, samples):
                assert a['pid'] == b['pid'] and a['ticks'] > b['ticks'], 'Blender stopped'
                assert a['window_count'] == 1, 'the key did not close the window'
            before = configure(file_browser=True, clear=True)
            wait_for(lambda: read_json(state_file)['window_count'] == 2, 'the file browser window')
            before = configure(clear=True)
            assert_case('file-browser-escape', before,
                        [dict(key=0x29, phase=1, wait=1.5), dict(key=0x29, phase=2, wait=1)], closed)

            # A modifier held while its window closes must not stay down.
            configure(preferences=True)
            replay([dict(key=0xe1, phase=1, wait=.3)])
            before = configure(close_window=True, clear=True)
            replay([dict(key=0xe1, phase=2, wait=.5)])
            def released(b, a, samples):
                presses = [e for e in a['events'] if e['type'] == 'F' and e['value'] == 'PRESS']
                assert a['window_count'] == 1 and presses, 'the key press did not reach Blender'
                assert not any(e['shift'] for e in presses), 'Shift stayed held after its release'
            assert_case('modifier-released', before,
                        [dict(key=0x09, phase=1, wait=.1), dict(key=0x09, phase=2, wait=.5)], released)

        elif case == 'text-return':
            # #69: a hardware keyboard's Return must confirm a value typed into a Blender field.
            before = configure(sidebar=True)
            before = configure(sidebar_category=True, number_field=True, clear=True)
            x, y, width, height = before['sidebar']
            before = point_at([int(x + width * .4), int(y + height - 85)])
            def key(usage):
                return [dict(key=usage, phase=1, wait=.08), dict(key=usage, phase=2, wait=.08)]
            def committed(b, a, samples):
                keys = [(e['type'], e['value']) for e in a['events']
                        if e['type'] in {'FOUR', 'TWO', 'RET'}]
                assert a['frame_end'] == 42, f'Return left End at {a["frame_end"]}; keys {keys}'
            events = [dict(mouse=[0, 0], buttons=1, wait=.4), dict(mouse=[0, 0], wait=1)]
            events += key(0x21) + key(0x1f) + [dict(mouse=[0, 0], wait=.3)] + key(0x28)
            events += [dict(mouse=[0, 0], wait=.5)]
            assert_case('text-return', before, events, committed)

        elif case == 'touch-orbit-cursor':
            # TestFlight: a two-finger orbit over the viewport scrolled or zoomed the panel
            # under the last cursor position instead of orbiting the view under the fingers.
            before = configure(sidebar=True)
            before = configure(sidebar_category=True, clear=True)
            x, y, width, height = before['sidebar']
            before = configure(warp=[int(x + width / 2), int(y + height / 2)], clear=True)
            rx, ry, rw, rh = before['region']
            fingers = [rx + rw * .3, ry + rh * .5]
            def orbited(b, a, samples):
                assert b['sidebar_view'] == a['sidebar_view'], \
                    'two-finger drag over the viewport scrolled the sidebar under the cursor'
                assert b['rotation'] != a['rotation'], 'two-finger drag over the viewport did not orbit'
            assert_case('touch-orbit-cursor', before,
                        two_finger_drag(fingers, before['width'], before['height'], -180), orbited)

        elif case == 'touch-orbit-direction':
            # The touchpad Scroll Direction preference now changes trackpad orbit on iPad.
            # Touchscreen orbit follows the fingers, so it must not change with it.
            rx, ry, rw, rh = before['region']
            fingers = [rx + rw * .5, ry + rh * .5]
            drag = two_finger_drag(fingers, before['width'], before['height'], -180)
            rotations = {}
            for direction in ('TRADITIONAL', 'NATURAL'):
                before = configure(setup=kind, scroll_direction=direction, warp=center, clear=True)
                def orbited(b, a, samples, direction=direction):
                    assert b['rotation'] != a['rotation'], f'two-finger drag did not orbit ({direction})'
                    rotations[direction] = a['rotation']
                assert_case(f'touch-orbit-{direction.lower()}', before, drag, orbited)
            configure(scroll_direction='TRADITIONAL')
            difference = max(abs(a - b) for a, b in zip(rotations['TRADITIONAL'], rotations['NATURAL']))
            assert difference < .02, \
                f'touch orbit changed with the touchpad scroll direction: {rotations}'
            print('PASS: touch-orbit-direction', flush=True)

        elif case == 'area-resize':
            # TestFlight: dragging the edge between the viewport and the Outliner/Properties
            # column crashed immediately, whether expanding or shrinking.
            before = configure(clear=True)
            border = vertical_border(before['areas'])
            for name, step in (('area-resize-expand', -8), ('area-resize-shrink', 8)):
                before = point_at(border)
                def resized(b, a, samples):
                    assert a['pid'] == b['pid'], 'Blender restarted during the resize'
                    width = lambda s: next(r[3] for r in s['areas'] if r[0] == 'VIEW_3D')
                    assert (width(a) - width(b)) * step > 20, \
                        f'dragging the area edge did not resize the viewport ({width(b)} -> {width(a)})'
                events = [dict(mouse=[0, 0], wait=.8), dict(mouse=[0, 0], buttons=1, wait=.4)]
                events += [dict(mouse=[step, 0], buttons=1, wait=.04) for _ in range(15)]
                events += [dict(mouse=[0, 0], wait=.5)]
                after = assert_case(name, before, events, resized)
                border = vertical_border(after['areas'])

        elif case in {'click', 'sidebar'}:
            before = configure(sidebar=True)
            before = configure(sidebar_category=True, clear=True)
            x, y, width, height = before['sidebar']
            target = [int(x + width * .4), int(y + height - 85)]
            before = point_at(target)
            if case == 'click':
                def clicked(b, a, samples):
                    edges = [(e['type'], e['value']) for e in a['events']
                             if e['type'] == 'LEFTMOUSE' and e['value'] in {'PRESS', 'RELEASE'}]
                    assert edges == [('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')], \
                        f'one physical click produced {edges}'
                    assert a['checkbox'] != b['checkbox'], 'checkbox did not remain toggled after release'
                assert_case('checkbox', before, [dict(mouse=[0, 0], buttons=1, wait=.4),
                                               dict(mouse=[0, 0], wait=.4)], clicked)
            else:
                def scrolled(b, a, samples):
                    assert b['sidebar_view'] != a['sidebar_view'], 'mouse wheel did not scroll the sidebar'
                    assert b['distance'] == a['distance'], 'sidebar wheel zoomed the viewport'
                assert_case('sidebar', before, [dict(wheel=[0, 1], wait=.4)], scrolled)

        elif case in {'wheel-shift', 'wheel-ctrl', 'wheel-shift-ctrl', 'wheel-alt'}:
            before = configure(clear=True)
            if case == 'wheel-shift':
                before = configure(graph_editor=True, clear=True)
                x, y, width, height = before['timeline']
                before = point_at([int(x + width / 2), int(y + height / 2)])
            elif case == 'wheel-ctrl':
                x, y, width, height = before['timeline']
                before = point_at([int(x + width / 2), int(y + height / 2)])
            modifiers = case.split('-')[1:]
            usages = {'shift': 0xe1, 'ctrl': 0xe0, 'alt': 0xe2}
            if modifier_side == 'right':
                usages = {name: usage + 4 for name, usage in usages.items()}
            events = [dict(key=usages[m], phase=1, wait=.2) for m in modifiers]
            events += [dict(wheel=[0, wheel_delta], wait=.5)]
            events += [dict(key=usages[m], phase=2, wait=.4) for m in reversed(modifiers)]
            def modified_wheel(b, a, samples):
                assert_modified_wheel(b, a, samples, modifiers)
                if case == 'wheel-shift':
                    assert b['timeline_view'][1] != a['timeline_view'][1], 'Shift-wheel did not pan the graph vertically'
                elif case == 'wheel-ctrl':
                    assert b['timeline_view'][0] != a['timeline_view'][0], 'Ctrl-wheel did not pan the timeline'
                elif case == 'wheel-alt':
                    assert abs(a['frame_current'] - b['frame_current']) == 1, 'Alt-wheel did not step the frame'
            assert_case(case, before, events, modified_wheel)

        elif case in {'wheel', 'wheel-sweep'}:
            for delta in ((1, -1, .25, -12) if case == 'wheel-sweep' else (wheel_delta,)):
                before = configure(setup=kind, clear=True)
                events = [dict(wheel=[0, delta], wait=.8) for _ in range(wheel_reports)]
                assert_case(f'wheel-{delta}', before, events,
                            lambda b, a, s: assert_wheel_zoom(b, a, s, expected_reports=wheel_reports))

        elif case == 'middle':
            def orbit_assertion(before, after, samples):
                presses = sum(e['type'] == 'MIDDLEMOUSE' and e['value'] == 'PRESS'
                              for e in after['events'])
                os_presses = 0
                was_down = False
                for sample in samples:
                    down = any(m['middle'] for m in sample['platform']['mice'])
                    os_presses += down and not was_down
                    was_down = down
                if os_presses < 1:
                    raise RuntimeError('OS did not receive the middle press; invalid HID setup')
                assert presses >= 1, 'Blender did not receive the middle-button press'
                assert before['rotation'] != after['rotation'], \
                    'middle-button drags did not rotate the viewport'
            drag = ([dict(mouse=[0, 0], buttons=4, wait=.5)] +
                    [dict(mouse=[5, 3], buttons=4, wait=.05) for _ in range(12)] +
                    [dict(mouse=[0, 0], wait=.5)])
            assert_case(f'middle-{method.lower()}', before, [dict(mouse=[0, 0], wait=2)] + drag,
                        orbit_assertion)

        elif case in {'gizmos', 'touch'}:
            def gizmo_assertion(before, after, samples):
                if case == 'gizmos' and not any(any(m['left'] for m in s['platform']['mice'])
                                                for s in samples):
                    raise RuntimeError('OS did not receive the left press; invalid HID setup')
                assert abs(after['location'][0] - before['location'][0]) > .05, \
                    'gizmo drag did not move the object/bone'
                assert abs(after['location'][1]) < .01 and abs(after['location'][2]) < .01, \
                    'drag missed the gizmo X axis'
            if case == 'gizmos':
                events = [dict(mouse=[0, 0], wait=2), dict(mouse=[0, 0], buttons=1, wait=.5),
                          dict(mouse=[20, 0], buttons=1, wait=.4),
                          dict(mouse=[40, 0], buttons=1, wait=.3),
                          dict(mouse=[40, 0], buttons=1, wait=.3),
                          dict(mouse=[0, 0], wait=.4)]
            else:
                events = [dict(points=[[.5,.5]], phase=1),
                          dict(points=[[.5,.5]], phase=2, wait=.04),
                          dict(points=[[.5,.5]], phase=1, wait=.1),
                          dict(points=[[.54,.5]], phase=6, wait=.3),
                          dict(points=[[.57,.5]], phase=6, wait=.1),
                          dict(points=[[.57,.5]], phase=2, wait=.1)]
            assert_case(f'{case}-{kind}-gizmo', before, events, gizmo_assertion)

        elif case in {'pan', 'zoom'}:
            modifier = 0xe1 if case == 'pan' else 0xe0
            flag = 'shift' if case == 'pan' else 'ctrl'
            def navigation_assertion(before, after, samples):
                if not any(any(m['middle'] for m in s['platform']['mice']) for s in samples):
                    raise RuntimeError('OS did not receive the middle press; invalid HID setup')
                assert any(e['type'] == 'MIDDLEMOUSE' and e['value'] == 'PRESS' and e[flag]
                           for e in after['events']), f'{flag} was lost on middle-button navigation'
                if case == 'pan':
                    assert after['view_location'] != before['view_location'], 'Shift-middle did not pan'
                else:
                    assert abs(after['distance'] - before['distance']) > .01, 'Ctrl-middle did not zoom'
            events = [dict(mouse=[0, 0]), dict(key=modifier, phase=1, wait=.3),
                      dict(mouse=[0, 0], buttons=4, wait=.4)]
            events += [dict(mouse=[3, 3], buttons=4, wait=.05) for _ in range(20)]
            events += [dict(mouse=[0, 0], wait=.4), dict(key=modifier, phase=2, wait=.3)]
            assert_case(f'keyboard-{case}', before, events, navigation_assertion)

        elif case == 'keyboard':
            def key(usage):
                return [dict(key=usage, phase=1, wait=.08), dict(key=usage, phase=2, wait=.08)]
            def keyboard_assertion(before, after, samples):
                assert abs(after['location'][0] - 1) < .001, 'G, X, 1, Enter did not move the object'
                assert abs(after['object_rotation'][2] - 1.5707963) < .001, 'R, Z, 90 did not rotate'
                assert all(abs(v - 2) < .001 for v in after['object_scale']), 'S, 2 did not scale'
                assert any(s['state']['mode'] == 'EDIT' for s in samples), 'Tab did not enter Edit mode'
                assert after['mode'] == 'OBJECT', 'second Tab did not return to Object mode'
                assert any(e['type'] == 'RIGHTMOUSE' and e['value'] == 'PRESS' for e in after['events']), \
                    'right button did not reach Blender'
            events = key(0x0a) + key(0x1b) + key(0x1e) + key(0x28)
            events += key(0x15) + key(0x1d) + key(0x26) + key(0x27) + key(0x28)
            events += key(0x16) + key(0x1f) + key(0x28)
            events += key(0x0a) + key(0x1b) + key(0x26) + key(0x29)
            events += [dict(key=0x2b, phase=1, wait=.6), dict(key=0x2b, phase=2, wait=.08),
                       dict(key=0x2b, phase=1, wait=.6), dict(key=0x2b, phase=2, wait=.08)]
            events += [dict(mouse=[0, 0], wait=.5),
                       dict(mouse=[0, 0], buttons=2, wait=.4), dict(mouse=[0, 0], wait=.4)]
            events += key(0x29)
            assert_case('keyboard-move-and-mode', before, events, keyboard_assertion)

        elif case in LAYOUTS:
            def key(usage):
                return [dict(key=usage, phase=1, wait=.08), dict(key=usage, phase=2, wait=.08)]
            usages = LAYOUTS[case][1]
            # The number pad types 1 on every layout; French needs Shift for it on the number row.
            keypad_1, enter = 0x59, 0x28
            events = key(usages['g']) + key(usages['y']) + key(keypad_1) + key(usages['minus'])
            events += key(enter) + [dict(mouse=[0, 0], wait=.3)]
            events += key(usages['g']) + key(usages['z']) + key(keypad_1) + key(enter)
            events += [dict(mouse=[0, 0], wait=.5)]
            assert_case(case, before, events,
                        lambda b, a, samples: assert_layout_keys(case, a, samples))
    finally:
        if recorder:
            recorder.send_signal(signal.SIGINT)
            recorder.wait(timeout=30)
            (output / 'demo.mp4').write_bytes(Path(recording.name + '/demo.mp4').read_bytes())
            recording.cleanup()
        for name in ('app-stdout.log', 'app-stderr.log'):
            path = folder / name
            if path.exists():
                (output / name).write_bytes(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', required=True, type=Path)
    parser.add_argument('--device', help='Use an existing booted test simulator')
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--case', action='append', choices=(*CASES, *OPT_IN_CASES, 'wheel-sweep'))
    parser.add_argument('--fixture', choices=['cube', 'pose'])
    parser.add_argument('--orbit-method', choices=['TURNTABLE', 'TRACKBALL'])
    parser.add_argument('--wheel-delta', type=float, default=1,
                        help='Vertical wheel delta, including negative or fractional values')
    parser.add_argument('--wheel-reports', type=int, default=3,
                        help='Expected wheel reports; use 1 to isolate simulator delivery problems')
    parser.add_argument('--modifier-side', choices=['left', 'right'], default='left',
                        help='Keyboard side for modifier-wheel fixtures')
    parser.add_argument('--orientation', choices=['default', 'landscape'], default='default')
    parser.add_argument('--record', action='store_true', help='Record each ready fixture to demo.mp4')
    parser.add_argument('--skip-install', action='store_true', help='Use an already installed build')
    parser.add_argument('--restart-between-cases', action='store_true',
                        help='Reset SimulatorKit accessory services between fixtures')
    args = parser.parse_args()
    if args.wheel_reports < 1 or args.wheel_delta == 0:
        parser.error('wheel reports must be positive and wheel delta must be nonzero')
    owned = args.device is None
    device = args.device
    if owned:
        devices = json.loads(run('xcrun', 'simctl', 'list', 'devicetypes', '--json').stdout)
        kind = next(d['identifier'] for d in devices['devicetypes'] if 'iPad Pro 13' in d['name'])
        runtimes = json.loads(run('xcrun', 'simctl', 'list', 'runtimes', '--json').stdout)
        runtime = next(r['identifier'] for r in reversed(runtimes['runtimes'])
                       if r['isAvailable'] and r['name'].startswith('iOS'))
        device = run('xcrun', 'simctl', 'create', 'Blender input regression', kind, runtime).stdout.strip()
    try:
        if owned:
            run('xcrun', 'simctl', 'boot', device)
            run('xcrun', 'simctl', 'bootstatus', device, '-b')
        scenarios = []
        cases = list(args.case or CASES)
        if not args.case and not args.record and not headed_simulator_available():
            cases.remove('wheel-alt')
            print('SKIP: wheel-alt needs Simulator.app, which this Xcode does not include',
                  flush=True)
        for case in cases:
            if case == 'middle':
                scenarios += [(case, 'cube', method) for method in
                              ([args.orbit_method] if args.orbit_method else ('TURNTABLE', 'TRACKBALL'))]
            elif case in {'gizmos', 'touch'}:
                scenarios += [(case, kind, 'TURNTABLE') for kind in
                              ([args.fixture] if args.fixture else ('cube', 'pose'))]
            else:
                scenarios.append((case, 'cube', 'TURNTABLE'))
        for index, (case, kind, method) in enumerate(scenarios):
            if index > 0 and args.restart_between_cases:
                run('xcrun', 'simctl', 'shutdown', device)
                run('xcrun', 'simctl', 'boot', device)
                run('xcrun', 'simctl', 'bootstatus', device, '-b')
            name = f'{case}-{method.lower()}' if case == 'middle' else f'{case}-{kind}'
            exercise(args.app.resolve(), device, args.output.resolve() / name,
                     case, kind, method, args.skip_install or index > 0, args.record,
                     args.wheel_delta, args.wheel_reports, args.modifier_side, args.orientation)
    finally:
        if owned and device:
            run('xcrun', 'simctl', 'shutdown', device)
            run('xcrun', 'simctl', 'delete', device)


if __name__ == '__main__':
    main()
