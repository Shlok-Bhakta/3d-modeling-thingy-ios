---
title: Common questions
description: Quick answers when 3D Modeling Thingy doesn't do what you expect.
---

Can't find your answer? [Search the reported problems](https://github.com/Shlok-Bhakta/3d-modeling-thingy-ios/issues?q=is%3Aissue)
or [open a new one](https://github.com/Shlok-Bhakta/3d-modeling-thingy-ios/issues/new).

## Touch and the cursor

### Where's my shortcut?

[Coming from desktop Blender](/3d-modeling-thingy-ios/what-is-different/#shortcuts) lists what to tap
instead of `Tab`, `G`, `Shift A`, `N`, and the rest.

### Why doesn't tapping a button press it?

You're using the cursor, which works like a trackpad. Drag one finger to move it
onto the button, then tap anywhere. It's the default unless you picked **Touch** in
Quick Setup.

To tap things directly, tap the wrench button in a corner of the screen, then tap
**Cursor** so it changes to **Touch**. See [touch mode](/3d-modeling-thingy-ios/controls/touch/#touch-mode).

### How do I drag a slider, a gizmo, or a selection box?

With the cursor: aim at it, tap, then put your finger down again right away and
drag. In touch mode: put your finger on it and drag.

### Which one should I use?

Touch mode is quicker for buttons, menus, sculpting, and gizmos. The cursor is
better for small targets your finger would cover, like single vertices. You can
switch whenever you like.

### How do I right click or double-click?

Hold two fingers still for about 0.3 seconds, then lift them, to right click. For
a double-click, tap three times with the cursor, or twice in touch mode.

### Two fingers scroll the wrong panel

With the cursor, gestures go to the editor under the cursor, not the one under
your fingers. Move the cursor there first, or use touch mode.

### The wrench button is gone

It hides while a hardware keyboard is connected, including a keyboard case.
Disconnect the keyboard and the button comes back. You need it to switch touch
mode.

### How do I finish the Knife tool without a keyboard?

Tap the wrench button, then **Return** to finish or **Esc** to cancel.
The same goes for Grease Pencil's Line, Arc, and Curve tools.

## Windows and files

### How do I close Preferences or the file browser?

Tap the round button at the bottom left of the window.

### Why can't I see my files?

iOS only lets the app open folders you've allowed. In the file browser, tap the
folder-plus button at the bottom left and choose the folder. See
[Add an external folder](/3d-modeling-thingy-ios/workflow/files-and-windows/#add-an-external-folder).

### Where are my projects and settings?

In the Files app, under **On My iPad** or **On My iPhone**, then
**3D Modeling Thingy**. Deleting the app deletes that folder, so keep copies
somewhere else. See [Files and windows](/3d-modeling-thingy-ios/workflow/files-and-windows/).

## Rendering

### Where is F12?

Use **Render > Render Image** in the top bar.

### Cycles says "Failed to create OIDN CPU device"

That's a bug in TestFlight build 13 and older when denoising is on. Update the
app. If you can't, turn off **Denoise** for both Viewport and Render in
Render Properties.

### The app closes during a render or in a big scene

iOS closes apps that use too much memory. Save first, then try smaller textures, a
smaller image, or fewer samples. See [Rendering](/3d-modeling-thingy-ios/workflow/rendering/).

### Everything is too small

Open **Edit > Preferences > Interface**, raise **Resolution Scale**, and tap **Save
Preferences**. See [Settings worth changing](/3d-modeling-thingy-ios/workflow/settings/#make-the-interface-bigger).

### My settings go back after I close the app

Tap **Save Preferences** at the bottom left of the Preferences window. iOS closes the app
without a normal quit, so changes aren't saved for you. See
[Save your preferences](/3d-modeling-thingy-ios/workflow/settings/#save-your-preferences).

## Add-ons

### Will my add-on work?

Add-ons written only in Python often do. Add-ons that include
desktop programs or libraries don't. See
[Add-ons and extensions](/3d-modeling-thingy-ios/limitations/#add-ons-and-extensions).

### Get Extensions is empty

Turn on **Allow Online Access** under **Edit > Preferences > System > Network**, then tap
**Save Preferences**.

## The app itself

### Is this Blender?

It's an independent app built from Blender's source code. The Blender Foundation
doesn't make, support, or endorse it, so please report problems
[here](https://github.com/Shlok-Bhakta/3d-modeling-thingy-ios/issues) and not to Blender.

### Is it free?

Yes, and it's open source. If you like it, pretty please
[leave a star on GitHub](https://github.com/Shlok-Bhakta/3d-modeling-thingy-ios).

### How do I report a bug?

[Open an issue](https://github.com/Shlok-Bhakta/3d-modeling-thingy-ios/issues/new) with your device, iOS version, and the
steps that caused it. A screen recording helps a lot. TestFlight feedback works too,
but we can't reply to it.
