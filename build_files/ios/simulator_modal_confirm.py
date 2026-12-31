#!/usr/bin/env python3

"""Confirm and cancel waiting tools with the belt's Esc and Return keys on a real simulator.

The knife and the Grease Pencil Line tool keep running until Return or Esc. Without a hardware
keyboard, no touch or Pencil gesture ends them: a tap adds a cut or moves the line, and right
click starts a new cut or throws the line away (TestFlight 5.3.1 build 12 feedback).

Each case starts the tool with real SimulatorKit touches, checks that a plain tap does not end
it, opens the on-screen belt and taps Esc or Return. Blender must then report:

- knife-return: the knife has finished and the cube has new vertices,
- line-return: the Line tool has finished and kept its stroke,
- line-escape: the Line tool has finished and dropped its stroke.

The fixture only observes Blender. It never injects input or calls the tools itself.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

from simulator_modifier_belt import element_centers

DEVICE_TYPE = "com.apple.CoreSimulator.SimDeviceType.iPad-Pro-13-inch-M5-12GB"
# The portrait size of that iPad.
SCREEN_POINTS = (1032, 1376)
SLIDE_STEP = 0.025
SLIDE_POINTS_PER_SECOND = 160
# GHOST_IOSInputTuning::pan_slop_points
PAN_SLOP_POINTS = 10
HANDLE = "blender_modifier_belt_handle"
KEYS = {"escape": "blender_key_escape", "return": "blender_key_return"}
OPERATORS = {"knife": "MESH_OT_knife_tool", "line": "GREASE_PENCIL_OT_primitive_line"}
CASES = {
    "knife-return": ("knife", "return"),
    "line-return": ("line", "return"),
    "line-escape": ("line", "escape"),
}
# Long enough between taps that UIKit can't merge them into a double tap (a right click).
TAP_GAP = 1.2

FIXTURE = '''\
import bpy, json, os, time, traceback
from bpy_extras.view3d_utils import location_3d_to_region_2d

bpy.context.preferences.view.show_splash = False
TOOL = os.environ["MODAL_CONFIRM_TOOL"]
LAUNCH = os.environ["MODAL_CONFIRM_LAUNCH"]
STATE = os.path.join(os.path.expanduser("~/tmp"), "modal-confirm.json")
pointer = [None, None]
targets = {}
error = None


class IOS_OT_modal_confirm_probe(bpy.types.Operator):
    bl_idname = "wm.ios_modal_confirm_probe"
    bl_label = "Observe the pointer"

    def modal(self, context, event):
        if event.type == 'MOUSEMOVE':
            pointer[0], pointer[1] = event.mouse_x, event.mouse_y
        return {'PASS_THROUGH'}

    def invoke(self, context, event):
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}


def viewport(window):
    area = max((a for a in window.screen.areas if a.type == 'VIEW_3D'),
               key=lambda a: a.width * a.height)
    return area, next(r for r in area.regions if r.type == 'WINDOW')


def setup():
    global error
    try:
        window = bpy.context.window_manager.windows[0]
        area, region = viewport(window)
        with bpy.context.temp_override(window=window, area=area, region=region):
            bpy.ops.wm.ios_modal_confirm_probe('INVOKE_DEFAULT')
            if TOOL == "knife":
                cube = bpy.data.objects["Cube"]
                bpy.context.view_layer.objects.active = cube
                cube.select_set(True)
                bpy.ops.object.mode_set(mode='EDIT')
                bpy.ops.wm.tool_set_by_id(name="builtin.knife")
                # Across the cube's front face, starting and ending off the mesh.
                rv3d = area.spaces.active.region_3d
                for name, co in (("a", (-1.6, -1.0, 0.3)), ("b", (1.6, -1.0, 0.3))):
                    x, y = location_3d_to_region_2d(region, rv3d, co)
                    targets[name] = [region.x + x, region.y + y]
            else:
                bpy.ops.object.select_all(action='DESELECT')
                bpy.ops.object.grease_pencil_add(type='EMPTY', location=(0, 0, 0))
                bpy.context.object.name = "Modal Confirm Lines"
                bpy.ops.object.mode_set(mode='PAINT_GREASE_PENCIL')
                bpy.ops.wm.tool_set_by_id(name="builtin.line")
                targets["a"] = [region.x + region.width * 0.35, region.y + region.height * 0.5]
                targets["b"] = [region.x + region.width * 0.55, region.y + region.height * 0.55]
    except Exception:
        error = traceback.format_exc()
    return None


def strokes():
    obj = bpy.data.objects.get("Modal Confirm Lines")
    if obj is None:
        return None
    return sum(len(frame.drawing.strokes) for layer in obj.data.layers for frame in layer.frames)


def vertices():
    import bmesh
    cube = bpy.data.objects["Cube"]
    if cube.mode == 'EDIT':
        return len(bmesh.from_edit_mesh(cube.data).verts)
    return len(cube.data.vertices)


def sample():
    try:
        window = bpy.context.window_manager.windows[0]
        state = dict(t=time.monotonic(), launch=LAUNCH, error=error, targets=targets,
                     pointer=pointer,
                     width=window.width, height=window.height,
                     modal=[op.bl_idname for op in window.modal_operators
                            if op.bl_idname != "WM_OT_ios_modal_confirm_probe"],
                     strokes=strokes(), vertices=vertices())
    except Exception:
        state = dict(t=time.monotonic(), launch=LAUNCH, error=traceback.format_exc())
    with open(STATE + ".tmp", "w") as handle:
        json.dump(state, handle)
    os.replace(STATE + ".tmp", STATE)
    return 0.1


bpy.utils.register_class(IOS_OT_modal_confirm_probe)
bpy.app.timers.register(setup, first_interval=2.0)
bpy.app.timers.register(sample, first_interval=2.5, persistent=True)
'''


def run(*args: str, check: bool = True,
        env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, check=check, capture_output=True, text=True, env=env)


def tap(point: tuple[float, float], wait: float = 0.0) -> list[dict]:
    return [
        {"points": [list(point)], "phase": 1, "wait": wait},
        {"points": [list(point)], "phase": 2, "wait": 0.06},
    ]


def slide(start: tuple[float, float], delta: tuple[float, float], hold: float = 0.0,
          screen: tuple[float, float] = SCREEN_POINTS) -> list[dict]:
    """One finger down at `start`, optionally held still, then moved by `delta`.

    The finger moves at the speed where the cursor follows it exactly. Slower movement is reduced
    for precision and faster movement goes farther."""
    distance = math.hypot(delta[0] * screen[0], delta[1] * screen[1])
    steps = max(1, math.ceil(distance / (SLIDE_POINTS_PER_SECOND * SLIDE_STEP)))
    events = [{"points": [list(start)], "phase": 1, "wait": 0.0}]
    point = list(start)
    for i in range(1, steps + 1):
        point = [start[0] + delta[0] * i / steps, start[1] + delta[1] * i / steps]
        # SimulatorKit can't encode a move with no delay after the touch went down.
        events.append({"points": [point], "phase": 6,
                       "wait": max(hold, SLIDE_STEP) if i == 1 else SLIDE_STEP})
    events.append({"points": [point], "phase": 2, "wait": SLIDE_STEP})
    return events


def with_pan_slop(delta: tuple[float, float],
                  screen: tuple[float, float] = SCREEN_POINTS) -> tuple[float, float]:
    """Lengthen `delta` by the distance a finger moves before iOS reports a pan."""
    distance = math.hypot(delta[0] * screen[0], delta[1] * screen[1])
    factor = 1 + PAN_SLOP_POINTS / distance if distance else 1
    return delta[0] * factor, delta[1] * factor


def cursor_delta(state: dict, target: list[float]) -> tuple[float, float]:
    """Normalized touch motion that moves the cursor from its position to `target`.

    Blender's window coordinates start at the bottom left; touches start at the top left."""
    return ((target[0] - state["pointer"][0]) / state["width"],
            -(target[1] - state["pointer"][1]) / state["height"])


