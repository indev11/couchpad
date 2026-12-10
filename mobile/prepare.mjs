// Run around `cap add`: "web" copies the phone page into www/, "ios" / "android" adjust the generated project.
// ios/ and android/ are not committed, so every change to them has to be made here.
import { cpSync, existsSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url));
const at = (...p) => join(here, ...p);
const { version } = JSON.parse(readFileSync(at("package.json")));

function edit(file, from, to) {
  const text = readFileSync(file, "utf8");
  if (!text.match(from)) throw new Error(`${file}: expected ${from} (did the Capacitor template change?)`);
  writeFileSync(file, text.replace(from, to));
}

const step = process.argv[2];
if (step === "web") {
  rmSync(at("www"), { recursive: true, force: true });
  cpSync(at("..", "web"), at("www"), { recursive: true, filter: (src) => !src.endsWith(".test.mjs") });
} else if (step === "ios") {
  const app = at("ios", "App", "App");
  edit(join(app, "Info.plist"), /<dict>/, `<dict>
	<key>NSLocalNetworkUsageDescription</key>
	<string>Couchpad connects to your own computer on this network to control it.</string>
	<key>NSCameraUsageDescription</key>
	<string>The camera is used only to scan the pairing QR code shown on your computer.</string>
	<key>NSAppTransportSecurity</key>
	<dict>
		<key>NSAllowsLocalNetworking</key>
		<true/>
	</dict>
	<key>ITSAppUsesNonExemptEncryption</key>
	<false/>`);
  edit(at("ios", "App", "App.xcodeproj", "project.pbxproj"), /MARKETING_VERSION = [^;]+;/g, `MARKETING_VERSION = ${version};`);
  const delegate = join(app, "AppDelegate.swift"); // Siri actions live in the app target: no project file edits
  writeFileSync(delegate, readFileSync(delegate, "utf8") + readFileSync(at("siri.swift"), "utf8"));
  edit(delegate, "return true", "if #available(iOS 16.4, *) { CouchpadShortcuts.watch() }\n        return true");
  const assets = join(app, "Assets.xcassets");
  cpSync(at("res", "icon-1024.png"), join(assets, "AppIcon.appiconset", "AppIcon-512@2x.png"));
  const splash = join(assets, "Splash.imageset");
  for (const f of readdirSync(splash)) if (f.endsWith(".png")) cpSync(at("res", "splash.png"), join(splash, f));
} else if (step === "android") {
  const main = at("android", "app", "src", "main");
  // The PC speaks plain HTTP on the local network (see SECURITY.md).
  edit(join(main, "AndroidManifest.xml"), /<application/, '<application\n        android:usesCleartextTraffic="true"');
  edit(at("android", "app", "build.gradle"), /versionName "[^"]+"/, `versionName "${version}"`);
  // Android 17 blocks the local network for apps that target it unless they ask for a runtime permission.
  // Targeting 36 keeps the plain INTERNET permission enough. Ask for ACCESS_LOCAL_NETWORK before raising this.
  edit(at("android", "variables.gradle"), /targetSdkVersion = \d+/, "targetSdkVersion = 36");
  const res = join(main, "res");
  cpSync(at("res", "android"), res, { recursive: true });
  edit(join(res, "values", "ic_launcher_background.xml"), /#[0-9A-Fa-f]{6}/, "#1c1713");
  for (const dir of readdirSync(res)) {
    const f = join(res, dir, "splash.png");
    if (existsSync(f)) cpSync(at("res", "splash.png"), f);
  }
} else {
  throw new Error("usage: node prepare.mjs web|ios|android");
}
console.log(`prepared ${step}`);
