# Couchpad design

A remote for the living room: dim light, one hand, thumb reach. Character: calm, tactile, a little playful. Chrome stays quiet; the richness goes into the content moments (the D-pad, the now-playing card, the This PC card, the intro drawings). Dark only, frosted translucent panels on a deep blue-slate backdrop, one cool blue accent for "this is on / this is the main action". All values live as tokens at the top of `web/style.css`; nothing else hard-codes a colour or font size.

## Tokens

| Token | Value | Use |
|---|---|---|
| `--bg` / `--bg-hi` | `#0f1620` / `#1a2532` | backdrop: one radial tone shift inside the same slate, lighter at the top (also `theme_color`) |
| `--panel` | slate tint at 8 % | cards: trackpad, dials, now playing, stat cards, grouped lists, macro tiles |
| `--fill` / `--fill-press` | slate tint at 9 % / 18 % | button fills; translucent, so a button inside a panel steps up on its own |
| `--raised` | slate tint at 16 % | selected tab pill, selected segment and page chip, dial -/+ |
| `--well` | near-black at 35 % | text inputs, PIN field, step cards in the editor |
| `--line` / `--line-strong` / `--hi` | hairlines at 10 % / 16 %, white at 7 % | panel edges, input borders, dial track / top highlight edge |
| `--edge-hi` | `--line` ring + `--hi` top edge | the hairline highlight every panel carries |
| `--glass` / `--sheet` | slate at 72 % / 88 % | floating layers: tab bar, toast, install banner / sheets |
| `--glass-solid` / `--sheet-solid` | `#1c2633` / `#18212d` | the same layers where `backdrop-filter` is unsupported |
| `--blur` | `blur(18px)` | only on the four floating layers above, never on in-flow cards |
| `--shadow` | `0 10px 28px` black at 28 % | neutral soft shadow, floating layers only |
| `--depth` / `--depth-press` | white 9 % top inset + short black drop / black inner shadow | raised controls only (pills, round keys, OK, transport, key and chip buttons); pressed sinks in |
| `--scrim` | near-black at 60 % | behind sheets |
| `--text` / `--muted` | `#e6ecf3` / `#9ba8b8` | body text / labels, captions, inactive tabs |
| `--accent` | `#5eaaf7` | keyboard button, armed modifier, primary button, dial arc, progress, focus ring |
| `--on-accent` | `#04182c` | text on accent fills (7.3:1) |
| `--accent-soft` | accent at 16 % | tinted fills (play chips, busy macro, picked icon) |
| `--highlight` | `#ffed4c` | the one warm note: the emphasised word in an intro headline and the intro step counter. Nowhere else |
| `--ok` `--warn` `--bad` | `#7cc48f` `#e2c46b` `#ee8a7a` | connection dot and the This PC check (green only means connected), macros banner, errors |
| `--c-*` | accent, red, green, blue, amber, violet | user-chosen macro icon colours |

Contrast (worst case, on the lightest fill it sits on): muted text 4.5:1 or better, accent as text 4.6:1 or better.

Type: system stack (`--font`), scale `--fs-xs 12 / sm 14 / md 16 / lg 18 / xl 22 / pin 34 / hero 34` (intro headlines). `--mono` for commands in the help sheet. Weights 400, 500, 600. Numbers that change (PIN, dial value, seek labels, device count) use `tabular-nums`. Inputs are 16 px or larger so iOS never zooms.

Shape: radii `--r-sm 10 / md 14 / lg 22 / pill`. Tap targets `--tap 44` minimum, `--tap-lg 56` for primary actions. Gutter `--edge 16`, gap `--gap 8`. Tab bar `--tabbar-h 64` plus the bottom safe area. Dial `--dial 200`. Round quick keys `--knob 56`. D-pad `--dpad` = 68 vw, capped at 248 px and shrunk by viewport height (never below 176) so it fits a 360x640 phone without scrolling.

Motion: `--dur 140ms`, `--dur-slide 260ms`, one `--ease`. Only transform and opacity animate: press `scale(.97)`, the active tab's content fades and rises 6 px once (220 ms, also each intro step), the tab line slides, sheet slide-in, macro busy bar. `prefers-reduced-motion` turns all of it off.

## Patterns

