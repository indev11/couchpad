"Switch back" gets the phone working again after Task Manager, a new version now announces itself and updates without
an installer window, pointer speed is asked once after pairing, much less CPU use on the PC, and layout fixes.

| File | What it is |
|---|---|
| `Couchpad-Setup.exe` | Windows 10/11 installer. Not code-signed: SmartScreen says "unknown publisher" (More info, Run anyway) |
| `Couchpad-windows.zip` | The same program without installing |
| `Couchpad-debug.apk` | Android app, debug build, install by hand. **Uninstall an older Couchpad first**, then install and pair again |
| `Couchpad-unsigned.ipa` | iPhone app, unsigned: sign it with your own Apple ID ([steps](https://github.com/indev11/couchpad/blob/master/mobile/README.md)) |
| `SHA256SUMS.txt` | Checksums |

From this version Couchpad asks GitHub once a day whether there is a newer release. Turn that off in Settings, Updates.
Coming from 0.4.0, the installer's progress bar shows one last time.

**Home networks only.** The connection between phone and computer is not encrypted; see
[SECURITY.md](https://github.com/indev11/couchpad/blob/master/SECURITY.md).

Not yet tried on real hardware: the Android app on Android 17, OBS, presentation mode, sending text to the clipboard,
and the macOS and Linux support. Changes: [CHANGELOG.md](https://github.com/indev11/couchpad/blob/master/CHANGELOG.md).
