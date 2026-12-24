# 3D Modeling Thingy

**A full 3D modeling app for iPhone and iPad.** It's based on Blender 5.3.1, keeps
the desktop interface, adds touch and Apple Pencil controls, and opens ordinary
`.blend` files.

### [Read the documentation](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/) · [Join the TestFlight beta](https://testflight.apple.com/join/xhRxnVr5) · [Common questions](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/faq/)

![3D Modeling Thingy running on an iPad](docs-media/overview/blender-ipad.webp)

> **Like it? Pretty please leave a star.** It takes a second, and it helps other
> people find the app.

## What you get

- **Two ways to use your finger.** Aim a cursor for precise work, or switch to
  touch mode and tap things directly.
- **Shift, Ctrl, Alt, Cmd, Esc, and Return on screen**, so you don't need a keyboard.
- **Apple Pencil** pressure, tilt, and hover, plus keyboards, mice, and trackpads.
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
2. [Learn the touch controls](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/controls/touch/), or
   [watch the short videos](https://shlok-bhakta.github.io/3d-modeling-thingy-ios/controls/video-guide/).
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
