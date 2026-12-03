# Couchpad design

A remote for the living room: dim light, one hand, thumb reach. Dark only, calm surfaces, one warm accent for "this is on / this is the main action". All values live as tokens at the top of `web/style.css`; nothing else hard-codes a colour or font size.

## Tokens

| Token | Value | Use |
|---|---|---|
| `--bg` | `#0f1216` | page, tab bar, input wells in sheets (also `theme_color`) |
| `--surface` | `#171b21` | trackpad, buttons, sheets, grouped lists |
| `--raised` | `#20252d` | pressed state, buttons inside sheets, toast, selected segment |
| `--line` | `#2a303a` | hairlines, input borders, outlined modifier chips |
| `--scrim` | `rgb(5 7 9 / .62)` | behind sheets |
| `--text` / `--muted` | `#ebe6dd` / `#8d949f` | body text / labels, captions, inactive tabs |
| `--accent` | `#ec9a62` | selected tab, armed modifier, primary button, focus ring |
| `--on-accent` | `#1d1108` | text on accent fills |
| `--accent-soft` | accent at 15 % | tinted fills (keyboard button, play/pause, selected chip) |
| `--ok` `--warn` `--bad` | `#7cc48f` `#e2c46b` `#e8806f` | connection dot, macros banner, errors |
| `--c-*` | accent, red, green, blue, amber, violet | user-chosen macro button colours |

Type: system stack (`--font`), scale `--fs-xs 12 / sm 14 / md 16 / lg 18 / xl 22 / pin 34`. Numbers that change (PIN, slider values, seek labels) use `tabular-nums`. Inputs are 16 px or larger so iOS never zooms.

Shape: radii `--r-sm 10 / md 14 / lg 22 / pill`. Tap targets `--tap 44` minimum, `--tap-lg 56` for primary actions. Gutter `--edge 16`, gap `--gap 8`. Tab bar `--tabbar-h 58` plus the bottom safe area.

Motion: `--dur 140ms`, `--ease`. Only transform and opacity animate (press `scale(.97)`, sheet slide-in, macro busy bar). `prefers-reduced-motion` turns all of it off.

## Patterns

- **Icons:** one set, inline SVG `<symbol>`s in `index.html` (24 px grid, 1.8 stroke, round caps) plus `web/icons.js` for macro icons in the same style. Filled glyphs (play, prev, next) add `class="fill"`. No emoji. Icon-only buttons always carry `aria-label`.
- **Buttons:** borderless `--surface` fills. Primary is an accent fill. Toggles (modifier chips) are outlined when off, accent-soft with an accent ring when on.
- **Segmented control:** pill track in `--surface`, selected segment in `--raised` (Media: Player | Spotify | Anime, remembered in `pcr.mediaMode`).
- **Captioned keys:** the Anime grid (YouTube-style player keys) shows a glyph or short number (`-10`, `<`, `,`) over a 12 px muted caption, so every shortcut says what it does.
- **Sheets:** bottom sheets on `--surface` with `--r-lg` top corners and safe-area padding; buttons inside use `--raised`.
- **Grouped list:** settings and paired devices sit in a `--surface` card with hairline separators; section headings are 14 px muted sentence case.
- **Status:** one 8 px dot + word in the top bar (Connected / Reconnecting / Needs pairing). It is the only dot in the UI and it carries state.
- **Keyboard open (Type tab):** `body.kb-open` hides the tab bar and install banner and sizes the app to `visualViewport.height`, so the trackpad strip shrinks and the keys sit above the keyboard.
- **Copy:** short and specific, sentence case, no exclamation marks.

## Mark

`web/icon.svg`: dark rounded square, a lighter trackpad shape, one accent dot. `tools/make_icons.py` renders it to `icon-180.png` (full bleed, for iOS), `icon-192.png` and `icon-512.png`.
