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

It prints the address to open on the phone and a 6-digit pairing PIN (a new one is printed whenever it changes).

## First-time pairing (iPhone)

1. Phone and PC on the same Wi-Fi. Open the printed `http://<ip>:<port>` in Safari. Use the IP: `pcname.local` may not resolve on every network.
2. Share button, then Add to Home Screen.
3. Launch the app FROM THE HOME-SCREEN ICON and enter the PIN there. Home-screen apps have storage separate from Safari, so pairing in Safari first would leave a useless duplicate device.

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

## Tests

```
.venv\Scripts\python -m pytest agent\tests
node --test web/*.test.mjs
```

(Use the glob; `node --test web/` fails on Node 22+.)

## Known limits

- Cannot control elevated (Run as administrator / UAC) windows.
- Plain HTTP means no screen wake-lock on the phone; when the phone locks, it reconnects on unlock.
