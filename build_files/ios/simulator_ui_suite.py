#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Run every simulator UI harness against one simulator Blender.app.

Each case is one of the repository's `simulator_*.py` harnesses. A case that needs
a booted device gets a new simulator from the newest iOS runtime, which is deleted
afterwards. Harnesses that create their own simulator are left to do so. Nothing
depends on simulators that already exist, and the runner always passes --device, so
it never drives a simulator someone else booted.

Every case writes its log under --output/<case>/. A summary goes to
--output/summary.json. The exit status is nonzero when any case fails.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
IPAD = "com.apple.CoreSimulator.SimDeviceType.iPad-Pro-13-inch-M5-12GB"
IPHONE = "com.apple.CoreSimulator.SimDeviceType.iPhone-17-Pro"


@dataclass(frozen=True)
class Case:
    name: str
    script: str
    args: tuple[str, ...] = ()
    # None: the harness creates its own simulator. Otherwise a device type to create.
    device: str | None = None
    output: bool = True
    timeout: int = 45 * 60
    tags: frozenset[str] = field(default_factory=frozenset)


CASES = (
    Case("first-launch-iphone", "simulator_first_launch.py"),
    Case("first-launch-ipad", "simulator_first_launch.py", ("--ipad",)),
    Case("quick-setup", "simulator_quick_setup.py"),
    Case("window-lifecycle-iphone", "simulator_window_lifecycle.py", device=IPHONE, output=False),
    Case("window-lifecycle-ipad", "simulator_window_lifecycle.py", device=IPAD, output=False),
    Case("command-keymaps", "simulator_command_keymaps.py", device=IPAD, output=False),
    Case("compute-failure", "simulator_compute_failure.py", device=IPAD, output=False),
    Case("file-access-iphone", "simulator_file_access.py", ("--slow-provider",), device=IPHONE),
    Case("file-access-ipad", "simulator_file_access.py", ("--slow-provider",), device=IPAD),
    Case("file-drop", "simulator_file_drop.py", device=IPAD),
    # EEVEE F12 holds the main loop until the render finishes, as in desktop Blender, so the
    # render check runs Cycles. EEVEE output is covered by `local_build.sh smoke`.
    Case("feedback-files", "simulator_feedback_files.py", ("--render-engine", "CYCLES"),
         device=IPAD, timeout=90 * 60),
    Case("modifier-belt", "simulator_modifier_belt.py"),
    Case("modal-confirm", "simulator_modal_confirm.py"),
    Case("settings-location", "simulator_settings_location.py"),
    Case("hardware-input", "simulator_hardware_input.py", timeout=120 * 60),
    Case("interchange-gltf-bridges", "simulator_interchange.py", ("--check", "gltf-bridges")),
    Case("interchange-ktx", "simulator_interchange.py", ("--check", "ktx")),
    Case("interchange-otio", "simulator_interchange.py", ("--check", "otio")),
    Case("interchange-usd", "simulator_interchange.py", ("--check", "usd")),
    Case("extensions", "simulator_extensions.py", tags=frozenset({"network"})),
    Case("memory-soak", "simulator_memory_soak.py", device=IPAD, output=False,
         tags=frozenset({"slow"})),
)

# Harnesses that are not pass/fail gates, with the reason. A new simulator_*.py
# harness must be added to CASES or listed here (test_simulator_ui_suite checks).
NOT_IN_SUITE = {
    "simulator_render_smoke.py": "run by `local_build.sh smoke` on an iPhone and an iPad",
    "simulator_gesture_gallery.py": "replays recorded gesture recipes for documentation",
    "simulator_gesture_probe.py": "runs inside Blender's Python console, not from the host",
}


def run(*args: str, timeout: int = 300) -> str:
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"{' '.join(args[:4])} failed ({result.returncode}):\n"
                           f"{result.stdout}{result.stderr}")
    return result.stdout


def newest_ios_runtime() -> str:
    runtimes = json.loads(run("xcrun", "simctl", "list", "runtimes", "--json"))["runtimes"]
    ios = [r for r in runtimes if r.get("platform") == "iOS" and r.get("isAvailable")]
    if not ios:
        raise RuntimeError("no available iOS simulator runtime")
    return max(ios, key=lambda r: tuple(int(p) for p in r["version"].split(".")))["identifier"]


def simulator_name(case: str, device_type: str) -> str:
    # Several harnesses only accept devices whose name contains "iPhone" or "iPad".
    family = "iPad" if ".iPad-" in device_type else "iPhone"
    return f"Blender UI {family} {case}"


