# Couchpad for iPhone and Android

The same page as the web app (`../web`), wrapped with [Capacitor](https://capacitorjs.com) so it installs as an
app, opens when the PC is off, vibrates on taps and scans the pairing QR code itself.

Nothing here is published to a store. The `mobile` GitHub Actions workflow builds both files; download them from
the run's **Artifacts** section.

## iPhone (sideload, free Apple ID)

1. Download `couchpad-ios-unsigned` and unzip it to get `Couchpad-unsigned.ipa`.
2. Install it with [AltStore](https://altstore.io) or [Sideloadly](https://sideloadly.io), which sign it with
   your own Apple ID. These are third-party tools; read what they ask for before signing in.
3. On the phone: Settings, General, VPN & Device Management, trust your Apple ID. On iOS 16 and later also turn
   on Settings, Privacy & Security, Developer Mode.
4. When Couchpad asks to find devices on your local network, allow it.

With a free Apple ID the app stops opening after 7 days and has to be installed again. A paid Apple Developer
account ($99 a year) removes that limit and allows TestFlight and the App Store; see
[docs/app-store.md](../docs/app-store.md).

## Android

Download `couchpad-android-debug`, unzip, copy the `.apk` to the phone and open it. Android asks you to allow
installs from that source. It is a debug build signed with a throwaway key, so a newer build cannot update it in
place: uninstall first.

## Building yourself

Needs Node 24. iOS needs a Mac with Xcode 26 or later; Android needs JDK 21 and the Android SDK.

    cd mobile
    npm ci
    npm run ios       # then open ios/App/App.xcodeproj
    npm run android   # then open the android/ folder in Android Studio

`ios/` and `android/` are generated and not committed. Change them through `prepare.mjs`.
