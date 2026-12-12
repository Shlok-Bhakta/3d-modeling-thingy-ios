#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that a fresh install opens straight into Blender on an iPhone in landscape.

TestFlight build 11 showed a first-launch guide whose buttons were laid out outside its card
on an iPhone in landscape, so a tap could not close it and people were locked out. The guide
was removed. This check installs the app fresh, launches it from the Home Screen and under
the input probe, and requires that nothing covers Blender and that a canvas tap reaches it.
The probe launch also sets `BLENDER_IOS_ONBOARDING=1`, the switch that forced the old guide,
so a build that still contains it fails here.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import time


HERE = Path(__file__).resolve().parent
GUIDE_ID = 'blender_onboarding'
# The old guide retried presentation every half second; give it well past that to appear.
GUIDE_GRACE_MS = 8000


def run(*args, check=True, **kwargs):
    result = subprocess.run(list(map(str, args)), text=True, capture_output=True, **kwargs)
    if check and result.returncode:
        raise RuntimeError(f'{args[:3]} failed ({result.returncode}):\n' +
                           result.stdout + result.stderr)
    return result


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return None


def wait_for(predicate, description, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.1)
    raise RuntimeError(f'timed out waiting for {description}')


def nothing_covers_blender_flow(orientation):
    """Rotate, give a guide time to appear, then require that none did."""
    return '\n'.join([f'- setOrientation: {orientation}',
                      '- extendedWaitUntil:', '    visible:', f'      id: {GUIDE_ID}',
                      f'    timeout: {GUIDE_GRACE_MS}', '    optional: true',
                      '- takeScreenshot: first-launch',
                      '- assertNotVisible:', f'    id: {GUIDE_ID}']) + '\n'


def canvas_tap_flow():
    return '- tapOn:\n    point: 50%,50%\n'


def left_presses(state):
    return [e for e in state['events'] if e['type'] == 'LEFTMOUSE' and e['value'] == 'PRESS']


class Simulator:
    def __init__(self, app: Path, device: str, output: Path):
        self.app = app
        self.device = device
        self.output = output
        self.bundle = plistlib.loads((app / 'Info.plist').read_bytes())['CFBundleIdentifier']

    def maestro(self, name, body):
        flow = self.output / f'{name}.yaml'
        flow.write_text(f'appId: {self.bundle}\n---\n{body}')
        result = run('maestro', '--device', self.device, 'test', '--test-output-dir',
                     self.output / name, flow, check=False)
        (self.output / f'{name}.log').write_text(result.stdout + result.stderr)
        if result.returncode:
            raise AssertionError(f'{name} failed, see {self.output / f"{name}.log"}')
        print(f'PASS: {name}', flush=True)

    def launch(self, *arguments, environment=None):
        run('xcrun', 'simctl', 'terminate', self.device, self.bundle, check=False)
        return run('xcrun', 'simctl', 'launch', '--terminate-running-process', self.device,
                   self.bundle, *arguments, env=dict(os.environ, **(environment or {})), timeout=90)

    def container(self):
        return Path(run('xcrun', 'simctl', 'get_app_container', self.device, self.bundle,
                        'data').stdout.strip())


def exercise(simulator: Simulator, orientation: str):
    run('xcrun', 'simctl', 'uninstall', simulator.device, simulator.bundle, check=False)
    run('xcrun', 'simctl', 'install', simulator.device, simulator.app)

    # A Home Screen launch of a fresh install, the launch that showed the old guide.
    simulator.launch()
    simulator.maestro('home-screen-launch', nothing_covers_blender_flow(orientation))

    # Under the input probe, with the old guide's force switch set: a canvas tap must reach
    # Blender because nothing is presented over it.
    folder = simulator.container() / 'tmp' / 'first-launch-regression'
    folder.mkdir(parents=True, exist_ok=True)
    for name in ('state.json', 'error.txt', 'command.json'):
        (folder / name).unlink(missing_ok=True)
    source = f'PROBE_DIRECTORY={str(folder)!r}\n' + (HERE / 'hardware_input_probe.py').read_text()
    launch = simulator.launch('--factory-startup', '--python-exit-code', '7',
                              '--python-expr', f'exec({source!r})',
                              environment={'SIMCTL_CHILD_BLENDER_IOS_ONBOARDING': '1'})
    pid = int(launch.stdout.strip().rsplit(':', 1)[1])
    state_file = folder / 'state.json'

    def probe():
        if (folder / 'error.txt').exists():
            raise RuntimeError((folder / 'error.txt').read_text())
        state = read_json(state_file)
        return state if state and state.get('pid') == pid else None

    wait_for(lambda: (s := probe()) and s['ticks'] > 8, 'the Blender input probe', 120)
    simulator.maestro('probe-launch', nothing_covers_blender_flow(orientation))
    simulator.maestro('canvas-tap', canvas_tap_flow())
    wait_for(lambda: left_presses(probe()), 'a canvas tap reaching Blender on first launch', 15)
    print('PASS: a canvas tap reaches Blender on first launch', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', required=True, type=Path)
    parser.add_argument('--device', help='Use an existing booted test simulator')
    parser.add_argument('--ipad', action='store_true',
                        help='Use an iPad in portrait instead of an iPhone in landscape')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    owned = args.device is None
    device = args.device
    if owned:
        model = 'iPad Pro 13' if args.ipad else 'iPhone 17'
        devices = json.loads(run('xcrun', 'simctl', 'list', 'devicetypes', '--json').stdout)
        kind = next(d['identifier'] for d in devices['devicetypes'] if d['name'].startswith(model))
        runtimes = json.loads(run('xcrun', 'simctl', 'list', 'runtimes', '--json').stdout)
        runtime = next(r['identifier'] for r in reversed(runtimes['runtimes'])
                       if r['isAvailable'] and r['name'].startswith('iOS'))
        device = run('xcrun', 'simctl', 'create', 'Blender first launch regression', kind,
                     runtime).stdout.strip()
    output = args.output or Path(tempfile.mkdtemp(prefix='blender-first-launch-'))
    output.mkdir(parents=True, exist_ok=True)
    try:
        if owned:
            run('xcrun', 'simctl', 'boot', device)
            run('xcrun', 'simctl', 'bootstatus', device, '-b')
        simulator = Simulator(args.app.resolve(), device, output.resolve())
        exercise(simulator, 'PORTRAIT' if args.ipad else 'LANDSCAPE_LEFT')
    finally:
        if owned and device:
            run('xcrun', 'simctl', 'shutdown', device, check=False)
            run('xcrun', 'simctl', 'delete', device, check=False)


if __name__ == '__main__':
    main()
