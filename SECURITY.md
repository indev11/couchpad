# Security

## Read this before you use it

Couchpad gives a phone control of your mouse and keyboard. Anyone who controls the keyboard controls the computer.

**The connection is not encrypted.** The phone and the PC talk over plain HTTP and WebSocket on your local
network. Somebody who can watch or tamper with that network (a shared, public, hotel, school or office Wi-Fi, a
compromised router, another device doing ARP spoofing) can read what you type through Couchpad, including
passwords, can capture the pairing PIN or a paired phone's token, and can then control your computer.

The same applies to what the extra screens carry: titles of your open windows, names of programs playing sound,
text you send to the PC's clipboard, and OBS scene names.

So:

- Use it only on a network you trust, such as your home Wi-Fi with a strong password.
- Do not type passwords through it on a network other people use.
- Do not forward its port on your router and do not enable `allow_public`.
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

## Siri and Shortcuts (iPhone app)

The app keeps the PC's address and its pairing token in its own settings so Siri can connect without opening it.
Play, pause, skip and volume work while the phone is locked, so anyone holding your phone can use those. Lock, sleep
and macros ask you to unlock the phone first. Siri never sends a Windows password or command text.

## Reporting a vulnerability

Please do not open a public issue. Use **Security, Report a vulnerability** on the GitHub repository
(private reporting). Include what an attacker needs, what they get and how to reproduce it. This is a hobby
project: expect a reply within a couple of weeks, no bounty.

Only the latest commit on `master` is supported.
