import importlib.util
import plistlib
import zipfile
from pathlib import Path

spec = importlib.util.spec_from_file_location("altstore", Path(__file__).parents[2] / "tools" / "altstore.py")
altstore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(altstore)


def test_source_takes_version_and_permissions_from_the_ipa(tmp_path):
    ipa = tmp_path / "app.ipa"
    info = {"CFBundleIdentifier": "x.y", "CFBundleShortVersionString": "1.2.3", "CFBundleVersion": "1",
            "NSCameraUsageDescription": "scan", "CFBundleName": "App"}
    with zipfile.ZipFile(ipa, "w") as z:
        z.writestr("Payload/App.app/Frameworks/F.framework/Info.plist", plistlib.dumps({}))
        z.writestr("Payload/App.app/Info.plist", plistlib.dumps(info, fmt=plistlib.FMT_BINARY))
    release = {"publishedAt": "2026-01-01T00:00:00Z", "body": "New\r\nthings.\r\n\r\n| File |",
               "assets": [{"name": "Couchpad-unsigned.ipa", "url": "https://e/ipa", "size": 5}]}

    app = altstore.source(ipa, release)["apps"][0]

    assert app["bundleIdentifier"] == "x.y"
    assert app["versions"][0] == {"version": "1.2.3", "buildVersion": "1", "date": "2026-01-01T00:00:00Z",
                                  "localizedDescription": "New things.", "downloadURL": "https://e/ipa", "size": 5}
    assert app["appPermissions"] == {"entitlements": [], "privacy": {"NSCameraUsageDescription": "scan"}}