class Simulator:
    """A simulator that exists only for one case."""

    def __init__(self, name: str, device_type: str, runtime: str):
        self.udid = run("xcrun", "simctl", "create", simulator_name(name, device_type),
                        device_type, runtime).strip()

    def boot(self) -> None:
        run("xcrun", "simctl", "boot", self.udid)
        run("xcrun", "simctl", "bootstatus", self.udid, "-b", timeout=600)

    def delete(self) -> None:
        for action in ("shutdown", "delete"):
            subprocess.run(("xcrun", "simctl", action, self.udid), capture_output=True)


def command(case: Case, app: Path, output: Path, device: str | None) -> list[str]:
    arguments = [sys.executable, str(HERE / case.script), "--app", str(app), *case.args]
    if device:
        arguments += ["--device", device]
    if case.output:
        arguments += ["--output", str(output)]
    return arguments


def run_case(case: Case, app: Path, root: Path, runtime: str) -> dict:
    output = root / case.name
    output.mkdir(parents=True, exist_ok=True)
    log = output / "run.log"
    started = time.monotonic()
    simulator = None
    status, detail = "fail", ""
    try:
        if case.device:
            simulator = Simulator(case.name, case.device, runtime)
            simulator.boot()
        arguments = command(case, app, output, simulator.udid if simulator else None)
        with log.open("w") as handle:
            handle.write("$ " + " ".join(arguments) + "\n")
            handle.flush()
            result = subprocess.run(arguments, stdout=handle, stderr=subprocess.STDOUT,
                                    timeout=case.timeout, cwd=HERE.parent.parent)
        status = "pass" if result.returncode == 0 else "fail"
        detail = f"exit {result.returncode}"
    except subprocess.TimeoutExpired:
        detail = f"timed out after {case.timeout} s"
    except Exception as error:  # Simulator setup failures still count as a failed case.
        detail = str(error).strip().splitlines()[0] if str(error).strip() else repr(error)
        with log.open("a") as handle:
            handle.write(f"\nrunner: {error}\n")
    finally:
        if simulator:
            simulator.delete()
    return {"case": case.name, "status": status, "detail": detail, "log": str(log),
            "seconds": round(time.monotonic() - started)}


def select(only: list[str], skip: list[str], skip_tags: list[str]) -> list[Case]:
    names = {case.name for case in CASES}
    unknown = sorted(set(only + skip) - names)
    if unknown:
        raise SystemExit(f"unknown case: {', '.join(unknown)} (see --list)")
    return [case for case in CASES
            if (not only or case.name in only) and case.name not in skip
            and not case.tags & set(skip_tags)]


def device_hub_running() -> bool:
    """While Xcode's DeviceHub is open, hardware keys injected into a simulator do not
    reach the app, so the keyboard checks in hardware-input fail."""
    return subprocess.run(["pgrep", "-x", "DeviceHub"], stdout=subprocess.DEVNULL).returncode == 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--app", type=Path, help="Simulator Blender.app")
    parser.add_argument("--output", type=Path, help="Folder for logs and the summary")
    parser.add_argument("--only", action="append", default=[], metavar="CASE")
    parser.add_argument("--skip", action="append", default=[], metavar="CASE")
    parser.add_argument("--skip-tag", action="append", default=[], metavar="TAG",
                        help="Skip cases with this tag (network, slow)")
    parser.add_argument("--list", action="store_true", help="List the cases and exit")
    args = parser.parse_args()

    cases = select(args.only, args.skip, args.skip_tag)
    if args.list:
        for case in cases:
            where = "own simulator" if case.device is None else case.device.rsplit(".", 1)[1]
            tags = f" [{', '.join(sorted(case.tags))}]" if case.tags else ""
            print(f"{case.name:28} {case.script} ({where}){tags}")
        return 0
    if not args.app or not args.output:
        parser.error("--app and --output are required unless --list is given")
    app = args.app.resolve()
    if not (app / "Info.plist").is_file():
        parser.error(f"not an app bundle: {app}")
    if device_hub_running():
        parser.error("quit DeviceHub first: while it is open, injected keys do not reach "
                     "the app")
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MAESTRO_CLI_NO_ANALYTICS", "1")
    os.environ.setdefault("MAESTRO_CLI_ANALYSIS_NOTIFICATION_DISABLED", "true")

    runtime = newest_ios_runtime()
    results = []
    for index, case in enumerate(cases, 1):
        print(f"[{index}/{len(cases)}] {case.name} ...", flush=True)
        result = run_case(case, app, root, runtime)
        results.append(result)
        print(f"[{index}/{len(cases)}] {result['status'].upper()} {case.name} "
              f"({result['seconds']} s, {result['detail']})", flush=True)
        (root / "summary.json").write_text(json.dumps(
            {"app": str(app), "runtime": runtime, "results": results}, indent=2))

    failed = [r for r in results if r["status"] != "pass"]
    print(f"\n{len(results) - len(failed)}/{len(results)} UI cases passed")
    for result in failed:
        print(f"  FAIL {result['case']}: {result['detail']} (log: {result['log']})")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
