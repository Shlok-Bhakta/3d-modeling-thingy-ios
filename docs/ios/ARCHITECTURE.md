# 3D Modeling Thingy architecture

## Output lanes

The simulator and device products share source and immutable dependency
manifests, but never share build directories.

- **Simulator lane:** arm64 iOS Simulator, locally runnable, toolchain-required
  local/ad-hoc signing permitted. iPhone and iPad share this one product
  (`UIDeviceFamily` 1,2; bundle id `org.blenderfoundation.blender.ios`).
- **Device handoff lane:** arm64 iOS, packaged as one universal iPhone+iPad IPA
  without team, identity, profile, signer entitlements, `_CodeSignature`, or
  embedded Mach-O signature. It is not runnable until the owner signs it later.
  Simulator and device build directories remain split.

## Layer boundaries

| Layer | Responsibility | First proof |
| --- | --- | --- |
| Environment | Pinned refs, SDK, storage, resource limits | Doctor report |
| Dependency builder | Cross-compiled immutable installs and host-tool split | Per-library ABI audit |
| CMake/Xcode | SDK, triple, deployment target, feature and signing modes | Configure contract |
| UIKit lifecycle | Scene/view ownership and lifecycle transitions | Ordered boot markers |
| GHOST | System, window, context, events and coordinates | Compile tests, then event loop |
| GPU/Metal | Drawable, submission, framebuffer and memory behavior | Clear frame, then Workbench cube |
| Input/UI | Pure translation plus WM/keymap integration | Host unit tests, then injected input |
| Resources/Python | Bundle paths, startup data, interpreter/modules | `bpy.app.version` and NumPy runtime markers |
| Files | Sandbox paths and document access | Simulator-container round trip |

## Python native-code packaging

The iOS product embeds `Python.framework` and stores pure Python under
`Assets/5.2/python`. CPython and third-party extension modules cannot remain as
loose `.so` files in that resource tree. The install pass moves each extension
to a uniquely named framework under `Blender.app/Frameworks`, leaves a `.fwork`
import marker at the original module path, and records the reverse mapping in
the framework. This makes every executable image independently signable while
preserving normal Python import names.

Physical-device and simulator extensions are always built separately. A shared,
disposable native virtual environment supplies pinned build frontends while
target CPython sysconfig data and SDK-pinned compiler/linker wrappers expose the
selected iOS ABI. NumPy consumes the generated Meson cross file. zstandard uses
the same environment through setuptools and statically absorbs the target zstd
library. Output wheel tags, Mach-O platforms, deployment targets, and Python
framework dependencies are audited before packages are copied into Blender.

CPython does not expose child-process multiprocessing on iOS. Blender services
that use a subprocess only to stay off the UI thread must provide an iOS worker
transport behind the same queue/report interface. The Extensions and remote
asset-library downloader uses a bidirectional in-process channel and daemon
thread on iOS; desktop platforms retain the spawn-based process context.

## UIKit scene and window ownership

The bundle declares one `UIWindowScene` because Blender currently has one
process-wide GHOST system and one desktop session. `IOSSceneDelegate` starts
Blender from `scene:willConnectToSession:options:`, owns foreground activation
events, and receives scene-routed document URLs. The app delegate retains
process-wide security-scoped document handles and releases them at termination.

Every GHOST window uses `initWithWindowScene:` against that active scene.
Initial geometry comes from the scene coordinate space, and refresh rate comes
from the scene's screen. The Metal view is pinned to the scene window bounds and
keeps a flexible width and height. No production GHOST path reads
`UIScreen.mainScreen`. MetalKit drawable-size callbacks call the normal GHOST
window-size handler, which updates Blender's drawing context before queuing the
resize event.

The Metal overlay framebuffer is sized from `MTKView.drawableSize`, which is
already expressed in native pixels for the current window and display. A
temporary zero-sized drawable during scene deactivation or live resize keeps
the last valid backing texture until UIKit publishes a drawable again.
Contexts without a UIKit window use a neutral 1 by 1 view; they never guess a
particular iPhone resolution.

Blender's client bounds also come directly from `MTKView.drawableSize`. GHOST
derives its point-to-pixel ratio from the drawable size divided by the current
view bounds. It does not force `UIScreen.scale` onto MetalKit. This distinction
matters when Display Zoom or another display mode gives UIKit's logical
coordinate space a different scale from the native Metal backing. Using one
measured backing ratio for rendering, pointer events, and keyboard placement
keeps all three aligned.

Each `drawInMTKView` delegate callback opens exactly one presentation frame.
Blender may request several swaps while processing that callback, but the
window stores one pending-present bit and submits only the newest overlay at
the callback boundary. The context independently guards against more than one
drawable submission in the same frame. Presentation state belongs to the
context; it never depends on a process-global or unretained drawable pointer.

