# PC Remote

Use your iPhone as a trackpad, keyboard and media remote for a Windows PC on the same Wi-Fi. A small Python agent (aiohttp) runs on the PC and serves a web app (PWA) that the phone opens in Safari. Plain HTTP on the LAN, no accounts, no cloud.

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

It prints the address to open on the phone and a 6-digit pairing PIN (a new one is printed whenever it changes).

## First-time pairing (iPhone)

1. Phone and PC on the same Wi-Fi. Open the printed `http://<ip>:<port>` in Safari.
2. Enter the PIN and a name for the phone. The phone stays paired afterwards.
3. Optional: Share button, then Add to Home Screen, for a full-screen app.

If the phone cannot connect, allow the port through the Windows firewall once (Command Prompt as Administrator):

```
netsh advfirewall firewall add rule name="PC Remote" dir=in action=allow protocol=TCP localport=8765
```

(use your port if you changed it). The agent only checks for the rule and prints this hint; it never changes the firewall itself.

## Managing devices

```
python -m pcremote devices list
python -m pcremote devices revoke <id>
```

Run these from `agent\` with the venv's python. A revoked phone is disconnected and must pair again.

## Autostart

```
python -m pcremote autostart on      # shortcut in your Startup folder, runs pythonw -m pcremote
python -m pcremote autostart off
python -m pcremote autostart status
```

## Config

`%APPDATA%\pcremote\config.json` (all keys optional):

| key | default | meaning |
|---|---|---|
| `port` | `8765` | listen port |
| `fullscreen_key` | `"f"` | key sent by the fullscreen button |
| `gain` | `1.0` | pointer speed multiplier |
| `accel` | `0.04` | pointer acceleration |

Set `PCREMOTE_HOME` to use another folder for config and paired devices.

## Tests

```
.venv\Scripts\python -m pytest agent\tests
node --test web/*.test.mjs
```

(Use the glob; `node --test web/` fails on Node 22+.)

## Known limits

- Cannot control elevated (Run as administrator / UAC) windows.
- Plain HTTP means no screen wake-lock on the phone; when the phone locks, it reconnects on unlock.
