# 3D Modeling Thingy

**Desktop Blender's tools and interface on iPhone and iPad.** It's based on Blender 5.3.1,
adds touch and Apple Pencil controls, and opens ordinary `.blend` files.

### [Read the guide](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/) · [Join the TestFlight beta](https://testflight.apple.com/join/xhRxnVr5) · [Watch the videos](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/controls/video-guide/) · [Common questions](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/faq/)

[![Orbiting, zooming, and moving a model with fingers on an iPad](docs-media/readme/hero.webp)](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/controls/video-guide/)

> **Like it? Pretty please leave a star.** It takes a second, and it helps other
> people find the app.

## Already know Blender? You know this app

The goal is parity with the desktop version: the same tools, menus, editors, and files.
The guide assumes you've used Blender on a computer and covers only what's different here.

| Aim a cursor, tap to click | Or touch things directly |
| --- | --- |
| ![Aiming the cursor with one finger, then tapping to select](docs-media/readme/cursor-aim-tap.webp) | ![Sculpting with one finger and orbiting with two](docs-media/readme/touch-sculpt.webp) |
| **Model without a keyboard** | **Pinch and pan any editor** |
| ![Entering Edit Mode and extruding a face](docs-media/readme/task-extrude.webp) | ![Zooming and panning the node editor](docs-media/readme/nodes.webp) |

| On a computer | With your fingers |
| --- | --- |
| Orbit, pan, zoom | Drag two fingers, drag three fingers, pinch |
| Right click | Hold two fingers |
| Undo, redo | Tap with two fingers, tap with three |
| `F3` search | Tap with four fingers |
| `Shift`, `Ctrl`, `Esc`, `Return` | Tap the wrench for on-screen keys |

[See the full list](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/what-is-different/), including `Tab`, `G`, `Shift A`, and the numpad.

## What you get

- **Two ways to use your finger.** Aim a cursor for precise work, or switch to
  touch mode and tap things directly.
- **Your usual gear.** Apple Pencil pressure, tilt, and hover, plus keyboards, mice, and
  trackpads with Blender's shortcuts.
- **Workbench, EEVEE, and Cycles.** Cycles renders on the CPU, or on the GPU on
  compatible devices.
- **Your own files.** Open projects from the Files app, cloud folders, and network
  shares.

Some desktop features aren't available, including OSL, Hydra rendering, and
add-ons that need desktop programs. Check
[what doesn't work](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/limitations/) before you bring
a project over.

## Get started

1. [Install the app](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/install/). You need iOS or
   iPadOS 18 or newer.
2. [Learn the touch controls](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/controls/touch/), then see
   [everyday tasks](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/workflow/everyday-tasks/) and
   [settings worth changing](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/workflow/settings/).
3. Stuck? Tap the wrench button in the app, then **Help**, or read the
   [common questions](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/faq/).

Found a bug? [Open an issue](https://github.com/Shlok-Bhakta/3d-modeling-thingy-ios/issues)
with your device, iOS version, and what you were doing.

For modeling tools and other features inherited from Blender, see the
[Blender Manual](https://docs.blender.org/manual/en/5.3/).

## Build it yourself

You need a Mac with Xcode. Check your setup, then build the app:

```sh
build_files/ios/local_build.sh doctor
build_files/ios/local_build.sh dev      # DevBlender, for testing
build_files/ios/local_build.sh release  # 3D Modeling Thingy
```

Both make an unsigned IPA from one shared build cache, and the two apps can be
installed side by side. The
[iOS handoff](docs/ios/HANDOFF.md) has the full instructions, and the
[architecture notes](docs/ios/ARCHITECTURE.md) explain how the port works. The
[docs-site README](docs-site/README.md) covers the documentation site.

## Relationship to Blender

3D Modeling Thingy is an independent app built from
[Blender's](https://www.blender.org) source code. It is not affiliated with or
endorsed by the Blender Foundation. Please report problems with this app here, not
to Blender.

## License

Blender is licensed under the GNU General Public License, version 3.
This fork retains the upstream copyright notices and licenses. Individual files
may use a different, compatible license. See [COPYING](COPYING) and the license
files in the source tree.
