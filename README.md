# <img src="web/icon-192.png?v=0.4.1" alt="" width="40" align="top"> Couchpad

Your phone as a trackpad, keyboard, media remote and macro pad for your computer, over your own Wi-Fi.
No account, no cloud, no telemetry. Free and open source.

Also: a presentation remote, and on a Windows computer a volume mixer per program, switching and closing open
windows, sending a link or text to the PC, and OBS scene, record and stream buttons.

**[Website](https://indev11.github.io/couchpad/)** · **[Try the demo in your browser](https://indev11.github.io/couchpad/demo/?demo)** · [Security](SECURITY.md) · [Privacy](PRIVACY.md)

<p>
  <img src="site/img/pad.png?v=0.4.1" alt="Trackpad screen" width="200">
  <img src="site/img/media.png?v=0.4.1" alt="Now playing screen" width="200">
  <img src="site/img/macros.png?v=0.4.1" alt="Macro grid screen" width="200">
</p>

> **Plain HTTP, home networks only.** The connection between phone and computer is not encrypted. Do not use
> Couchpad on public or shared Wi-Fi. Details in [SECURITY.md](SECURITY.md).

## What works where

| | Status |
|---|---|
| Computer: Windows 10 and 11 | Main platform. Installer, tray icon, desktop window |
| Computer: macOS, Linux | Experimental, from source. Tests pass in CI; never tried on real hardware |
| Phone: any modern browser | Web app, nothing to install |
| Phone: iPhone app, Android app | In [releases](https://github.com/indev11/couchpad/releases/latest) for sideloading ([mobile/](mobile/README.md)). Not in any store |

## Windows

Download `Couchpad-Setup.exe` from the [latest release](https://github.com/indev11/couchpad/releases/latest).

1. Run `Couchpad-Setup.exe`. The build is not code-signed, so SmartScreen says "Unknown publisher": More info,
   Run anyway. The ticked firewall box lets phones on **Private** networks connect (asks for administrator once).
2. The Couchpad window shows a QR code, the address and a PIN.
3. Scan the QR with the phone camera. On iPhone, tap Share, then Add to Home Screen, and enter the PIN once more.

## Run from source

Python 3.11 or later.

Windows (PowerShell):

```
py -m venv .venv
.venv\Scripts\pip install -r agent\requirements.txt
cd agent
..\.venv\Scripts\python -m pcremote --tray
```

macOS and Linux (experimental):

```
python3 -m venv .venv
.venv/bin/pip install -r agent/requirements.txt
cd agent
../.venv/bin/python -m pcremote
```

- macOS: allow your terminal under System Settings, Privacy and Security, **Accessibility**.
- Linux: your user needs write access to `/dev/uinput`, for example:

  ```
  echo 'KERNEL=="uinput", GROUP="input", MODE="0660"' | sudo tee /etc/udev/rules.d/60-uinput.rules
  sudo usermod -aG input "$USER"    # then sign out and in again
  ```

  Typing supports US-layout ASCII only.

Building the Windows installer: [packaging/](packaging/README.md).

## Phone cannot connect

1. **Same network.** Phone and computer on the same Wi-Fi or router, not a guest network (guest networks and
   some mesh settings isolate devices).
2. **VPN** on either side: pause it, or turn on its "local network sharing" (Mullvad, Proton, Nord and others
   call it something like that). Try the other addresses listed in the Couchpad window.
3. **Windows firewall.** The network must be Private, or the port allowed. The Couchpad window says what is
   blocking and shows the command. By hand, in an administrator Command Prompt:

   ```
   netsh advfirewall firewall add rule name="Couchpad" dir=in action=allow protocol=TCP localport=8765
   ```

   Third-party antivirus firewalls need their own exception.
4. **iPhone:** allow Local Network for Couchpad or Safari; turn off iCloud Private Relay's "Limit IP Address
   Tracking" for this Wi-Fi if the page will not load.
5. **Computer asleep or locked.** Couchpad keeps it awake while a phone is connected, but cannot wake it or type
   on the lock screen.
6. **Address changed.** Reserve an IP address for the computer in your router.
7. **Away from home:** put both devices on a private VPN such as [Tailscale](https://tailscale.com) and use the
   computer's Tailscale address. Never forward the port on your router.

## Limits

- Local network only: no relay and no remote access of its own.
- No screen viewing. It is a remote control, not a remote desktop.
- It cannot control the lock screen or administrator windows (Task Manager, installers, UAC prompts): Windows
  blocks input from normal programs there. The phone says when that is why nothing moves.

## More

- [Reference](docs/reference.md): desktop window, macros, config, command line.
- [Store requirements](docs/app-store.md): what publishing the iPhone app would take.
- [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

[MIT licence](LICENSE). Product names mentioned belong to their owners; Couchpad is not affiliated with them.
