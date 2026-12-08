# Third-party software

Couchpad's own code is MIT licensed ([LICENSE](LICENSE)). Builds also contain the components below, each under its
own licence. Full licence texts ship with each package and are linked from its project page.

## Computer program

| Component | Licence |
|---|---|
| [Python](https://www.python.org) (bundled in the Windows build) | PSF |
| [aiohttp](https://github.com/aio-libs/aiohttp) and its dependencies (multidict, yarl, frozenlist, propcache, aiosignal, aiohappyeyeballs, attrs, idna) | Apache-2.0, MIT, BSD-3-Clause, PSF |
| [segno](https://github.com/heuer/segno) (QR codes) | BSD-3-Clause |
| [pystray](https://github.com/moses-palmer/pystray) (tray icon) | **LGPL-3.0** |
| [Pillow](https://github.com/python-pillow/Pillow) | MIT-CMU |
| [six](https://github.com/benjaminp/six) | MIT |
| [PyWinRT](https://github.com/pywinrt/pywinrt) (Windows) | MIT |
| [PyObjC](https://github.com/ronaldoussoren/pyobjc) (macOS) | MIT |
| [python-evdev](https://github.com/gvalkov/python-evdev) (Linux) | BSD-3-Clause |
| [PyInstaller](https://pyinstaller.org) bootloader | GPL-2.0 with the bootloader exception |

**About pystray (LGPL-3.0).** It is used unmodified as a Python library. You may replace it: get the source of
pystray and of Couchpad, and rebuild with `packaging/pcremote.spec` (see `packaging/README.md`), or run Couchpad
from source with your own copy installed. The LGPL-3.0 text is at https://www.gnu.org/licenses/lgpl-3.0.html.

## Phone apps

| Component | Licence |
|---|---|
| [Capacitor](https://github.com/ionic-team/capacitor) and its Haptics plugin | MIT |
| [Capacitor Barcode Scanner](https://github.com/ionic-team/capacitor-barcode-scanner) | MIT |
| [ZXing](https://github.com/zxing/zxing) (Android) | Apache-2.0 |
| [Google ML Kit barcode scanning](https://developers.google.com/ml-kit/terms) (Android) | Google APIs Terms of Service |
| OutSystems barcode libraries (iOS, Android) | see their repositories |
| AndroidX | Apache-2.0 |

## Website

Inter and JetBrains Mono fonts, SIL Open Font License 1.1 ([site/fonts/OFL.txt](site/fonts/OFL.txt)).

## Names

Windows, Spotify, iPhone, Safari, Android, YouTube and other names are trademarks of their owners. Couchpad is an
independent project, not affiliated with or endorsed by any of them.