def press_drag(delta: tuple[float, float]) -> list[dict]:
    """Tap, then touch again and hold before moving: a left button drag at the cursor."""
    start = (0.45, 0.5)
    events = tap(start)
    second = slide(start, delta, hold=0.35)
    second[0]["wait"] = 0.12
    return events + second


def evaluate(tool: str, key: str, before: dict, started: dict, tapped: dict,
             finished: dict) -> list[str]:
    """Return the failed expectations. An empty list means the belt key worked.

    `before` is the fixture's state before any touch."""
    operator = OPERATORS[tool]
    failures = []
    if operator not in started["modal"]:
        failures.append(f"touch did not start {operator}: {started['modal']}")
    if operator not in tapped["modal"]:
        failures.append(f"a plain tap ended {operator}; the tool no longer needs the belt")
    if operator in finished["modal"]:
        failures.append(f"{operator} still running after the belt's {key} key")
    if tool == "knife" and not finished["vertices"] > started["vertices"]:
        failures.append(f"knife cut was not applied: {started['vertices']} -> "
                        f"{finished['vertices']} vertices")
    if tool == "line":
        if started["strokes"] != before["strokes"] + 1:
            failures.append(f"drawing did not add a line: {before['strokes']} -> "
                            f"{started['strokes']} strokes")
        expected = before["strokes"] + 1 if key == "return" else before["strokes"]
        if finished["strokes"] != expected:
            failures.append(f"line strokes {finished['strokes']}, expected {expected}")
    return failures