GHOST keeps its public coordinate contract in native pixels. UIKit conversion
APIs use points, so the iOS window divides by the current view backing ratio,
converts through `UIWindowScene.coordinateSpace`, and rounds the result back to
native pixels. UIKit and GHOST both use a top-left origin on iOS, so this path
does not inherit AppKit's Y-axis inversion. Cached pointer locations remain in
client coordinates; cursor polling converts them back to scene screen
coordinates. Programmatic cursor updates perform the inverse conversion before
emitting a client-space event. UIKit cannot warp the physical system pointer.

The UIKit input window uses manual Objective-C reference counting. It owns each
gesture recognizer, Pencil interaction, text field, toolbar item, and saved
cancel string that it allocates. `invalidateInput` detaches targets and
delegates before the C++ GHOST window releases UIKit. It also disables edit-end
callbacks before resigning the text field. Keyboard results live in an owned
`std::string`; a pointer returned by `NSString.UTF8String` is copied before the
field changes or releases its string. Empty edits therefore return a stable
empty C string instead of a dangling pointer or `nullptr`.

Blender's normal text-edit activation is the authority for showing the native
iOS keyboard. The interface layer passes the edit buffer, selection, button
rectangle, and tooltip through GHOST, then retrieves the final owned string
before Blender's existing apply path evaluates it. UIKit always exposes the
full keyboard because numeric fields also accept expressions, units, and driver
shortcuts. Autocorrection and smart punctuation are disabled. The native field
overlays rather than resizes Blender's desktop layout, while its accessory bar
keeps the active value and Done/Cancel actions visible. Selection is restored
after first-responder activation because UIKit resets it during activation.
After hide, GHOST returns the captured string without rereading the cleared
UIKit field, whose `text` property normalizes to an empty string.

Apple Pencil tablet state begins with the Pencil touch rather than waiting for
its first movement. Only that tracked touch may update or end the tablet
session, so an unrelated finger ending cannot erase pressure during a
simultaneous gesture. Force is normalized only when UIKit provides a positive
maximum and pressure plus both tilt axes are clamped to GHOST's documented
ranges.

Touch navigation preserves direct manipulation while exposing the desktop
viewport operators through GHOST's existing trackpad events. A one-finger tap
or drag is exclusively left-button input for selection and tools; it never
emits a trackpad-scroll event. The press is anchored at the initial touch and
later motion updates only the cursor, preventing a fast selection drag from
briefly rotating the viewport. Two-finger drag keeps Blender's orbit behavior,
pinch remains trackpad zoom, and three-finger drag carries an event-local Shift
modifier through GHOST so the window manager selects the default Shift+Trackpad
Pan mapping without changing persistent keyboard state. A direct one-finger double
tap emits a balanced right click at the first tap's cached position. The normal
single tap waits for the double-tap recognizer to fail so both actions cannot
fire. Every recognizer is detached and released with its GHOST window.

## No first-launch guide

The app opens straight into Blender. An earlier four-page gesture guide was
presented as a modal sheet on first launch, but on an iPhone in landscape it was
taller than the screen. Its buttons were laid out outside the card, where they
could not receive touches, so people without a hardware keyboard could not
dismiss it. The guide was removed; TestFlight notes link to the public
documentation instead. `build_files/ios/simulator_first_launch.py` checks that a
fresh install on an iPhone in landscape reaches Blender with nothing over it.

Blender's own splash screen carries the two things a new user needs instead.
`release/ios/scripts/startup/ios_splash.py`, which `creator_ios.cmake` installs
next to Blender's startup scripts, adds a **Cursor** or **Touch** choice and a
link to the user guide to Quick Setup, and the link to the regular splash. The
upstream splash menus are unchanged. The choice is the same one the belt's
Cursor key switches, reached through the `_ios_touch_mode` Python module.

In cursor mode a tap clicks at the cursor, which new users don't know yet. While
Quick Setup is open, `wm_platform_ios.cc` therefore lets a tap on a button press
that button. The cursor still shows and a swipe still moves it, so people see
what they are choosing. After a swipe, a tap beside the buttons clicks at the
cursor. Taps outside Quick Setup don't close it on iOS, through one condition in
`interface_handlers.cc`. `simulator_quick_setup.py` covers this.

A finger jumps to a button without passing over it first. Blender needs one pass
of its main loop to leave the button of the previous tap and highlight the new
one, so a press sent together with the jump hits nothing. `GHOST_IOSEventHold.hh`
holds everything that follows such a jump for one pass, in order.

## App branding

