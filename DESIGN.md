# Couchpad design: Lamplight, frosted

A remote for the living room: dim light, one hand, thumb reach. Character: warm, tactile, calm. Think of a good physical remote under a lamp: a recessed touch surface, keys that stand up from it and sink when pressed, and one lit key per screen. Surfaces are frosted glass over a soft accent glow (`web/glass.css`, phone only): keys are translucent, blur is kept for the chrome that floats over content. Clear by default, Tinted by choice (Colour sheet); `prefers-reduced-transparency` turns both solid. All values live as tokens at the top of `web/style.css`; nothing else hard-codes a colour or font size.

## Colours

Six themes, chosen per device: **Amber** (default), **Ember**, **Rose**, **Sage**, **Lagoon**, and **Linen** (light, for daytime). A theme is one `[data-theme="…"]` block that sets `--bg --glow --slab --k1 --k2 --a1 --accent --on-accent --text --muted` (Linen also resets rims, shadows and state colours). Everything else is derived from those in `:root`.

- The phone keeps its choice in `pcr.theme` (`web/theme.js`); swatches in Settings carry their own `data-theme`, so each shows its colours.
- The PC window keeps its choice in `config.json` (`theme`); the server writes it into the page, and `pcremote/window.py` paints the native title bar from `config.THEMES`.
- A new theme means: a CSS block, an entry in `config.THEMES`, `config.MARKS` and `web/theme.js`, a swatch in both HTML files. `test_every_theme_matches_the_stylesheet_and_stays_readable` checks it (4.5:1 for text, muted text and accent).

## Tokens

| Token | Use |
|---|---|
| `--bg`, `--backdrop` | page; `--backdrop` adds lamp light from the top (`--glow`) |
| `--slab` / `--panel` | recessed surfaces: trackpad, cards, sheets |
| `--fill`, `--fill-press` | a raised key (`--k1` to `--k2`), and pressed |
| `--depth`, `--depth-press`, `--recess` | key standing up, key pushed in, surface cut into the page |
| `--lit`, `--lit-shadow` | the one lit key: play, OK |
| `--accent`, `--on-accent`, `--accent-soft` | selected state, primary button, focus ring, pressed zones |
| `--rim`, `--sh`, `--line-strong`, `--well` | top highlight, shadow colour, input borders, input background |
| `--ok --warn --bad`, `--c-*` | state; user-chosen macro icon colours |

Type: system stack, `--fs-xs 12 / sm 14 / md 16 / lg 18 / xl 22 / pin 34 / hero 34`, weights 400, 600, 700. Changing numbers use `tabular-nums`. Inputs are 16 px or larger so iOS never zooms.

Shape: radii `--r-sm 12 / md 16 / lg 26 / pill`. Tap targets `--tap 44` minimum. Gutter `--edge 14`.

Motion: a key shrinks to `scale(.95)` in 60 ms and springs back; a tab's content rises 6 px once; sheets slide in. Only transform and opacity animate. `prefers-reduced-motion` turns all of it off.

## Layout rules (thumb first)

- Three screens on a switch in the top bar: **Touch**, **Play**, **Run**. Settings is the button beside it; typing is part of Touch (the "Type on the PC" field).
- The player (previous, play, next, volume) sits at the bottom of Touch and Run, within thumb reach. Play has its own larger controls.
- What you press most sits lowest.
- Landscape: trackpad on the left, a column of controls on the right. Sheets fill the screen; the install banner is left out.

## Patterns

- **Icons:** one set, inline SVG `<symbol>`s in `index.html` (24 px grid, 1.8 stroke, round caps) plus `web/icons.js` for macro icons. Filled glyphs add `class="fill"`. Icon-only buttons always carry `aria-label`.
- **Keys:** every `button` is a raised key by default; flat chrome (tabs, switches, list rows, rocker parts) turns the shadow off.
- **Touch:** a dotted trackpad; under it Back, the type field and More; under that the player.
- **Type:** phone keyboard: trackpad, then Esc, Tab and the modifiers, then the arrows and More, then the text box with Backspace and Enter beside it. PC keyboard: trackpad above the keys (hidden under 600 px high).
- **Media:** Playing, Video, Apps (volume mixer) and Spotify behind a switch; transport and volume stay fixed under it.
- **Run keys:** two columns of wide raised keys, bottom-anchored: icon in a well (the key's colour), name, and one state line (Open, Muted, Playing, Recording, Current, Folder, Asks first). A muted or recording key fills its well with the accent. Page switch, with OBS as a page and the pencil, sits right above the player. One icon set; no program icons or pictures.
- **Settings tab:** This PC card with refresh, Pointer, Colour swatches in one row, Help as four tiles, paired phones.
- **Screen switch:** a segmented pill; the selected part is a raised key in the accent colour.
- **Sheets:** bottom sheets on `--slab`, `--r-lg` top corners, safe-area padding.
- **Intro (first run):** shown once before pairing, line drawing, one accented word per headline, outlined pill.
- **Status:** one 8 px dot and a word in the top bar. It is the only dot in the UI and it carries state.
- **Keyboard open (Type tab):** `body.kb-open` hides the tab bar and install banner and sizes the app to `visualViewport.height`.
- **PC window (`desktop/`):** loads `web/style.css` and adds only layout in `desktop/desktop.css`: a top bar that is also the title bar (Connect, Phones, Run keys, Settings), content up to 1160 px centred; Run keys shows three columns of wide keys, the editor under them and a preview of the phone's Run screen (hidden under 960 px). Confirms are inline, never `confirm()`. On Windows it is our own window (WebView2) with the title bar in the theme's colour.
- **Copy:** short and specific, sentence case, no exclamation marks.

## Mark

A rounded trackpad with one touch dot on a tile, nothing else. It takes the theme: dot in `--accent`, tile and pad from `--mark-tile` / `--mark-pad`.

- Follows the theme: the pairing screen, the PC top bar, the browser tab (`web/theme.js`), and the Windows title bar, taskbar and tray (`pcremote.tray.mark`, colours in `config.MARKS`).
- Fixed at install, so always Amber: home-screen and app icons, the `.exe` and shortcut icon. `web/icon.svg` is the source, `web/icon-*.png` are exports of it, `tools/make_ico.py` builds `packaging/couchpad.ico` from the 512 px one, and `mobile/make_icons.py` draws the app icons and splash.