def fixture_ready(state: dict, launch: str) -> bool:
    """Whether this launch's fixture has set up its tool. Raise its setup error.

    The previous case's process can write once more before it is terminated, so samples from
    another launch are ignored, errors included."""
    if state.get("launch") != launch:
        return False
    if state.get("error"):
        raise RuntimeError(state["error"])
    return bool(state.get("targets"))


class Simulator:
    def __init__(self, udid: str, bundle: str, helper: Path, env: dict[str, str]) -> None:
        self.udid = udid
        self.bundle = bundle
        self.helper = helper
        self.env = env
        container = run("xcrun", "simctl", "get_app_container", udid, bundle, "data").stdout
        self.state_path = Path(container.strip()) / "tmp" / "modal-confirm.json"

    def send(self, events: list[dict]) -> None:
        subprocess.run([str(self.helper), self.udid], input=json.dumps(events), text=True,
                       env=self.env, check=True)

    def state(self, settle: float = 1.2) -> dict:
        time.sleep(settle)
        return json.loads(self.state_path.read_text())

    def launch(self, tool: str) -> dict:
        self.state_path.unlink(missing_ok=True)
        launch = str(time.time_ns())
        env = dict(os.environ, SIMCTL_CHILD_GHOST_IOS_MODIFIER_BELT="always",
                   SIMCTL_CHILD_MODAL_CONFIRM_TOOL=tool, SIMCTL_CHILD_MODAL_CONFIRM_LAUNCH=launch)
        run("xcrun", "simctl", "launch", "--terminate-running-process", self.udid, self.bundle,
            "--factory-startup", "--python-expr", FIXTURE, env=env)
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            if self.state_path.exists() and fixture_ready(self.state(0.5), launch):
                return self.state(3.0)
            time.sleep(0.5)
        raise RuntimeError("the fixture did not start")

    def aim(self, target: list[float]) -> dict:
        """Drag the relative cursor onto `target`, measuring where it lands each time."""
        state = self.state(0.0)
        # A freshly booted simulator drops touches for its first ten seconds or more, so nudge
        # until Blender has seen the pointer at least once.
        attempts = 25
        for attempt in range(attempts + 1):
            if state["pointer"][0] is not None:
                break
            if attempt == attempts:
                raise RuntimeError("Blender never received a pointer move from the touch slides")
            self.send(slide((0.5, 0.5), (0.02, 0.02)))
            state = self.state(1.0)
        for _ in range(8):
            dx, dy = cursor_delta(state, target)
            if abs(dx * state["width"]) < 12 and abs(dy * state["height"]) < 12:
                return state
            dx, dy = with_pan_slop((max(-0.3, min(0.3, dx)), max(-0.3, min(0.3, dy))))
            self.send(slide((0.5 - dx / 2, 0.5 - dy / 2), (dx, dy)))
            state = self.state(0.6)
        raise RuntimeError(f"cursor stopped at {state['pointer']}, aiming for {target}")

    def belt_key(self, key: str, output: Path) -> tuple[float, float] | None:
        """Open the belt and return the key's normalized center, or None if it has no such key."""
        def find() -> dict[str, tuple[float, float]]:
            hierarchy = json.loads(run("maestro", "--device", self.udid, "hierarchy").stdout)
            (output / "hierarchy.json").write_text(json.dumps(hierarchy))
            return element_centers(hierarchy, (HANDLE, *KEYS.values()))[0]

        centers = find()
        if KEYS[key] not in centers:
            self.send(tap(centers[HANDLE]))
            centers = find()
        return centers.get(KEYS[key])