The app is not Blender, so iOS builds do not show Blender's logo. The app icon
is `release/ios/modeling3d.icon`. `wm_platform_ios.cc` points Blender's
existing `BLENDER_CUSTOM_SPLASH` override at `release/ios/splash.png`, or at
`splash_compact.png` where the full image would push Quick Setup's Continue
button off a short screen. `creator_ios.cmake` installs both under
`datafiles/ios`; `generate_splash.swift` redraws them. `platform_ios.cmake` sets `BLENDER_PLATFORM_ICONS_SVG_DIR`, and
the icon list in `editors/datafiles/CMakeLists.txt` takes any SVG found there
in place of Blender's. `release/ios/icons_svg` replaces `blender` (the top bar
menu, file browser and About icons) and `blender_logo_large`. The Donate to
Blender link stays.

## Dropping files from other apps

`GHOST_IOSFileDrop.mm` adds a `UIDropInteraction` to every Blender window and
accepts any file. While a drag is over the window, Blender's cursor follows it,
so the editor under the cursor highlights and receives the drop the same way it
does on the desktop. The dropped paths go through GHOST's existing
`GHOST_kEventDraggingDropDone` event, so Blender's own drop handlers decide what
happens: open or append a .blend, import a model, load an image.

`GHOST_IOSFileDropLoad.mm` turns the dropped items into paths off the main
thread. A file offered in place, such as one dragged from the Files app, keeps
its location, so textures next to a .blend still resolve; its security scope
stays open for the session. Anything else, such as a photo, is copied into
`Documents/Dropped Files` first, because UIKit deletes its temporary copy as
soon as the load returns. That folder shows up in the Files app.

`build_files/ios/tests/test_file_drop_runtime.py` runs the loader on macOS with
real item providers. `build_files/ios/simulator_file_drop.py` drags an OBJ onto
the 3D viewport through UIKit in the simulator and confirms Blender imports it.

## Metal ownership and memory soak

The generic Metal backend follows Objective-C's create rule: objects returned
by `new...` already have an owning reference and must not be retained again.
The context owns and releases its null buffers and buffer-clear pipeline once.
Compute pipeline cache entries are C++ allocations, so shader teardown releases
their Objective-C pipeline/function members and deletes every cache record.
The texture utility destructor visits each cache exactly once. These are shared
Metal-backend rules rather than iOS-only branches, which keeps a forward port
small and preserves desktop behavior.

`build_files/ios/simulator_memory_soak.py` installs the production app, enters
EEVEE rendered shading, and continuously changes the scene for a 60-second
warmup plus a five-minute sample window. It records resident memory and runs
`leaks` against the live process before and after sampling. The gate fails for
any application-owned leak root or positive leak growth and separately reports
stable simulator-driver roots. RSS is evaluated over the latter half so shader
and pipeline cache warmup is not mistaken for an unbounded leak.

## Cycles render boundary

The accepted Cycles fallback is the portable CPU renderer backed by a static
arm64 iOS oneTBB archive. Simulator and device profiles also compile the native
Cycles Metal device from the target SDK. iOS enumeration admits only tier-2
argument-buffer GPUs because the Cycles bindless kernel exceeds tier-1 resource
limits. The iOS Simulator exposes a tier-1 pseudo-GPU capped at 31 buffers, so
it is intentionally hidden and CPU acceptance remains authoritative there.
The unsigned physical-device build contains the tier-2 Metal path, but a signed
real-device render is still required before Metal becomes an accepted runtime
lane. Embree, OSL, path guiding, and the TBB malloc proxy remain off. Blender's
Metal viewport is a separate backend and remains enabled.

iOS arm64 builds do not run host-default x86 feature probes or inject SSE/AVX
flags. Native half conversion includes the arm64 NEON declarations directly,
while the initial CPU kernel remains the portable correctness baseline. An
opt-in post-startup acceptance path waits until the desktop Cycles add-on is
registered, selects either CPU or Metal, renders the startup scene at one
sample, writes and validates an 8 by 8 PNG in the application sandbox, removes
it, and restores the scene and device-preference settings. Current simulator
evidence exercises CPU; `BLENDER_IOS_CYCLES_SMOKE=METAL` is reserved for a
tier-2 physical device.

## Boot observability

Runtime progress is an ordered stream:

```text
process -> app_delegate -> scene_connected -> ghost_system -> window_created
-> metal_context -> blender_main -> first_frame -> event_loop
```

The runner records the last stage, stage latency, process exit, crash path, and
bounded console tail. Configure, build, bundle, and launch logs remain separate.

## Donor policy

`origin/ios` is a behavioral specification and patch library, not a merge
parent. Dependency-builder changes are transplanted mechanically after the
generic framework exists. GHOST, UIKit lifecycle, Metal, Python, and signing
seams are reimplemented against v5.2 APIs under targeted tests.