- **Icons:** one set, inline SVG `<symbol>`s in `index.html` (24 px grid, 1.8 stroke, round caps) plus `web/icons.js` for macro icons in the same style; `useSvg(id)` puts a symbol into JS-built buttons. Filled glyphs (play, prev, next) add `class="fill"`. No emoji or text arrows. Icon-only buttons always carry `aria-label`.
- **Panels:** `.panel` = `--panel` fill, `--r-lg`, `--edge-hi`. No blur, no shadow: depth comes from the translucent steps and the hairline.
- **D-pad (Pad > D-pad):** a `.seg` Trackpad | D-pad (saved in `pcr.padMode`). Four round quick keys with captions: Back (Alt+Left), Escape, Start (Win), Task view (Win+Tab). A `--panel` disc with four chevron arrows (`data-repeat`: one press on touch-down, repeat every 150 ms after a 400 ms hold, stop on release, cancel, blur or backgrounding) around a raised round OK (Enter). Below, two grouped pill rows: previous / play-pause / next and volume - / mute / +. Every key is one the agent accepts; `remote.test.mjs` checks every `data-key` against `protocol.py`.
- **Devices tab:** heading with a round refresh (re-asks for the device list, or reconnects at once when the socket is down). The This PC card: monitor chip, "Connected device" over "This PC" (the server sends no name), green check + Connected or muted Reconnecting / Needs pairing, and the real address (`location.host`). "Paired phones" with the count on the heading's right, then an "I can't connect" text link. Phones cannot be revoked from the phone (no message for it); the Pairing help sheet names the PC command. Settings list rows: line icon, label, value or chevron; Sensitivity opens the dial sheet, Install the app and Pairing help open help sheets, About is a static row.
- **Help sheet:** one `#help` sheet with one section per topic (connect, install, pair, sens). Copy comes from the README; the firewall command carries the real port.
- **Intro (first run):** shown once before pairing (`pcr.onboarded`), skipped when opened from a `#pin=` link or when already paired. Counter "1 / 3" in `--highlight`, Skip, a line drawing on a `--panel` disc (same stroke style as the icons, accent for the one thing to look at), a 34 px headline with one `--highlight` word, one muted sentence, an outlined accent pill (Continue, then Get started). Swipe moves between steps.
- **Dial:** a 270 degree ring with -/+ round buttons in the gap at the bottom. Sensitivity (More) draws the accent arc from the real slider value; the -/+ step the visually hidden range input, which stays the accessible control. The Volume dial (Media > Player) has no arc because volume is only relative key presses: the centre is Mute, -/+ send `vol_down` / `vol_up`.
- **Icon chips:** glyph over a 12 px muted caption (Player actions, Anime keys, Type modifiers). An armed modifier is a solid accent fill.
- **Macro tiles:** icon top-left in the button's colour, a small caption from its real steps (`Win+D`, `Command`, `3 steps`) over the bold name; lock badge top-right when it asks first; busy state is accent-soft with an accent ring.
- **Now playing (Spotify):** one card: label, a music-note chip beside the large title and artist, a 6 px progress bar, times and state, then raised transport pills with play/pause as the 72 px accent circle.
- **Tab bar:** a floating glass pill (Pad, Type, Media, Macros, Devices); the selected tab is text-coloured with a 16x2 accent line under it that slides with `transform`; the round accent button at its end is the keyboard shortcut (opens Type with the text field focused).
- **Segmented control:** pill track on `--panel`, selected segment `--raised` (Media: Player | Spotify | Anime, remembered in `pcr.mediaMode`).
- **Sheets:** bottom sheets on `--sheet` with blur, `--r-lg` top corners and safe-area padding.
- **Status:** one 8 px dot + word in the top bar (Connected / Reconnecting / Needs pairing). It is the only dot in the UI and it carries state. The This PC card repeats the word with a check when connected.
- **Keyboard open (Type tab):** `body.kb-open` hides the tab bar and install banner and sizes the app to `visualViewport.height`, so the trackpad strip shrinks and the keys sit above the keyboard.
- **Desktop window (`desktop/`):** the PC-side window loads `web/style.css` for the tokens and the shared patterns (`.panel`, `.macro`, `.chip`, `.step`, swatches, icon picks) and adds only layout in `desktop/desktop.css`: a 216 px sidebar (184 px under 1100 px) with the selected section on `--raised`, content up to 1120 px, the macro editor as a sticky panel beside the grid (under it below 1100 px). Works from 900x600. Confirms are inline (Cancel / red Revoke or Delete), never `confirm()`.
- **Copy:** short and specific, sentence case, no exclamation marks.

## Mark

`web/icon.svg`: Cushy, a blue throw pillow with a face, on a white bar in a near-black tile (a sibling of the Klartext mark). All icons and the website mascots are drawn by `tools/make_icons.py`; the website follows the Klartext landing page (near black, one blue, hairlines, Inter). It also writes `icon-180.png` (full bleed, for iOS), `icon-192.png` and `icon-512.png`.