def run_case(sim: Simulator, name: str, output: Path) -> list[str]:
    tool, key = CASES[name]
    case_output = output / name
    case_output.mkdir(parents=True, exist_ok=True)
    state = sim.launch(tool)
    targets = state["targets"]
    sim.aim(targets["a"])
    if tool == "knife":
        # Click where the cut starts, move to its end, click again: what a Pencil user does.
        sim.send(tap((0.45, 0.5)))
        start = sim.state(TAP_GAP)
        delta = cursor_delta(start | {"pointer": targets["a"]}, targets["b"])
        sim.send(slide((0.4, 0.5), with_pan_slop(delta)))
        sim.state(0.6)
        sim.send(tap((0.45, 0.5)))
        started = sim.state(TAP_GAP)
    else:
        delta = cursor_delta(state | {"pointer": targets["a"]}, targets["b"])
        for _ in range(4):
            sim.send(press_drag(delta))
            started = sim.state(TAP_GAP)
            if OPERATORS[tool] in started["modal"]:
                break
    sim.send(tap((0.45, 0.5)))
    tapped = sim.state(TAP_GAP)
    location = sim.belt_key(key, case_output)
    run("xcrun", "simctl", "io", sim.udid, "screenshot", str(case_output / "belt.png"),
        check=False)
    if location is None:
        finished = sim.state(0.0)
        failures = [f"the belt has no {key} key ({KEYS[key]})"]
    else:
        sim.send(tap(location))
        finished = sim.state(TAP_GAP)
        failures = []
    failures = evaluate(tool, key, state, started, tapped, finished) + failures
    (case_output / "result.json").write_text(json.dumps(
        dict(before=state, started=started, tapped=tapped, finished=finished,
             failures=failures), indent=1))
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--case", action="append", choices=sorted(CASES))
    args = parser.parse_args()
    with (args.app / "Info.plist").open("rb") as handle:
        bundle = plistlib.load(handle)["CFBundleIdentifier"]
    output = args.output
    output.mkdir(parents=True, exist_ok=True)

    developer = run("xcode-select", "-p").stdout.strip()
    env = dict(os.environ, DEVELOPER_DIR=developer)
    helper = output / "simulator_gesture_hid"
    subprocess.run(["xcrun", "clang", "-fobjc-arc", "-framework", "Foundation", "-framework",
                    "AppKit", str(Path(__file__).with_name("simulator_gesture_hid.m")), "-o",
                    str(helper)], check=True, env=env)

    runtime = json.loads(run("xcrun", "simctl", "list", "runtimes", "--json").stdout)
    ios = [r for r in runtime["runtimes"] if r["platform"] == "iOS" and r["isAvailable"]]
    udid = run("xcrun", "simctl", "create", "modal-confirm", DEVICE_TYPE,
               ios[-1]["identifier"]).stdout.strip()
    try:
        run("xcrun", "simctl", "boot", udid)
        run("xcrun", "simctl", "bootstatus", udid, "-b")
        run("xcrun", "simctl", "install", udid, str(args.app))
        sim = Simulator(udid, bundle, helper, env)
        failed = False
        for name in args.case or list(CASES):
            failures = run_case(sim, name, output)
            for failure in failures:
                print(f"FAIL {name}: {failure}", flush=True)
            if not failures:
                print(f"PASS {name}", flush=True)
            failed = failed or bool(failures)
        return 1 if failed else 0
    finally:
        run("xcrun", "simctl", "shutdown", udid, check=False)
        run("xcrun", "simctl", "delete", udid, check=False)


if __name__ == "__main__":
    sys.exit(main())
