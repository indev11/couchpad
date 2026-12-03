# Couchpad design

A remote for the living room: dim light, one hand, thumb reach. Dark only, frosted translucent panels on a deep blue-slate backdrop, one cool blue accent for "this is on / this is the main action". All values live as tokens at the top of `web/style.css`; nothing else hard-codes a colour or font size.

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
| `--scrim` | near-black at 60 % | behind sheets |
| `--text` / `--muted` | `#e6ecf3` / `#9ba8b8` | body text / labels, captions, inactive tabs |
| `--accent` | `#5eaaf7` | keyboard button, armed modifier, primary button, dial arc, progress, focus ring |
| `--on-accent` | `#04182c` | text on accent fills (7.3:1) |
| `--accent-soft` | accent at 16 % | tinted fills (play chips, busy macro, picked icon) |
| `--ok` `--warn` `--bad` | `#7cc48f` `#e2c46b` `#ee8a7a` | connection dot, macros banner, errors |
| `--c-*` | accent, red, green, blue, amber, violet | user-chosen macro icon colours |

Contrast (worst case, on the lightest fill it sits on): muted text 4.5:1 or better, accent as text 4.6:1 or better.

Type: system stack (`--font`), scale `--fs-xs 12 / sm 14 / md 16 / lg 18 / xl 22 / pin 34`. Weights 400, 500, 600. Numbers that change (PIN, dial value, seek labels, device count) use `tabular-nums`. Inputs are 16 px or larger so iOS never zooms.

Shape: radii `--r-sm 10 / md 14 / lg 22 / pill`. Tap targets `--tap 44` minimum, `--tap-lg 56` for primary actions. Gutter `--edge 16`, gap `--gap 8`. Tab bar `--tabbar-h 64` plus the bottom safe area. Dial `--dial 200`.

Motion: `--dur 140ms`, `--ease`. Only transform and opacity animate (press `scale(.97)`, sheet slide-in, macro busy bar). `prefers-reduced-motion` turns all of it off.

## Patterns

- **Icons:** one set, inline SVG `<symbol>`s in `index.html` (24 px grid, 1.8 stroke, round caps) plus `web/icons.js` for macro icons in the same style; `useSvg(id)` puts a symbol into JS-built buttons. Filled glyphs (play, prev, next) add `class="fill"`. No emoji or text arrows. Icon-only buttons always carry `aria-label`.
- **Panels:** `.panel` = `--panel` fill, `--r-lg`, `--edge-hi`. No blur, no shadow: depth comes from the translucent steps and the hairline.
- **Stat cards (More):** small muted `.label` over a `.figure` (22 px, 600). Only real values: PC connection state and paired device count. No clock (the iOS status bar shows it) and no volume level (the app does not know it).
- **Dial:** a 270 degree ring with -/+ round buttons in the gap at the bottom. Sensitivity (More) draws the accent arc from the real slider value; the -/+ step the visually hidden range input, which stays the accessible control. The Volume dial (Media > Player) has no arc because volume is only relative key presses: the centre is Mute, -/+ send `vol_down` / `vol_up`.
- **Icon chips:** glyph over a 12 px muted caption (Player actions, Anime keys, Type modifiers). An armed modifier is a solid accent fill.
- **Macro tiles:** icon top-left in the button's colour, a small caption from its real steps (`Win+D`, `Command`, `3 steps`) over the bold name; lock badge top-right when it asks first; busy state is accent-soft with an accent ring.
- **Now playing (Spotify):** one card with label, large title, artist, progress bar, times and round transport, play/pause the accent circle.
- **Tab bar:** a floating glass pill; the selected tab is a raised pill; the round accent button at its end is the keyboard shortcut (opens Type with the text field focused).
- **Segmented control:** pill track on `--panel`, selected segment `--raised` (Media: Player | Spotify | Anime, remembered in `pcr.mediaMode`).
- **Sheets:** bottom sheets on `--sheet` with blur, `--r-lg` top corners and safe-area padding.
- **Status:** one 8 px dot + word in the top bar (Connected / Reconnecting / Needs pairing). It is the only dot in the UI and it carries state.
- **Keyboard open (Type tab):** `body.kb-open` hides the tab bar and install banner and sizes the app to `visualViewport.height`, so the trackpad strip shrinks and the keys sit above the keyboard.
- **Copy:** short and specific, sentence case, no exclamation marks.

## Mark

`web/icon.svg`: slate rounded square, a lighter trackpad shape, one blue accent dot. `tools/make_icons.py` renders it to `icon-180.png` (full bleed, for iOS), `icon-192.png` and `icon-512.png`.
