# Changelog

## 0.6.2 (15 December 2026)

- Calmer look: one soft light at the top instead of colour blobs, bare icons instead of tinted squares, accent only for what is selected or running, 16 px side margins.
- The demo shows a PC name instead of "Demo".

## 0.6.1 (15 December 2026)

- Liquid glass on the phone, the iPhone app and the PC window, clear by default with Tinted under Colour.
- Pull a sheet down to close it, hold a key for a menu, and Settings has a large title.
- Fixed: a key lifted by its hold menu keeps its icon beside the label.

## 0.6.0 (14 December 2026)

- PC window redesigned: sections sit in a top bar, and Macros is now Run keys, with wide keys, the editor underneath and a live preview of your phone.
- One Run screen replaces Macros and Deck mode: wide keys within thumb reach that say what the PC is doing (Open, Muted, Recording, Asks first), OBS as a page, swipe between pages. App icons and your own key pictures are gone; "Keep screen on in Run" replaces the Deck switch.
- The PC window has no separate title bar: minimize, maximize and close sit in the app, and it still drags, snaps and resizes like any window.
- HTTPS: set a phone up at `/setup`, then require encryption in the window. Off by default.
- Long pasted text is no longer dropped, and a stalled connection no longer replays old pointer movement.
- Windows, opt-in: the phone's trackpad and keyboard also work on permission (UAC) prompts and the lock screen.
  Off by default. Read SECURITY.md first.
- New layout: Touch, Play and Run on a switch at the top, Settings beside it, typing from a field on Touch, and a player bar in thumb reach.
- Frosted glass look, with a Tinted choice under Colour.
- Wake on LAN: the PC tells paired phones its MAC and broadcast address; "Wake the PC" shows them when it cannot be reached.

## 0.5.0 (11 December 2026)

- Deck mode (Settings, off by default): the Macros tab becomes a full screen of keys with each program's own icon,
  folders, swipe between pages, drag to reorder, your own pictures, and mute, play, running and OBS state on the
  keys. Add a program with two taps; Microsoft Store apps are listed too.
- Macros can open another page or control OBS. A page set holds up to 256 keys.
- The D-pad is gone. The pad button switches trackpad and presentation; arrows are under More keys.
- Turned sideways, the tabs move to a rail on the left and every screen is two columns.
- Less on every screen. Mouse buttons, Esc, Start, Task view and Close window moved under More; arrows and
  sending a link under More keys; seek, stop and fullscreen under Media, Video; one slider replaces the number keys.
- New colours: three flat surfaces, softer text, and one accent that only marks what is active. Amber is now a warm
  grey; the other themes follow the same rules. No glows or gradients.
- Settings: Colour, Help and Paired phones are one row each. The PC window folds its rarely changed settings.

## 0.4.4 (10 December 2026)

- New phone layouts. Media: Playing, Video, Apps and Spotify tabs with transport and volume always in place.
  Remote: the five keys are labelled and the D-pad sits lower. Type: Backspace and Enter sit beside the text box,
  and the PC keyboard now has a trackpad above it. Macros: pages switch like the other tabs. Settings: fewer
  rows to scroll.

## 0.4.3 (10 December 2026)

- iPhone: Siri and Shortcuts actions for play or pause, next, previous, volume, mute, lock, sleep and any of your
  macros ("Couchpad lock PC"). Media and volume work from a locked phone; the rest ask you to unlock it first.
- Macros are grouped in pages: new installs start with "Windows" and "Power". Your own macros are kept as they are.
- The pairing code now offers your home network before an iPhone hotspot plugged into the PC.
- Windows: the iPhone and Android apps can unlock the PC with your Windows password or PIN. Off unless you tick
  "Let the phone app unlock this PC" in the installer (needs admin mode). Run the installer once and scan the QR
  code once to set it up. The password is encrypted to a key only Windows administrators and SYSTEM can use.

## 0.4.2 (9 December 2026)

- Windows: the phone can now control Task Manager and other administrator windows. On by default in the installer,
  one permission prompt; untick it on shared or public Wi-Fi (see SECURITY.md). UAC prompts and the lock screen are
  still out of reach. Updating by itself does not turn it on.
