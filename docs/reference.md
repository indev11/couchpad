# Reference

Details behind the [README](../README.md). Commands are run from the `agent` folder of a source checkout.

## Desktop window

The Couchpad window on the PC (tray, Open Couchpad, or `python -m pcremote desktop` while Couchpad runs) has four sections:

- **Connect:** the pairing QR, the PIN with a New PIN button (the old PIN stops working at once), the phone address and any other addresses, and "Can't connect?" firewall steps with a Copy button for the `netsh` command.
- **Phones:** paired phones, when each was last used, which ones are connected right now, and Revoke (asks first).
- **Run keys:** the full editor for pages and buttons, including Command (`run`) and Script (`script`) steps, which the phone can never create or change. Saves go through the same checks as the phone (a save based on an old version of `macros.json` is refused and the new version is loaded; invalid buttons are refused and nothing is written). If `macros.json` has errors, editing is off and a warning says why; Open macros.json opens the file.
- **Settings:** the window's colour, Start with Windows, the fullscreen key, keep the PC awake while a phone is connected, pair only while the window is open, forget unused phones, default sensitivity and acceleration (written to `config.json`), whether `allow_public` is on (read-only: change it by hand in `config.json`), the data folder and the version.

On Windows it is Couchpad's own window (Windows' built-in WebView2), with the title bar and icon in the chosen colour. Without WebView2, and on macOS and Linux, it opens as an app-like Edge or Chrome window, otherwise in the default browser. `/firstrun` and `/devices` redirect into it.

Security: the window and its API answer only the computer itself, and only after it was opened from the tray or `python -m pcremote desktop`. On each start Couchpad writes a random launch key to `desktop.key` in the data folder (private to your Windows user); those two open `/desktop/login?k=<key>`, which swaps the key for an HttpOnly, SameSite=Strict cookie and drops the key from the address bar. Without the cookie the window only says how to open it. Every request must come from a loopback address with an exact loopback `Host` header (so a web page cannot reach it through DNS rebinding), every API call carries a random per-run token from the page, and every change also needs a same-origin `Origin`, a JSON body and stays under 256 KiB. No CORS headers are sent; the page has a strict Content-Security-Policy (no inline script) and cannot be framed. Phones on the network get 403 for all of it, and command text never goes to the phone. New PIN also re-enables pairing after a lockout, and Connect says when pairing is locked or off.

The phone page itself is served with a Content-Security-Policy too (scripts only from Couchpad, no framing), and `/ws` refuses any `Host` name other than an IP address, `localhost`, this PC's name or `<name>.local`.

## Pairing

Scan the QR in the Couchpad window (Connect), or open the printed `http://<ip>:<port>` on the phone and type the PIN. The QR carries the PIN in the URL fragment (`#pin=...`), which the browser never sends to a server. The window only opens on the computer itself (127.0.0.1); it is refused for every other device.

5 wrong PINs lock pairing for 60 s; 30 wrong PINs turn it off until you press New PIN or restart Couchpad. A revoked phone is disconnected on its next touch and must pair again.

- **Only while the window is open** (`pair_window_only`): the packaged app refuses new phones unless the Couchpad window is open on the PC (minimised counts; it closes within seconds of closing the window, at most 75 seconds). Refused attempts do not count towards the lockout. Console mode (`--no-tray`) prints the PIN and always accepts it.
- **Notification:** the PC shows a notification each time a new phone pairs.
- **Expiry** (`expire_days`): a phone that has not connected for 90 days is forgotten and must pair again. Phones paired with 0.1.0 start counting from the first run of 0.2.0.

## Trackpad gestures

| Gesture | On the PC |
|---|---|
| One finger: drag, tap | move, left click |
| Tap, then drag | hold the left button (drag) |
| Two-finger tap | right click |
| Two-finger drag | scroll, up/down or sideways |
| Pinch | zoom (Ctrl + plus / minus; not on macOS) |
| Three-finger tap | middle click |
| Three-finger swipe up / down / sideways | Task view / show desktop / switch to the last app |

The Left, Middle and Right buttons under the trackpad stay pressed while held, so you can hold one and move with another finger. Volume, Backspace, Delete and the arrow keys repeat while held. Some phones claim three-finger gestures for themselves.

## Network guard

