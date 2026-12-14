# Privacy

Effective 8 December 2026. This covers the Couchpad computer program, web app, iPhone and Android apps, and demo.

**Couchpad collects no data.** There is no account, no analytics, no advertising, no crash reporting and no server
run by the project. The authors receive nothing from your use of it.

## What stays on your devices

| Where | What | Remove it by |
|---|---|---|
| Computer, `%APPDATA%\pcremote` (Windows) or `~/.config/pcremote` | settings, macros, paired phone names, dates and token hashes | deleting the folder |
| Phone (browser storage or app storage) | the pairing token, your computer's local address, interface settings | revoking the phone, clearing site data, or deleting the app |

## What goes over the network

- Phone and computer talk directly on your local network (or your own VPN). It is **not encrypted** unless you set up
  HTTPS; see [SECURITY.md](SECURITY.md).
- Buttons that open a link or Spotify make the **computer** open that site or app, under its own privacy policy.
- **Updates (Windows).** Once a day the computer asks GitHub for the number of the latest release, so it can tell you
  about a new version. Turn this off with Settings, "Tell me about new versions". A release is downloaded only when you
  press Update, or after you turn on "Update automatically" (off by default). Nothing about you or your devices is
  sent beyond what any download shows GitHub (your IP address and the name "Couchpad").
- The window list sends program names and window titles to your phone, and the mixer sends program names, only
  while you look at those screens. "Send to PC" puts your text on the computer's clipboard (Windows may keep it in
  clipboard history) or opens your link there.
- OBS controls talk to OBS on the same computer. The OBS password is stored in `config.json` on the computer and is
  never sent to a phone.
- The "now playing" card reads the title and artist from Windows and sends them to your phone only.

## Phone permissions

- **Local network** (iPhone): to reach your computer.
- **Camera**: only while you scan the pairing QR code. Pictures are not stored or sent anywhere.
- **Vibration**: tap feedback.

The Android app's QR scanner component includes Google's ML Kit library. Couchpad does not choose it for
scanning, but Google's libraries are covered by [Google's terms](https://developers.google.com/ml-kit/terms), which
describe diagnostic data such libraries may send.

## Websites

The project website and demo set no cookies and load nothing from third parties. It is hosted on GitHub Pages;
GitHub logs visitor IP addresses as described in
[GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).
The demo runs entirely in your browser.

## Questions

Open an issue at https://github.com/indev11/couchpad/issues.
