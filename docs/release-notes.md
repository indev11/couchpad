A calmer look on the phone, the iPhone and Android apps and the PC window: one soft light at the top instead of colour blobs,
bare icons instead of tinted squares, and the accent colour only on what is selected or running. Liquid glass, pull-down sheets and hold menus from 0.6.1 stay.

| File | What it is |
|---|---|
| `Couchpad-Setup.exe` | Windows 10/11 installer. Not code-signed: SmartScreen says "unknown publisher" (More info, Run anyway) |
| `Couchpad-windows.zip` | The same program without installing |
| `Couchpad-debug.apk` | Android app, debug build, install by hand. **Uninstall an older Couchpad first**, then install and pair again |
| `Couchpad-unsigned.ipa` | iPhone app, unsigned: sign it with your own Apple ID ([steps](https://github.com/indev11/couchpad/blob/master/mobile/README.md)) |
| `SHA256SUMS.txt` | Checksums |

**Unlocking** is off unless you tick it: download `Couchpad-Setup.exe`, tick "Let the phone app unlock this PC",
update the phone app, then scan the QR code once. The update button in the app does not turn it on.

**Siri** needs iOS 16.4 or later. Open the app once while connected, then say "Couchpad lock PC".

**Home networks only.** The connection is not encrypted unless you set up HTTPS (open `/setup` on the phone, then require encryption in the PC window); see
[SECURITY.md](https://github.com/indev11/couchpad/blob/master/SECURITY.md).

Not yet tried on real hardware: typing on permission prompts and the lock screen from a phone, iPhone certificate setup for HTTPS, Wake on LAN, unlocking a real lock screen, the Siri actions, the Android app on Android 17, OBS, presentation mode, sending text to the clipboard,
and the macOS and Linux support. Changes: [CHANGELOG.md](https://github.com/indev11/couchpad/blob/master/CHANGELOG.md).