Couchpad listens on all adapters but answers only peers on your local network: private addresses (192.168.x.x, 10.x.x.x, 172.16-31.x.x), link-local, loopback and Tailscale/CGNAT (100.64.0.0/10). Anything else, for example a port-forwarded router, gets a 403. To allow other addresses (not recommended), set `"allow_public": true` in `config.json`; the PIN is then your only protection, so do not do this on a network you do not trust.

## Run keys (macros)

The Run screen is a grid of buttons that each run a short list of steps on the PC. Stored in `%APPDATA%\pcremote\macros.json` (or `PCREMOTE_HOME\macros.json`). A default set (Switch App, Close Window, Show Desktop, File Explorer, Snip Screen, Task Manager, Lock PC, Sleep) is created on first run.

```json
{
  "version": 1,
  "pages": [
    {
      "id": "p-main",
      "name": "Main",
      "buttons": [
        {
          "id": "b-demo",
          "label": "Demo",
          "icon": "bolt",
          "color": "accent",
          "steps": [
            { "key": "k", "mods": ["win", "alt"] },
            { "text": "hello" },
            { "media": "play_pause" },
            { "wait": 300 },
            { "url": "https://example.com" },
            { "app": "0123456789ab" },
            { "run": ["notepad.exe"], "cwd": "C:\\Users\\me", "timeout": 30 },
            { "script": "C:\\Users\\me\\scripts\\hello.ps1", "timeout": 30 }
          ]
        }
      ]
    }
  ]
}
```

Step kinds (exactly one per step):

- `key`: a key name (`a`-`z`, `0`-`9`, `f1`-`f12`, `esc`, `tab`, `enter`, `space`, `comma`, `period`, arrows, ...) plus optional `mods` from `ctrl`, `alt`, `shift`, `win`.
- `text`: types the text.
- `media`: one of `play_pause`, `next`, `prev`, `stop`, `vol_up`, `vol_down`, `mute`, `seek_fwd`, `seek_back`, `fullscreen`.
- `wait`: pause in milliseconds.
- `url`: opens an `http` or `https` link in the default browser.
- `app`: opens a Start Menu shortcut by id. Ids are not meant to be typed by hand; pick the app in the phone editor.
- `run`: a program and arguments as a list (no shell). Optional `cwd` and `timeout` (seconds, 1-300, default 30).
- `script`: path to a PowerShell `.ps1` file, run with `-NoProfile -ExecutionPolicy Bypass`. Optional `cwd` and `timeout`.

`id` fields are optional when hand-writing: missing ones are assigned and written back on the next load. `icon` defaults to `bolt`, `color` to `accent` (`accent`, `red`, `green`, `blue`, `amber`, `violet`).

**Protected buttons.** Any button with a `run` or `script` step is protected: the phone shows it with a lock mark and asks to confirm before running, the phone never receives its steps, and the phone cannot create or change command steps (it can still rename, recolour, move or delete the button; the stored steps are kept). The reason: a paired phone must not be able to run arbitrary commands on the PC. Write these in the Couchpad window on the PC (Run keys) or by editing the file.

**Limits.** 8 pages, 60 buttons in total, 12 steps per button, labels and page names up to 24 characters, `text` up to 300 characters, each `wait` up to 2000 ms and 5000 ms per button. One macro runs at a time.

**Editing the file.** Edit `macros.json` while the agent runs; no restart is needed. It is re-read on every request, so reload the Run screen on the phone. UTF-8 with or without BOM is fine.

**Stale saves.** The phone sends the version it last saw with each save. If the file changed on the PC since (for example you edited it), the save is refused with "Macros changed on the PC", the phone reloads the new grid, and you redo your edit.

**Read-only mode.** If the file parses but some buttons are invalid, the Run screen shows a warning banner, hides the invalid buttons, still runs the valid ones, and disables editing on the phone until the file is fixed (so nothing hidden can be overwritten).

**Unreadable file.** If the file is not valid JSON or has the wrong shape, the agent renames it to `macros.json.corrupt-<unix time>` next to it and writes the defaults. To recover, open the `.corrupt-*` file, fix it, and save it as `macros.json`.

**On the phone.** Tap a button to run it. Long-press a button to edit, move or delete it; long-press a page chip to rename or delete the page. Tap `+` in the grid to add a button and `+` next to the page chips to add a page. The phone editor can create key, text, media, wait, link and app steps.

