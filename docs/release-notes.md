Unlock the PC from the phone app, use Siri on iPhone, macros in pages, and a fix for pairing codes that pointed at
an iPhone hotspot.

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

**Home networks only.** The connection between phone and computer is not encrypted; see
[SECURITY.md](https://github.com/indev11/couchpad/blob/master/SECURITY.md).

Not yet tried on real hardware: unlocking a real lock screen, the Siri actions, the Android app on Android 17, OBS, presentation mode, sending text to the clipboard,
and the macOS and Linux support. Changes: [CHANGELOG.md](https://github.com/indev11/couchpad/blob/master/CHANGELOG.md).
