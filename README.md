# PC Remote

Use your iPhone as a trackpad, keyboard and media remote for a Windows PC on the same Wi-Fi. Needs Python 3.11+. A small Python agent (aiohttp) runs on the PC and serves a web app (PWA) that the phone opens in Safari. Plain HTTP on the LAN, no accounts, no cloud.

## Install

```
py -m venv .venv
.venv\Scripts\pip install -r agent\requirements.txt
```

## Run

```
cd agent
..\.venv\Scripts\python -m pcremote
```

It prints the address to open on the phone and a 6-digit pairing PIN (a new one is printed whenever it changes), followed by a QR code for the same address with the PIN attached.

## First-time pairing (iPhone)

1. Phone and PC on the same Wi-Fi. Open the printed `http://<ip>:<port>` in Safari. Use the IP: `pcname.local` may not resolve on every network.
2. Share button, then Add to Home Screen.
3. Launch the app FROM THE HOME-SCREEN ICON and enter the PIN there. Home-screen apps have storage separate from Safari, so pairing in Safari first would leave a useless duplicate device.

**Pair with the QR code:** scan the console QR with the iPhone Camera app. It opens in Safari and pairs automatically. The PIN travels in the URL fragment (`#pin=...`), which the browser never sends to the server. If the console cannot draw the QR (some old code pages), the address and PIN lines above still work.

Safari and the home-screen app have separate storage on iOS. After Add to Home Screen, the installed icon needs the PIN once more (type it from the console). Pairing in Safari alone does not carry over.

The phone stays paired afterwards (devices show as "iPhone" or "phone"). Re-pairing needs the current PIN from the PC console; the autostart window shows it.

The agent listens on 0.0.0.0, so any device on the same LAN can reach the pairing screen. That is why the PIN exists (5 wrong PINs lock pairing for 60 s; 30 wrong PINs disable it until restart, and the console says so).

### Firewall on first run

On first start Windows shows an "allow python.exe" prompt. Tick Private networks (and Public only if your Wi-Fi profile is Public). If you clicked Cancel, or the network is Public, Windows creates inbound Block rules that override the port rule: delete the python Block rules in `wf.msc` (Inbound Rules) or set the Wi-Fi network to Private.

If the phone still cannot connect, allow the port through the Windows firewall once (Command Prompt as Administrator):

```
netsh advfirewall firewall add rule name="PC Remote" dir=in action=allow protocol=TCP localport=8765
```

(use your port if you changed it). The agent only checks for the rule and prints this hint; it never changes the firewall itself.

## Managing devices

```
python -m pcremote devices list
python -m pcremote devices revoke <id>
```

Run these from `agent\` with the venv's python. A revoked phone is disconnected on its next touch or message and must pair again.

## Autostart

```
python -m pcremote autostart on      # shortcut in your Startup folder, runs python -m pcremote in a minimized window (the PIN stays visible there)
python -m pcremote autostart off
python -m pcremote autostart status
```

## Config

`%APPDATA%\pcremote\config.json` (all keys optional):

| key | default | meaning |
|---|---|---|
| `port` | `8765` | listen port |
| `fullscreen_key` | `"f"` | key sent by the fullscreen button; a lowercase key name (e.g. `"f"`, `"f11"`), invalid values fall back to `"f"` |
| `gain` | `1.0` | pointer speed multiplier |
| `accel` | `0.04` | pointer acceleration |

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

**Protected buttons.** Any button with a `run` or `script` step is protected: the phone shows it with a lock mark and asks to confirm before running, the phone never receives its steps, and the phone cannot create or change command steps (it can still rename, recolour, move or delete the button; the stored steps are kept). The reason: a paired phone must not be able to run arbitrary commands on the PC. Write these by editing the file on the PC.

**Limits.** 8 pages, 60 buttons in total, 12 steps per button, labels and page names up to 24 characters, `text` up to 300 characters, each `wait` up to 2000 ms and 5000 ms per button. One macro runs at a time.

**Editing the file.** Edit `macros.json` while the agent runs; no restart is needed. It is re-read on every request, so reload the Macros tab on the phone. UTF-8 with or without BOM is fine.

**Stale saves.** The phone sends the version it last saw with each save. If the file changed on the PC since (for example you edited it), the save is refused with "Macros changed on the PC", the phone reloads the new grid, and you redo your edit.

**Read-only mode.** If the file parses but some buttons are invalid, the Macros tab shows a warning banner, hides the invalid buttons, still runs the valid ones, and disables editing on the phone until the file is fixed (so nothing hidden can be overwritten).

**Unreadable file.** If the file is not valid JSON or has the wrong shape, the agent renames it to `macros.json.corrupt-<unix time>` next to it and writes the defaults. To recover, open the `.corrupt-*` file, fix it, and save it as `macros.json`.

**On the phone.** Tap a button to run it. Long-press a button to edit, move or delete it; long-press a page chip to rename or delete the page. Tap `+` in the grid to add a button and `+` next to the page chips to add a page. The phone editor can create key, text, media, wait, link and app steps.

## Media tab: Spotify and now playing

The Media tab has three segments: Player (system media keys), Spotify and Anime (YouTube-style player shortcuts; click the video on the PC first). The Spotify segment shows whatever is playing on the PC (title, artist, progress), because it reads the Windows media session, so it works for any player that reports to Windows, not only Spotify. It has previous / play-pause / next, volume, an "Open Spotify" button and a search box that opens the Spotify search on the PC (`spotify:search:<query>`, up to 100 characters).

The phone asks for the current track every 2 seconds, only while the Spotify segment is on screen. Reading uses the `winrt-Windows.Media.Control` packages pinned in `requirements.txt` (reinstall with `pip install -r agentequirements.txt` after updating). If they are missing or Windows reports no session, the card says "Nothing playing". Search and Open need the Spotify app installed on the PC.

## Tests

```
.venv\Scripts\python -m pytest agent\tests
node --test web/*.test.mjs
```

(Use the glob; `node --test web/` fails on Node 22+.)

## Known limits

- Cannot control elevated (Run as administrator / UAC) windows.
- Plain HTTP means no screen wake-lock on the phone; when the phone locks, it reconnects on unlock.
