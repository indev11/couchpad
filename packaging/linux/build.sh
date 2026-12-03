#!/usr/bin/env bash
# UNTESTED STUB: written on Windows, never run on Linux. Expect to fix it on first use.
# Builds dist/Couchpad (PyInstaller one-folder) and a tarball. An AppImage needs appimagetool and an AppDir; left as TODO.
# Prereqs: python 3.11+, `pip install -r agent/requirements.txt -r agent/requirements-dev.txt`.
# Input injection uses /dev/uinput: the user must be in the `input` group or have a udev rule (see packaging/README.md).
# The tray needs libayatana-appindicator (GNOME needs the AppIndicator extension); without it the app runs headless.
set -euo pipefail
cd "$(dirname "$0")/../.."
python -m PyInstaller packaging/pcremote.spec --noconfirm --distpath dist --workpath build
tar -C dist -czf dist/Couchpad-linux.tar.gz Couchpad
# TODO(linux): AppDir + appimagetool -> dist/Couchpad.AppImage
