"""Write the AltStore/SideStore source file for the latest release (run by the pages workflow).

    gh release view --json tagName,publishedAt,body,assets > release.json
    python tools/altstore.py Couchpad-unsigned.ipa release.json altstore.json

Version, bundle id and permissions are read from the IPA itself: AltStore refuses an app whose source disagrees."""
import json
import plistlib
import re
import sys
import zipfile

SITE = "https://indev11.github.io/couchpad"


def source(ipa, release: dict) -> dict:
    with zipfile.ZipFile(ipa) as z:
        name = next(n for n in z.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n))
        info = plistlib.loads(z.read(name))
    asset = next(a for a in release["assets"] if a["name"] == "Couchpad-unsigned.ipa")
    about = "Your phone as a trackpad, keyboard, media remote and macro pad for your PC, over your own Wi-Fi."
    icon = f"{SITE}/icon-512.png"
    return {
        "name": "Couchpad",
        "iconURL": icon,
        "website": f"{SITE}/",
        "apps": [{
            "name": "Couchpad",
            "bundleIdentifier": info["CFBundleIdentifier"],
            "developerName": "indev11",
            "localizedDescription": about + " Needs the free Couchpad program on the PC.",
            "iconURL": icon,
            "versions": [{
                "version": info["CFBundleShortVersionString"],
                "buildVersion": info["CFBundleVersion"],
                "date": release["publishedAt"],
                "localizedDescription": " ".join(release["body"].replace("\r", "").split("\n\n")[0].split()),
                "downloadURL": asset["url"],
                "size": asset["size"],
            }],
            "appPermissions": {
                "entitlements": [],  # the IPA is unsigned: it carries none
                "privacy": {k: v for k, v in info.items() if k.endswith("UsageDescription")},
            },
        }],
        "news": [],
    }


if __name__ == "__main__":
    ipa, release_json, out = sys.argv[1:]
    with open(release_json, encoding="utf-8") as f:
        data = source(ipa, json.load(f))
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