- The installer is one page with two choices.
- Pointer speed now starts at 1.5, in the middle of the slider.
- Media is one screen: now playing, controls, volume; video keys, per-app volume and Spotify open below it.
- Type opens the phone keyboard at once, and has a built-in PC keyboard (modifiers, F-keys, arrows, shortcuts).
- New installs start with eight macros that work on any Windows 11 PC; "Mute Mic" is gone. Your own macros are kept.
- Remote, D-pad view: "Type" and "Close window" buttons.

## 0.4.1 (8 December 2026)

- Windows: when Task Manager or another administrator window is in front, the phone shows "Switch back", which
  returns to the previous window so the trackpad works again. No administrator rights needed.
- Layout fixes: on very small phones the demo header, macro names and the send box no longer overlap or cut off; the
  PC window keeps the whole QR code at its smallest size.

- Phone: right after the first pairing, set the pointer speed while trying it on the trackpad (once, can be skipped
  with Done).
- A new version now shows up by itself: a notice in the window's sidebar with "Update and restart", and one by the
  tray icon. Settings has an Updates group at the top, with a switch to turn the daily check off.
- Updating no longer shows an installer window; Couchpad says it is updating, restarts and reopens its window.
- Windows: Couchpad no longer starts PowerShell every few seconds to look at the network; it asks only when the
  PC's addresses change (and every 10 minutes).

## 0.4.0 (8 December 2026)

- New on the phone: presentation remote (next, previous, black screen, timer, pointer).
- New with a Windows PC: volume mixer per program, list of open windows to switch to or close, send a link or text to
  the PC, OBS scenes, recording and streaming (turn on in Settings on the PC).
- Windows window redesigned: the title bar and sidebar are one surface, and Connect is a lamp-lit code with the PIN as six tiles.
- Settings, About: "Check for updates" and an "Update automatically" switch (off by default).
- Android: the app could not reach the PC on Android 17. Fixed.
- Macros tab with OBS on: the page buttons are no longer hidden behind the Macros / OBS switch.
- Windows: when an administrator window (Task Manager, installers) is in front, the phone now says so instead of
  the trackpad silently doing nothing.

## 0.3.0 (8 December 2026)

- New look, Lamplight: warm dark surfaces, keys you can feel, one lit key per screen.
- Six colours to choose from (Amber, Ember, Rose, Sage, Lagoon, and Linen for daytime), on each phone and on the PC window.
- New Remote screen: mouse buttons built into the trackpad, and one control deck for both trackpad and D-pad with a
  volume rocker, Back, Escape, Start, Task view and Fullscreen.
- The Devices tab is now Settings, with pointer sliders on the page, a vibration switch and a gesture guide.
- The extra keyboard button is gone: tap Type, and tap it again for the keyboard.
- Tap the status line to reconnect at once.
- Windows: the Couchpad window is now its own window (Windows' built-in web view) with a title bar in the app's
  colour. Without WebView2 it opens in the browser as before.
- PC window: settings grouped by topic.
- Back to the minimal logo. It takes the colour you pick (in the app, and on the Windows title bar, taskbar and tray); installed app icons stay Amber.

## 0.2.0 (8 December 2026)

- Left, Middle and Right mouse buttons under the trackpad; hold one and drag with another finger.
- Sideways scroll, pinch to zoom, three-finger tap (middle click) and three-finger swipes.
- Volume, Backspace and Delete repeat while held.
- While reconnecting, controls dim and say "Not connected" instead of silently doing nothing.
- New phones can pair only while the Couchpad window is open, and the PC notifies you when one does.
- Phones show when they were last used, and are forgotten after 90 days without connecting.
- Phone apps from 0.1.0 do not show the "open Couchpad on the PC" message when pairing is refused: update them.

## 0.1.0 (8 December 2026)

First public version.

- Trackpad, keyboard, D-pad, media keys, now playing and Spotify search, anime player shortcuts, macro grid.
- QR and PIN pairing, per-phone tokens, desktop window with QR, phones, macro editor and settings.
- Windows installer with an optional firewall rule and start at sign-in.
- Picks the real network over VPN and virtual adapters and says what is blocking a phone.
- Keeps the PC awake while a phone is connected; tells the phone when the PC is locked.
- iPhone and Android apps (build artifacts, not in any store), demo mode, haptics, QR scanning.
- macOS and Linux: experimental, run from source.
