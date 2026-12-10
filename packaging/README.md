# Packaging

Windows is the only target built and tested. The macOS and Linux scripts are untested stubs and CI does not run them.

## Build (Windows)

From the repo root, with the venv active:

```
pip install -r agent\requirements-dev.txt
python -m PyInstaller packaging\pcremote.spec --noconfirm --distpath dist --workpath build
python packaging\smoke.py dist\Couchpad\Couchpad.exe
iscc /DAppVersion=0.4.3 packaging\windows\couchpad.iss
```

`smoke.py` also takes `--dev` to test `python -m pcremote`. Installer output: `dist\Couchpad-Setup.exe`.

`packaging/entry.py` is the PyInstaller entry because `agent/pcremote/__main__.py` uses relative imports.

The packaged app defaults to tray mode and has no console. Env: `PCREMOTE_HOME` (data folder), `PCREMOTE_NO_BROWSER=1` (do not auto-open the pairing page). Flags: `--port N`, `--tray`, `--no-tray`.

## Manual checklist in Windows Sandbox

Enable "Windows Sandbox" in Windows Features, copy `Couchpad-Setup.exe` into the sandbox, then:

1. Run the installer. Expect no SmartScreen block you cannot click through (unsigned builds show "Unknown publisher": More info, Run anyway).
2. The administrator-windows box is ticked by default: expect one UAC prompt, then a scheduled task `Couchpad` and `netsh advfirewall firewall show rule name="Couchpad Admin"` lists one Private rule. Unticked: one UAC prompt for the rule named `Couchpad` instead, and an existing admin copy is removed. On a Public network the Couchpad window shows why phones are blocked.
3. Finish with "Start Couchpad now". Expect a tray icon and, because this is a first launch, the Couchpad window opening (`http://127.0.0.1:8765/desktop`, as an Edge or Chrome app window when available) with a QR, the address and a PIN.
4. Scan the QR with a phone on the same network as the host (the sandbox NAT may hide it from the LAN: if so, test from the sandbox browser at the shown address instead). Expect the app to open and pair.
5. Tray menu: Show pairing QR, Paired phones (revoke the phone, expect it to drop), Start with computer (a `PC Remote` shortcut appears in Startup), Open macros.json, Quit (process ends, port closes).
6. Launch Couchpad a second time while running: expect the pairing page to open, no second process.
7. Uninstall from Settings > Apps: the folder, Start Menu entry, Startup shortcut and (if added) the firewall rule are gone.

Record the result and the date here after each release candidate.

## Not verified

- `couchpad.iss` compiled on Windows with Inno Setup 6.7.3 (2026-12-03). The resulting installer has not been run; the checklist above is still open.
- macOS and Linux builds and input backends have never run.
- No code signing: Windows SmartScreen and antivirus may warn on unsigned builds.
