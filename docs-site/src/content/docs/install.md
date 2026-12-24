---
title: Install 3D Modeling Thingy
description: Download 3D Modeling Thingy and install it on your iPhone or iPad.
---

3D Modeling Thingy requires iOS or iPadOS 18 or newer.

Before installing, read [What doesn't work](/3d-modeling-thingy-ios/limitations/),
especially if you rely on add-ons.

## TestFlight (recommended)

The current version, based on Blender 5.3.1, is a public beta on Apple's
TestFlight.

1. Install [TestFlight](https://apps.apple.com/app/testflight/id899247664)
   from the App Store.
2. Open the invitation on your iPhone or iPad and tap **Accept**, then
   **Install**.

[Join the TestFlight beta](https://testflight.apple.com/join/xhRxnVr5)

TestFlight updates the app for you, and each build's notes link back to
these docs and to the [issue tracker](https://github.com/Shlok-Bhakta/3d-modeling-thingy-ios/issues).
A TestFlight build stops opening after 90 days; install the newer build
TestFlight offers by then.

## Sideloading

You can also sign the IPA yourself. It's on the
[latest release page](https://github.com/Shlok-Bhakta/3d-modeling-thingy-ios/releases/latest), about 210 MiB, and still uses
the app's earlier filename, `Blender-iOS.ipa`.

A free Apple Account can be used for signing; you don't need to join Apple's
paid developer program. Free signatures expire after 7 days. Refresh the
signature to keep using the app.

### SideStore

SideStore can install apps and refresh their signatures. We haven't yet
verified the complete install and refresh process through SideStore
on a physical device.

1. Follow SideStore's official [setup requirements](https://docs.sidestore.io/docs/installation/prerequisites)
   and [installation guide](https://docs.sidestore.io/docs/installation/install).
   Initial setup needs a computer, a USB connection, and your Apple Account.
   The guides cover iLoader and LocalDevVPN.
2. Trust the developer app in **Settings > General > VPN & Device Management**
   if asked. Enable **Settings > Privacy & Security > Developer Mode** if needed.
3. Connect LocalDevVPN as described in SideStore's guide.
4. Open the link below in Safari on your device.

[Install with SideStore](sidestore://install?url=https%3A%2F%2Fgithub.com%2FShlok-Bhakta%2F3d-modeling-thingy-ios%2Freleases%2Flatest%2Fdownload%2FBlender-iOS.ipa)

If the link doesn't open SideStore, download the IPA and select it from
SideStore's **My Apps** tab.

After installation, check the app's expiry in **My Apps**. Try refreshing it
and make sure the date updates.

[Download the IPA](https://github.com/Shlok-Bhakta/3d-modeling-thingy-ios/releases/latest/download/Blender-iOS.ipa)

### Autoloader

Open the link in Safari on your device. Let Autoloader sign the app, then finish
the installation under **Settings > Installation**.

[Install with Autoloader](https://marginally-better-apps.github.io/Autoloader/?url=https%3A%2F%2Fgithub.com%2FShlok-Bhakta%2F3d-modeling-thingy-ios%2Freleases%2Flatest%2Fdownload%2FBlender-iOS.ipa)

### Other sideloading tools

We haven't verified AltStore or other IPA signers for this release.
If you try one, give it the original `Blender-iOS.ipa` file. Leave the IPA
packaged as downloaded so the tool can sign the app and its bundled libraries.

## First launch

The first launch may take a little longer. The app opens straight into the
editor. Read the [touch controls](/3d-modeling-thingy-ios/controls/touch/) first: you start with a
cursor that you aim, then tap to click, and you can switch to tapping things directly. If you
know Blender's shortcuts, see [what to tap instead](/3d-modeling-thingy-ios/what-is-different/).
Then try moving the startup cube, saving the project, and reopening it.

Stuck? Tap the wrench button in a corner of the screen, then **Help**, to come
back to this guide. [Common questions](/3d-modeling-thingy-ios/faq/) covers what trips most people up.

Keep a copy of your projects outside the app before replacing an installation.
