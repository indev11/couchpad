<div align="center">

<img src="web/icon-192.png?v=0.6.0" alt="" width="96">

# Couchpad

**Your phone as a trackpad, keyboard, media remote and shortcut pad for your computer, over your own Wi-Fi.**

No account, no cloud, no telemetry. Free and open source.

[![Release](https://img.shields.io/github/v/release/indev11/couchpad?style=flat-square&color=f59c34)](https://github.com/indev11/couchpad/releases/latest)
![Platforms](https://img.shields.io/badge/Windows%20%7C%20iPhone%20%7C%20Android%20%7C%20Web-1c1713?style=flat-square)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-1c1713?style=flat-square)](LICENSE)

[![Try the demo](https://img.shields.io/badge/Try%20the%20demo-f59c34?style=for-the-badge)](https://indev11.github.io/couchpad/demo/?demo)
[![Download](https://img.shields.io/badge/Download-1c1713?style=for-the-badge&logo=github)](https://github.com/indev11/couchpad/releases/latest)

[Website](https://indev11.github.io/couchpad/) · [Security](SECURITY.md) · [Privacy](PRIVACY.md)

<img src="site/img/pad.png?v=20261214" alt="Touch screen: a full-screen trackpad" width="200">
<img src="site/img/media.png?v=20261214" alt="Play screen: now playing and playback keys" width="200">
<img src="site/img/macros.png?v=20261214" alt="Run screen: shortcut keys in pages" width="200">

</div>

> [!WARNING]
> **Home networks only.** Out of the box the connection between phone and computer is plain HTTP, not encrypted.
> HTTPS is optional: open `/setup` on the phone. Do not use Couchpad on public or shared Wi-Fi. Details in
> [SECURITY.md](SECURITY.md).

## ✨ Features

| Feature | What it does |
|---|---|
| 🖱️ **Trackpad and keyboard** | Move, click, scroll and type from the couch |
| 🎵 **Media remote** | Playback and volume, with a now playing screen |
| 🎛️ **Run screen** | Your own keys for shortcuts and commands, in pages within thumb reach |
| 📽️ **Presentation remote** | Next, previous, black screen, timer, pointer |
| 🔊 **Volume mixer** <sub>Windows</sub> | Volume per program |
| 🪟 **Window switcher** <sub>Windows</sub> | Switch to or close open windows |
| 📨 **Send to PC** <sub>Windows</sub> | Send a link or text to the computer |
| 🎥 **OBS** <sub>Windows</sub> | Scene, record and stream buttons |
| 🔒 **HTTPS** <sub>optional</sub> | Encrypts the browser version once you set it up |
| 🔑 **Permission prompts and lock screen** <sub>Windows, optional</sub> | Trackpad and keyboard work there too. Read [SECURITY.md](SECURITY.md) first |
| 🎨 **Themes** | Six colours, liquid glass clear or tinted |

## 💻 What works where

| | Status |
|---|---|
| Computer: Windows 10 and 11 | Main platform. Installer, tray icon, desktop window |
| Computer: macOS, Linux | Experimental, from source. Tests pass in CI; never tried on real hardware |
| Phone: any modern browser | Web app, nothing to install |
| Phone: iPhone app, Android app | In [releases](https://github.com/indev11/couchpad/releases/latest) for sideloading ([mobile/](mobile/README.md)). Not in any store |

## 📦 Install on Windows

Download `Couchpad-Setup.exe` from the [latest release](https://github.com/indev11/couchpad/releases/latest).

1. Run `Couchpad-Setup.exe`. The build is not code-signed, so SmartScreen says "Unknown publisher": More info,
   Run anyway. Windows asks for permission once. The ticked box lets the phone control Task Manager and other
   administrator windows; **untick it on shared or public Wi-Fi** ([why](SECURITY.md)). Phones connect on **Private**
   networks.
2. The Couchpad window shows a QR code, the address and a PIN.
3. Scan the QR with the phone camera. On iPhone, tap Share, then Add to Home Screen, and enter the PIN once more.

<a name="run-from-source"></a>

## 🛠️ Run from source

<details>
<summary>Windows, macOS and Linux commands (Python 3.11 or later)</summary>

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

</details>

## 🔌 Phone cannot connect

<details>
<summary>Seven things to check</summary>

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
5. **Computer asleep or locked.** Couchpad keeps it awake while a phone is connected. If it cannot be reached,
   "Wake the PC" shows what a Wake on LAN app needs. The phone app can unlock it only if you ticked that in the
   installer.
6. **Address changed.** Reserve an IP address for the computer in your router.
7. **Away from home:** put both devices on a private VPN such as [Tailscale](https://tailscale.com) and use the
   computer's Tailscale address. Never forward the port on your router.

</details>

## 🚧 Limits

- Local network only: no relay and no remote access of its own.
- No screen viewing. It is a remote control, not a remote desktop.
- UAC prompts and the lock screen are closed to it unless you tick that in the installer (Windows). Administrator
  windows (Task Manager and the like) work with the installer's administrator box ticked (the default); without it
  the phone says why nothing moves.

## 📚 More

- [Reference](docs/reference.md): desktop window, macros, config, command line.
- [Store requirements](docs/app-store.md): what publishing the iPhone app would take.
- [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

[MIT licence](LICENSE). Product names mentioned belong to their owners; Couchpad is not affiliated with them.