## Media tab

One screen: what is playing on the PC (title, artist, progress, read from the Windows media session, so any player that reports to Windows), seek / previous / play-pause / next, volume, Fullscreen and Stop. Below it are sections that open when wanted and stay as you left them: **Video controls** (YouTube-style player keys; click the video on the PC first), **Volume per app** and **Spotify** (open it, or search: `spotify:search:<query>`, up to 100 characters).

The phone asks for the current track every 2 seconds, only while the Media tab is on screen. Reading uses the `winrt-Windows.Media.Control` packages pinned in `agent/requirements.txt` (reinstall with `pip install -r agent\requirements.txt` after updating). If they are missing or Windows reports no session, the card says "Nothing playing". Search and Open need the Spotify app installed on the PC.

## Managing devices

Couchpad window, Phones, or:

```
python -m pcremote devices list
python -m pcremote devices revoke <id>
```

## Autostart

Couchpad window, Settings; tray menu, Start with computer; or `python -m pcremote autostart on|off|status` (a Startup shortcut on Windows, a LaunchAgent on macOS, an autostart `.desktop` file on Linux).

## Config

`%APPDATA%\pcremote\config.json` (all keys optional):

| key | default | meaning |
|---|---|---|
| `port` | `8765` | listen port |
| `fullscreen_key` | `"f"` | key sent by the fullscreen button; a lowercase key name (e.g. `"f"`, `"f11"`), invalid values fall back to `"f"` |
| `gain` | `1.5` | pointer speed multiplier |
| `accel` | `0.04` | pointer acceleration |
| `theme` | `"amber"` | colour of the PC window and tray icon: `amber`, `ember`, `rose`, `sage`, `lagoon` or `linen` (light). Each phone picks its own in its Settings |
| `keep_awake` | `true` | keep the computer awake while a phone is connected |
| `update_check` | `true` | Ask GitHub once a day whether there is a newer release, and say so in the window and by the tray icon |
| `auto_update` | `false` | Windows installer only: install a newer release by itself while no phone is connected. The download is checked against the release's `SHA256SUMS.txt`; the installer is not code-signed |
| `obs` | `false` | show OBS controls on phones (OBS: Tools, WebSocket Server Settings) |
| `obs_port` | `4455` | OBS WebSocket port on this computer |
| `obs_password` | `""` | OBS WebSocket password, stored in plain text like OBS stores it; never sent to phones |
| `pair_window_only` | `true` | new phones can pair only while the Couchpad window is open |
| `expire_days` | `90` | forget a phone not seen for this many days; `0` = never |
| `allow_public` | `false` | also answer peers outside the local network (see [Network guard](#network-guard)) |

Set `PCREMOTE_HOME` to use another folder for config and paired devices.

## Unlocking from the phone app (Windows, off by default)

Tick "Let the phone app unlock this PC with my Windows password" under the administrator box in the installer, then
in the iPhone or Android app, when the PC is locked, tap **Unlock PC**. The first time, scan the QR code shown in the
Couchpad window. It cannot sign you in after a restart (Couchpad is not running yet), and the browser version does not
offer it. To turn it off, run the installer again with the box unticked. See [SECURITY.md](../SECURITY.md).

## Administrator windows (Windows, on by default)

The installer box "Control Task Manager and other administrator windows" is ticked unless you untick it. It asks for permission once, puts a second copy in `Program Files\Couchpad Admin` and registers a scheduled task named `Couchpad` that runs it with administrator rights; starting Couchpad as usual starts that task. In this mode links, apps and macro commands still start without administrator rights, only other devices can connect as phones, and a macro may press one key combination in an administrator window but not type text or a sequence there. UAC prompts stay out of reach, and so does the lock screen unless you turn on unlocking (below). Your account must be an administrator. To turn it off, run the installer again with the box unticked.

## Siri and Shortcuts (iPhone)

Open the app once while it says Connected. The actions then appear under Couchpad in the Shortcuts app, and answer to
"Couchpad play pause", "Couchpad next track", "Couchpad volume up", "Couchpad mute", "Couchpad lock PC",
"Couchpad sleep PC" and "Couchpad run" followed by a macro's name. Prefer another phrase? Make your own shortcut with
the action and name it what you want to say. "Lock PC" and "Sleep PC" use the macros of the same name on the PC.
