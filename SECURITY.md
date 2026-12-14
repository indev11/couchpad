# Security

## Read this before you use it

Couchpad gives a phone control of your mouse and keyboard. Anyone who controls the keyboard controls the computer.

**Encryption is optional and off until you set it up.** Out of the box the phone and PC talk over plain HTTP on your
local network. Somebody who can watch or tamper with that network (a shared, public, hotel, school or office Wi-Fi,
a compromised router, another device doing ARP spoofing) can read what you type through Couchpad, including
passwords, can capture the pairing PIN or a paired phone's token, and can then control your computer. The same
applies to window titles, clipboard text and OBS scene names.

**Turn on HTTPS.** Open `http://<your PC>:8765/setup` on the phone, install the certificate, check its SHA-256
against the one in the Couchpad window, pair again over HTTPS, then tick "Require encryption" in the window.
From then on the network port answers nothing but the setup page, and phones paired before are refused.

- The certificate authority is made on your PC and can only vouch for `.local` names and private addresses, so
  trusting it does not let this PC pose as any website.
- Its private key is in your Couchpad data folder. Software running as you could read it and pose as a device on
  your home network. Remove the profile from the phone when you stop using Couchpad.
- The first download is over plain HTTP. Comparing the fingerprint is what makes it safe.
- The installed iPhone and Android apps and Siri shortcuts do not use HTTPS yet.

So, without it:

- Use Couchpad only on a network you trust, such as your home Wi-Fi with a strong password.
- Do not type passwords through it on a network other people use.
- Either way, do not forward its ports on your router and do not enable `allow_public`.
- Across networks, use a private VPN such as Tailscale rather than exposing the port.

## What protects you

- A 6-digit PIN to pair. 5 wrong guesses pause pairing for a minute, 30 turn it off until you press New PIN.
- The packaged app accepts a new phone only while the Couchpad window is open, and shows a notification when one
  pairs. A phone unused for 90 days is forgotten. Both can be changed in Settings.
- Each paired phone has its own random token; the PC stores only a hash of it. Revoke phones in the Couchpad window.
- Only private, loopback and Tailscale/CGNAT addresses are answered.
- WebSocket requests from other web pages (wrong `Origin`) and DNS rebinding names (wrong `Host`) are refused.
  The only extra origins accepted are the installed apps' (`capacitor://localhost`, `http://localhost`), and they
  still need the PIN or a token. Another local web server on the **phone** could use `http://localhost`, but it
  would also need the PIN.
- A phone can never create, change or read run-a-command or run-a-script macros. It can only trigger the ones
  you wrote on the PC, after a confirmation.
- The desktop window answers only the computer itself and needs a per-start key.

## Admin mode (on by default in the installer)

With the installer's "Control Task Manager and other administrator windows" box ticked, Couchpad runs with administrator rights, so the
warning above is worse: whoever steals a paired phone's token on your network controls the PC **as administrator**.
**Untick it** if you use any network you share with people you do not trust. Updating an older install by
itself never turns it on.

It tries not to hand those rights to other programs on the PC (they cannot connect as a phone, its files are in
Program Files, what it starts runs without the rights, macros cannot type sequences into administrator windows). It
is not a security boundary against software already running as you: such software plus a second device on your
network could still pair, and Couchpad's settings and phone list stay in your user folder.

## Unlocking from the phone app (off unless you tick it)

With "Let the phone app unlock this PC" ticked, the app sends your Windows password or PIN to the PC:

- It is encrypted to a key held by Windows for administrators and SYSTEM, with a one-time challenge, so listening
  on the network does not reveal it and a recording cannot be replayed. The app only encrypts to the key whose
  fingerprint it read from the QR code on your PC's screen. Typing the address by hand never sets that up.
- A task running as SYSTEM decrypts and types it, only while Windows reports the session locked. It does not
  listen to the network. The password is not stored.
- Anyone holding a paired phone's token can try passwords, 5 per 5 minutes, on top of Windows' own limits.
- Only the installed apps offer it. A page served over plain HTTP could be altered on the way.

Programs already running as you on the PC are not defended against: they can read Couchpad's data folder and
control your input without it.

## UAC prompts and the lock screen (off unless you tick it)

With "Also control permission (UAC) prompts and the lock screen" ticked, a paired phone works like a keyboard and
mouse plugged into the PC, including on the screens Windows protects from ordinary programs.

- **Whoever holds a paired phone's token controls the whole PC.** They can approve a UAC prompt. The connection is
  plain HTTP, so anyone able to watch your network can capture that token. Use it only on a home network where you
  trust every device, and revoke phones you no longer use.
- What you type on the lock screen or a UAC prompt with the trackpad and keyboard screens crosses the network
  unencrypted. For your Windows password use "Unlock PC", which encrypts it.
- A small helper runs as SYSTEM to do the typing. It never listens on the network: it reads a local pipe that only
  SYSTEM and administrators can open. Couchpad sends it input only while Windows shows a protected screen.
- Macros are never sent there.
- You cannot see the PC's screen from the phone. Look at the prompt before you approve it.
- Ctrl+Alt+Del cannot be sent.

## Siri and Shortcuts (iPhone app)

The app keeps the PC's address and its pairing token in its own settings so Siri can connect without opening it.
Play, pause, skip and volume work while the phone is locked, so anyone holding your phone can use those. Lock, sleep
and macros ask you to unlock the phone first. Siri never sends a Windows password or command text.

## Reporting a vulnerability

Please do not open a public issue. Use **Security, Report a vulnerability** on the GitHub repository
(private reporting). Include what an attacker needs, what they get and how to reproduce it. This is a hobby
project: expect a reply within a couple of weeks, no bounty.

Only the latest commit on `master` is supported.
