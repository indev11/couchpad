#!/usr/bin/env bash
# UNTESTED STUB: written on Windows, never run on a Mac. Expect to fix it on first use.
# Builds dist/Couchpad.app with PyInstaller and a .dmg with create-dmg.
# Prereqs: python 3.11+, `pip install -r agent/requirements.txt -r agent/requirements-dev.txt`, `brew install create-dmg`.
# Not notarized: users must right-click > Open until an Apple Developer account ($99/yr) signs and notarizes it.
# Accessibility permission (System Settings > Privacy & Security) is required for input and is granted per app.
set -euo pipefail
cd "$(dirname "$0")/../.."
python -m PyInstaller packaging/pcremote.spec --noconfirm --distpath dist --workpath build
# TODO(mac): the spec builds a one-folder app; to get a .app bundle add a BUNDLE(...) step for sys.platform == "darwin".
mkdir -p dist/dmg && cp -R dist/Couchpad dist/dmg/
create-dmg --volname Couchpad dist/Couchpad.dmg dist/dmg
