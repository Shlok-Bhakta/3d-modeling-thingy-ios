# Repository guidance

Keep iOS-specific behavior in separate shim files; upstream Blender files should contain only the smallest necessary hook/call into those shims, with no iOS implementation logic unless unavoidable.

## Change workflow

Use this workflow for every feature, fix, or maintenance change in this port.

### Start from the current stack head

- Inspect the open pull requests before branching. Confirm the latest stacked PR, its head branch, its base branch, and its green commit.
- Branch from that exact head commit. Keep one change per stacked PR.
- Use a `story/`, `feat/`, or `refactor/` branch. The iOS preview workflow ignores other branch prefixes.
- When opening the PR, base the new PR on the previous PR branch, not Blender's default branch. State the parent PR in the description so reviewers can follow the stack.
- Do not create a GitHub issue unless the user asks for one. A normal change request can go straight into a branch and PR.
- Preserve unrelated work in the checkout. Stop if the intended edit overlaps unexplained local changes.

### Prove the behavior before fixing it

- Turn the reported behavior into a deterministic reproduction. Use the highest honest test layer available: device or simulator UI for interaction and lifecycle bugs, integration tests for system boundaries, and unit tests for isolated logic.
- Observe the regression fail before changing production code. A passing test written against broken code does not cover the bug.
- Source-text assertions are supporting checks. They do not replace a running reproduction for input, window lifecycle, rendering, threading, memory, or other user-visible behavior.
- Match the user's complete sequence, including repeated actions and timing-sensitive state. A test of the first open and close does not cover a bug that appears on the second close.
- Assert the final outcome. For example, require fresh main-loop ticks or a third successful window open instead of checking only that a callback exists.
- Keep reusable simulator or device reproductions in `build_files/ios/` and give their pure logic normal unit coverage under `build_files/ios/tests/`.

### Make the smallest isolated fix

- Keep UIKit, touch, Pencil, paths, clipboard, keyboard, and iOS window behavior inside iOS GHOST files or other iOS-owned files.
- Do not patch individual Blender editors when normal GHOST events or window state can express the behavior.
- Fix the state owner that is wrong. Do not hide a lifecycle bug by forcing a cursor, view, or flag back on at the end.
- Preserve working behavior outside the reproduction. Avoid unrelated cleanup in a fix PR.

### Build and test on the Mac

- Build products go under `BLENDER_IOS_ROOT` (`/Users/Shared/blender-ios` by default), never in the checkout.
- `build_files/ios/local_build.sh` mirrors the iOS PR preview workflow. Run `build_files/ios/local_build.sh doctor` first, then `--target simulator app` or `--target device app`. The dependency prefixes and host tools are cached, so an app build after a source change is incremental.
- Use `build_files/ios/local_build.sh --target simulator smoke` for the render gate. It creates temporary simulators and deletes them afterwards; do not leave simulators behind.
- Use `build_files/ios/local_build.sh --target simulator ui` for the UI suite. It runs every simulator UI harness through `build_files/ios/simulator_ui_suite.py`, each on its own temporary simulator, and takes hours. Run one case with `--ui-case NAME`; list them with `simulator_ui_suite.py --list`. Logs and `summary.json` go under `$BLENDER_IOS_ROOT/ui/`.
- Add every new `build_files/ios/simulator_*.py` harness to the suite's `CASES`, or to `NOT_IN_SUITE` with the reason it is not a pass/fail check. A unit test fails until you do.
- See the Local Mac build section of `docs/ios/HANDOFF.md` for the layout.

### Verify red, green, and the build

- Run the same reproduction again after the fix and confirm that it passes.
- Run focused tests while iterating, then the complete `build_files/ios/tests` suite.
- Compile every changed Objective-C++ or C++ unit. Link the full simulator or device app when the change crosses GHOST, GPU, rendering, window, or application lifecycle code.
- Run the on-device or simulator path when interaction feel or platform lifecycle is the acceptance criterion. Compilation alone cannot prove those behaviors.
- Check `git diff --check` and review the final diff before committing.

### Open and finish the stacked PR

- Commit and push only after local verification passes. Open a ready-for-review PR against the previous stack branch.
- Include the parent PR, the observed red failure, the fix, exact test commands, and results in the PR description.
- GitHub Actions does not run on this repository, so no CI run will appear on the PR. Do not wait or poll for one. The local Mac gate replaces CI.
- Before merging, run the gate on the Mac at the PR's head commit:

  ```sh
  build_files/ios/local_build.sh --target simulator test app smoke ui
  ```

- Every step must pass. When a UI case fails, read its `run.log`, fix a real failure, and rerun that case with `--ui-case NAME`. Run the whole `ui` step again when the fix can reach other cases.
- Also run `build_files/ios/local_build.sh --target device app ipa` when the change touches build configuration, dependencies, packaging, or device-only code.
- Add the gate results to the PR description, then merge the PR with a merge commit. Merge a stack from the bottom up: after a parent PR merges, change the next PR's base to `main`, then merge it.
- Do not hand off until the gate passes. Report the PR, commit, test evidence, and build result.
