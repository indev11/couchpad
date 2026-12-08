# Publishing the phone apps: what it takes

Nothing is published. This is the checklist for if it ever is. Store rules change: check the current text before
submitting. Approval is never guaranteed.

## Apple App Store

| Requirement | State |
|---|---|
| Apple Developer Program, $99 a year | Not joined. Needed for TestFlight and the store |
| Signed build uploaded from Xcode 26 or later | CI builds unsigned only. Add a signing certificate and provisioning profile as repository secrets, or build on a Mac |
| Privacy policy URL | https://indev11.github.io/couchpad/privacy.html |
| Support URL | https://indev11.github.io/couchpad/support.html |
| App Privacy questionnaire | "Data Not Collected" (see PRIVACY.md) |
| Permission texts | Local network and camera, set in `mobile/prepare.mjs` |
| Export compliance | `ITSAppUsesNonExemptEncryption` = NO is set |
| Reviewer can try it without a computer (guideline 2.1) | Built in: "Try the demo without a PC". Also attach a short screen recording with a real PC |
| Minimum functionality (4.2) | **The main risk.** The app is a web view. In its favour: bundled offline, native haptics and QR scanning, demo mode, no browser chrome. Apple may still reject it |
| Remote desktop / mirroring rules (4.2.7) | Couchpad mirrors no screen and connects only to the user's own computer on the local network; say so in the notes |
| Screenshots | 6.9-inch iPhone set; iPad set too if iPad stays enabled |
| Age rating, category, description | Utilities |
| Name and trademarks | Check "Couchpad" is free in App Store Connect; do not use Spotify or other marks in name, icon or keywords |
| EU traders (Digital Services Act) | Declare trader or non-trader status in App Store Connect |
| Third-party SDK privacy manifests | Check Xcode's privacy report before upload |

### Text for "Notes for review"

> Couchpad turns the iPhone into a trackpad and keyboard for the user's own computer. It needs a free companion
> program on that computer (https://github.com/indev11/couchpad). Without a computer, tap "Try the demo without
> a PC" on the first screen: every tab works and shows what would be sent. The app connects only to the address
> the user enters or scans, on their local network. The camera is used only to scan the pairing QR code. No data
> is collected. The connection is unencrypted by design for local use, which the website and documentation state.

## Google Play

| Requirement | State |
|---|---|
| Developer account, $25 once; new personal accounts must run a closed test with testers before production | Not joined |
| Signed release bundle (`.aab`) with your own upload key | CI builds a debug `.apk` only |
| Target the current required API level | Capacitor template targets a recent one |
| Data safety form and privacy policy URL | Declare no collection by the app; check ML Kit's disclosure guidance |
| Cleartext traffic | Enabled for local connections; explain if asked |
| Store listing: icon, feature graphic, screenshots | To make |

## Before either

- Test on real devices: haptics, camera scan, the local network prompt, reconnecting after sleep.
- Consider encrypting the connection; reviewers and users may expect it.
