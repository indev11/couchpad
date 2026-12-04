# Couchpad

Use your phone as a trackpad, keyboard, media remote and macro pad for your computer, on your own Wi-Fi. Nothing to install on the phone: scan a QR code and add the page to your Home Screen. No account, no cloud, no telemetry, free and open source.

## Install in four steps

1. Download `Couchpad-Setup.exe` from the Releases page (Windows 10 or 11). macOS and Linux builds exist as experimental downloads and have not been tested on real machines yet.
2. Run it. It installs for your user. The firewall checkbox (ticked by default) lets phones on Private networks connect and asks for administrator permission once; untick it to install without any prompt. A second, optional checkbox starts Couchpad when you sign in.
3. The Couchpad window opens (an app window in Edge or Chrome, else your browser) with a big QR code, the address and a PIN. Scan the QR with the phone camera: Couchpad opens and pairs by itself.
4. On iPhone, tap Share, then Add to Home Screen, and open Couchpad from the new icon. Home Screen apps have their own storage, so it asks for the PIN once more.

The tray icon (near the clock) has everything else: Open Couchpad (also a plain click on the icon), Show pairing QR, Paired phones, Start with computer, Open macros.json, Quit.

Unsigned builds make Windows SmartScreen say "Unknown publisher": choose More info, then Run anyway. Code signing is planned before a public launch.

## How it compares

As of writing, from memory and not re-checked; verify before you rely on any cell.

| | Couchpad | Unified Remote | KDE Connect | Remote Mouse and similar | Steam Link, Chrome Remote Desktop |
|---|---|---|---|---|---|
| Needs a phone app from a store | No, a web page | Yes | Yes | Yes | Yes |
| Price | Free | Free tier, many remotes paid | Free | Free tier with ads or paid features | Free |
| Source | Open | Closed | Open | Closed | Closed |
| Trackpad plus keyboard on one screen, media, macros | Yes | Via separate remotes | Mouse and media | Mouse and keyboard | Streams the whole screen |
| Phone cannot run commands on the PC | Yes, commands are written on the PC only | Not applicable | Not applicable | Not applicable | Not applicable |
| Works without internet or account | Yes | Yes | Yes | Mostly | No |

## Honest limits

- Plain HTTP on your home network, gated by a PIN. Anyone on the same Wi-Fi can see the pairing screen, which is why the PIN locks after wrong guesses.
- LAN only. There is no remote access over the internet, and no relay.
- iPhone needs the pair-again step after Add to Home Screen (Safari and the Home Screen app do not share storage).
- No screen viewing. This is a remote control, not a remote desktop.
- It cannot control the lock screen or elevated (administrator, UAC) windows. That is an operating-system rule for every tool of this kind.
- macOS and Linux support is written but has never run on real hardware. macOS needs the Accessibility permission. Linux needs `/dev/uinput` access, and types US-layout ASCII only.

## Network guard

Couchpad listens on all adapters but answers only peers on your local network: private addresses (192.168.x.x, 10.x.x.x, 172.16-31.x.x), link-local, loopback and Tailscale/CGNAT (100.64.0.0/10). Anything else, for example a port-forwarded router, gets a 403 and a line in the log. To allow other addresses (not recommended), set `"allow_public": true` in `config.json`; the PIN is then your only protection, so do not do this on a network you do not trust.

## Desktop window

The Couchpad window on the PC (tray, Open Couchpad, or `python -m pcremote desktop` while Couchpad runs) has four sections:

- **Connect:** the pairing QR, the PIN with a New PIN button (the old PIN stops working at once), the phone address and any other addresses, and "Can't connect?" firewall steps with a Copy button for the `netsh` command.
- **Phones:** paired phones, which ones are connected right now, and Revoke (asks first).
- **Macros:** the full editor for pages and buttons, including Command (`run`) and Script (`script`) steps, which the phone can never create or change. Saves go through the same checks as the phone (a save based on an old version of `macros.json` is refused and the new version is loaded; invalid buttons are refused and nothing is written). If `macros.json` has errors, editing is off and a warning says why; Open macros.json opens the file.
- **Settings:** Start with Windows, the fullscreen key, default sensitivity and acceleration (written to `config.json`), whether `allow_public` is on (read-only: change it by hand in `config.json`), the data folder and the version.

It opens as an app-like window when Edge or Chrome is installed (`--app=http://127.0.0.1:<port>/desktop`), otherwise in the default browser. `/firstrun` and `/devices` redirect into it.

Security: the window and its API answer only the computer itself, and only after it was opened from the tray or `python -m pcremote desktop`. On each start Couchpad writes a random launch key to `desktop.key` in the data folder (private to your Windows user); those two open `/desktop/login?k=<key>`, which swaps the key for an HttpOnly, SameSite=Strict cookie and drops the key from the address bar. Without the cookie the window only says how to open it. Every request must come from a loopback address with an exact loopback `Host` header (so a web page cannot reach it through DNS rebinding), every API call carries a random per-run token from the page, and every change also needs a same-origin `Origin`, a JSON body and stays under 256 KiB. No CORS headers are sent; the page has a strict Content-Security-Policy (no inline script) and cannot be framed. Phones on the network get 403 for all of it, and command text never goes to the phone. New PIN also re-enables pairing after a lockout, and Connect says when pairing is locked or off.

The phone page itself is served with a Content-Security-Policy too (scripts only from Couchpad, no framing), and `/ws` refuses any `Host` name other than an IP address, `localhost`, this PC's name or `<name>.local`.

## Pairing

