---
title: Touch and gestures
description: Move the cursor, select objects, and navigate with touch gestures.
---

Watch the [short video guide](/3d-modeling-thingy-ios/controls/video-guide/)
for demonstrations of cursor targeting, navigation, and gesture edge cases.

There are two ways to use your finger. With the cursor, which is what you start
with, the screen works like a trackpad. In [touch mode](#touch-mode), you tap
things directly.

To use the cursor, drag one finger to move the cursor, then tap
anywhere to click at the cursor. To select a button, move the cursor over it
first. A tap directly on the button only works if the cursor is already there.

![The virtual cursor over the 3D Viewport](/3d-modeling-thingy-ios/touch/virtual-cursor.webp)

## Pointer and clicks

| Gesture | What it does |
| --- | --- |
| One-finger drag | Moves the virtual cursor. Use it to aim at a button, object, field, or node socket. |
| One-finger tap | Left click at the cursor. |
| Tap, then drag | Left-button drag. Tap once, put the same finger down again right away, then move. Use this for sliders, nodes, gizmos, and box selection. |
| One-finger triple tap | Double-click. Useful for renaming items and other controls that need a desktop double-click. |
| Two-finger hold | Right click. Hold for about 0.3 seconds, then release to open a context menu. Keep holding and move for a right-button drag. |

The cursor moves farther when you swipe quickly. Slow down for small targets.

It also wraps around the screen. Push it past the right edge and it comes back
on the left; the top and bottom work the same way. That lets you keep moving
during a long drag or transform without running out of screen.

Some tools hide the cursor while you're using them. It comes back when
you finish the operation.

## Touch mode

Tap the wrench button in a corner of the screen, then tap **Cursor**. The key
changes to **Touch**, and the cursor goes away. Tap it again to get the cursor
back. The app remembers your choice.

In touch mode your finger works like a mouse with its button held down:

| Gesture | What it does |
| --- | --- |
| One-finger tap | Left click where you tap. |
| Double tap | Double-click, for renaming and similar controls. |
| One-finger drag | Left-button drag from where you put your finger down. Use it for sliders, gizmos, nodes, and box selection. |
| Two-finger hold | Right click between your fingers. |
| Two-finger drag, pinch, three-finger drag | The same navigation as with the cursor, but in the editor under your fingers. |

Undo, Redo, and Search taps don't change.

Touch mode is quicker for buttons, menus, sculpting, and moving things with
gizmos. Switch back to the cursor for small targets that your finger would
cover, such as single vertices. The cursor is also better for tools that
follow the pointer before you click, such as **Object > Transform > Move**. In
touch mode the first touch confirms them.

Pencil, mouse, and trackpad work the same in both. The key is hidden while a
hardware keyboard is connected, like the other on-screen keys.

## Shift, Ctrl, Alt, and Cmd

The wrench button in a corner of the screen opens Shift, Ctrl, Alt, Cmd, Esc,
and Return keys, along with the [touch mode](#touch-mode) switch and **Help**,
which opens this guide. Tap the button again to tuck everything away.

| Key action | What it does |
| --- | --- |
| Hold | The key stays down while your finger is on it, like a keyboard key. |
| Tap | The key applies to your next click, then turns off. |
| Double tap | The key stays on for every click until you tap it again. A bar under the key shows it's locked. |

To select several objects, faces, or Outliner items, tap **Shift**, then click
the next item. Double tap **Shift** to keep adding items. In the Outliner,
**Ctrl** adds items and **Shift** selects a range.

**Cmd** is for shortcuts you've set up with Command, such as keymaps brought
over from a Mac. Blender's own Command shortcuts also work with **Ctrl**.

Some tools keep running until you confirm or cancel them, such as the Knife and
Grease Pencil's Line, Arc, and Curve tools. Tap **Return** to finish, or **Esc**
to cancel. These two work like keyboard keys and never stay on.

Tapped and locked keys only apply to clicks and drags. Two-finger orbit and
other navigation gestures keep working normally between clicks.

Drag the wrench button to move it. It snaps to the nearest corner and stays
there next time. The keys fade while the cursor is over them, so you can see
what's underneath. They hide while a hardware keyboard is connected.

## Moving around an editor

With the cursor, first move it into the editor you want to use. Gestures go to
the editor under the cursor. In touch mode they go to the editor under your
fingers.

| Gesture | 3D Viewport | Shader Editor, Geometry Nodes, and other 2D editors |
| --- | --- | --- |
| Two-finger drag | Orbit | Pan the canvas or scroll |
| Pinch | Zoom | Zoom |
| Three-finger drag | Pan | Use two fingers for ordinary 2D panning |

You can drag with two fingers and pinch at the same time to orbit and zoom.

In the Shader Editor, move the cursor over the nodes, then use two fingers to
pan and pinch to zoom. To move a node or connect sockets, aim the cursor, tap,
then press again and drag.

The same cursor rule applies to the Outliner, timeline, and Properties. Move
the cursor there before trying to scroll or zoom.

## Undo, redo, and search

| Gesture | Command |
| --- | --- |
| Two-finger tap | Undo |
| Three-finger tap | Redo |
| Four-finger tap | Search, the same as `F3` |

Keep these taps quick and still. Holding two fingers starts a right click;
moving them starts navigation.