Scan the QR in the Couchpad window (Connect), or open the printed `http://<ip>:<port>` on the phone and type the PIN. The QR carries the PIN in the URL fragment (`#pin=...`), which the browser never sends to a server. The window only opens on the computer itself (127.0.0.1); it is refused for every other device.

5 wrong PINs lock pairing for 60 s; 30 wrong PINs disable it until Couchpad restarts. A revoked phone is disconnected on its next touch and must pair again.

## Troubleshooting

- **The phone cannot connect.** Same Wi-Fi? Guest networks and some routers isolate devices from each other. Try another address from the pairing page: a VPN or virtual adapter can be listed first.
- **Windows firewall.** On first start Windows asks to allow Couchpad: tick Private networks. If you pressed Cancel, or the network profile is Public, Windows keeps a Block rule: delete the Couchpad or python Block rules in `wf.msc` (Inbound Rules) or set the network to Private. Or allow the port once, in Command Prompt as Administrator (use your port if you changed it):

  ```
  netsh advfirewall firewall add rule name="PC Remote" dir=in action=allow protocol=TCP localport=8765
  ```

  If no phone is connected and Windows is blocking it (Public network, Block rule or no Allow rule), the Couchpad window says so at the top of Connect, with the command to fix it. The running app never changes the firewall or the network profile. The installer's firewall task adds a Private-profile rule for the exe.
- **"Couchpad is already running".** A second launch just opens the window of the first one. Port 8765 used by another program: set `"port"` in `config.json`.
- **macOS: nothing moves.** Grant Accessibility in System Settings, Privacy and Security.
- **Linux on Wayland.** `uinput` works; X11-only tools do not.
- **Wrong PIN or lost PIN.** It is in the Couchpad window (Connect) and in the console in dev mode.

## Run from source

Needs Python 3.11+.

```
py -m venv .venv
.venv\Scripts\pip install -r agent\requirements.txt
cd agent
..\.venv\Scripts\python -m pcremote            # console mode: prints address, PIN and a QR
..\.venv\Scripts\python -m pcremote --tray     # with the tray icon
```

Flags: `--port N`, `--tray`, `--no-tray` (default from source; the packaged app defaults to tray). Env: `PCREMOTE_HOME` (data folder, default `%APPDATA%\pcremote`), `PCREMOTE_NO_BROWSER=1` (never auto-open the window). On the first launch, before any phone is paired, the window opens by itself. `python -m pcremote desktop` opens the window of a running Couchpad.

Building the installer: see `packaging/README.md`.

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
| `gain` | `1.0` | pointer speed multiplier |
| `accel` | `0.04` | pointer acceleration |
| `allow_public` | `false` | also answer peers outside the local network (see Network guard) |

Set `PCREMOTE_HOME` to use another folder for config and paired devices.

## Macros

The Macros tab is a grid of buttons that each run a short list of steps on the PC. Stored in `%APPDATA%\pcremote\macros.json` (or `PCREMOTE_HOME\macros.json`). A default set (Mute Mic, Show Desktop, Screenshot, Task Manager, Lock PC, Sleep) is created on first run.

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

**Protected buttons.** Any button with a `run` or `script` step is protected: the phone shows it with a lock mark and asks to confirm before running, the phone never receives its steps, and the phone cannot create or change command steps (it can still rename, recolour, move or delete the button; the stored steps are kept). The reason: a paired phone must not be able to run arbitrary commands on the PC. Write these in the Couchpad window on the PC (Macros) or by editing the file.

**Limits.** 8 pages, 60 buttons in total, 12 steps per button, labels and page names up to 24 characters, `text` up to 300 characters, each `wait` up to 2000 ms and 5000 ms per button. One macro runs at a time.

**Editing the file.** Edit `macros.json` while the agent runs; no restart is needed. It is re-read on every request, so reload the Macros tab on the phone. UTF-8 with or without BOM is fine.

**Stale saves.** The phone sends the version it last saw with each save. If the file changed on the PC since (for example you edited it), the save is refused with "Macros changed on the PC", the phone reloads the new grid, and you redo your edit.

**Read-only mode.** If the file parses but some buttons are invalid, the Macros tab shows a warning banner, hides the invalid buttons, still runs the valid ones, and disables editing on the phone until the file is fixed (so nothing hidden can be overwritten).

**Unreadable file.** If the file is not valid JSON or has the wrong shape, the agent renames it to `macros.json.corrupt-<unix time>` next to it and writes the defaults. To recover, open the `.corrupt-*` file, fix it, and save it as `macros.json`.

**On the phone.** Tap a button to run it. Long-press a button to edit, move or delete it; long-press a page chip to rename or delete the page. Tap `+` in the grid to add a button and `+` next to the page chips to add a page. The phone editor can create key, text, media, wait, link and app steps.

## Media tab: Spotify and now playing

The Media tab has three segments: Player (system media keys), Spotify and Anime (YouTube-style player shortcuts; click the video on the PC first). The Spotify segment shows whatever is playing on the PC (title, artist, progress), because it reads the Windows media session, so it works for any player that reports to Windows, not only Spotify. It has previous / play-pause / next, volume, an "Open Spotify" button and a search box that opens the Spotify search on the PC (`spotify:search:<query>`, up to 100 characters).

The phone asks for the current track every 2 seconds, only while the Spotify segment is on screen. Reading uses the `winrt-Windows.Media.Control` packages pinned in `requirements.txt` (reinstall with `pip install -r agent\requirements.txt` after updating). If they are missing or Windows reports no session, the card says "Nothing playing". Search and Open need the Spotify app installed on the PC.

## Tests

```
.venv\Scripts\python -m pytest agent\tests
node --test web/*.test.mjs desktop/*.test.mjs
```

(Use the glob; `node --test web/` fails on Node 22+.)
