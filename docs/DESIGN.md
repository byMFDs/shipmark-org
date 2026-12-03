# Design system (values live in `static/css/tokens.css`)

Shipmark looks like a printed page that happens to be alive: bone paper, warm black ink, large serif headlines, a
precise grid of hairlines, and one ultramarine accent that is used on purpose. It is calm, editorial and plain. It has
no gradients, no glow, no emoji and no stock icons. Colours: `docs/PALETTE.md`. The living reference of every
component, in both themes, is `/styleguide/` (development only).

## Concept

- **Say it plainly.** The first screen of the home page answers three questions in words a child could follow: what it
  is, who it is for, what to do next. The three marks are explained in one sentence each, and the page says out loud
  that marks do not rate code quality or business results.
- **Marks are ink.** An earned mark is a solid ink stamp (bone on graphite in the dark theme); a mark not earned is a
  dashed outline. Colour is never what tells you a mark was earned.
- **One accent.** The accent marks the one main action of a view, the focus ring, link hover and small signs of "live".
  It never fills large areas (except the app icon tile and the closing band's button).

## Type

| Role | Face | Notes |
|---|---|---|
| Headlines (h1, h2, display) | Source Serif 4, variable, optical size on | weight 440, tracking -0.022em, line-height 1.04 |
| Interface, text, h3 and smaller | Geist, variable | 16px body everywhere, line-height 1.6 |
| Data (domains, dates, code) | Geist Mono | only for values, never for labels |

All fonts are our own files in `static/fonts/` (OFL, `static/fonts/OFL.txt`), split by script (Latin, Latin Extended,
Cyrillic) so a page downloads only what it uses, with size-adjusted fallbacks so nothing jumps when they load. Type is
fluid: `--fs-hero` 40px on a phone to 88px, `--fs-h1` 34 to 60px, `--fs-h2` 28 to 44px, `--fs-h2-inner` 24 to 32px (a
section heading inside a page shell). Long German or Polish words wrap (`hyphens: auto`, `overflow-wrap`); a heading never
makes the page wider.

## Geometry and spacing

- Corners follow the size of the object: cards and panels 16px, buttons and fields 10px, small controls 6px, chips 6px,
  avatars round. Marks are small rounded rectangles.
- Depth comes from layered surfaces (paper < surface < raised) and hairlines. A soft shadow appears only on floating
  things (menus, popovers, toasts) and on a hovered card.
- Space is a 4px scale. Between page sections: `--section`, fluid from 56px to 144px. Gaps in grids: `--grid-gap`.
- The container is 80rem. Side padding: 16px under 360px wide, 20px from 360px, 28px from 48em, 40px from 64em.
- No element touches the screen edge on a phone. `python scripts/screens.py <folder> --audit --no-png` checks every
  page at any width and in any language for text closer than 16/20px to an edge, for tap targets under 44px (up to
  1024px wide, with a touch screen emulated) and for horizontal scroll.

## Project covers

Every cover fills the full width of its card or frame, in one fixed ratio, and is cropped with `object-fit: cover`, never
stretched or shrunk: project cards 16:10 (2:1 when the card is wide, by container query), list thumbnails 4:3, the project
page 16:10, the profile banner 3:1. Cards in one row have equal height: the grid stretches its items and the card pushes
its actions to the bottom. A project without a cover shows the first letter of its name in the headline face.

## Components (`components.css`)

- **Buttons.** Primary (the accent, one per view), secondary (surface and a 3:1 edge), ghost, danger. 44px tall (52px
  large), 36px small (44px on touch screens). Press: scale 0.97.
- **Halo.** The rotating comet around the GitHub sign-in buttons and "New project" is unchanged from the previous design
  (`.btn--halo`, a conic gradient that runs only while the button is hovered, focused or busy). Only its colours changed,
  through `--halo-track`, `--halo-lit`, `--halo-glow` and `--halo-spark`, each at least 3:1 on every layer in both themes.
  `pages/test_halo.py` pins its mechanics.
- **Fields.** Quiet wells with a 3:1 edge, 16px text (iOS never zooms), the accent for focus, checked states and switches.
- **Stamps.** `{% hallmark_stamp kind variant %}`: compact (cards), medium (rows), full (project page, home, How proof
  works; may carry dates). Earned: ink block, hairline inside its edge, a round icon with a tick. Not yet: dashed.
- **Cards.** `.project-card` (cover, title, author, stamps, tools, actions), `.card`, `.plate-row` (rows in lists),
  `.record` (a framed block with a quiet header), `.panel` (a form section).
- **Header and footer.** Not sticky. One line from 80em with the links in the true centre; below that a menu panel (the
  menu button is only its icon under 360px). The theme button is one icon that flips light and dark. The footer carries the
  tagline in the headline face.
- **Icons.** Our own set (`static/icons/`): 24px grid, 1.75px stroke, square caps, mitred joins, square dots. The GitHub,
  LinkedIn, Telegram and X marks are the official ones and are never redrawn. Account badges (verified, moderator) are cut-out
  shapes in `currentColor`.
- **Disclosures.** A plain `<summary>` is a 44px control with a chevron of its own.

## Landing (`pages/landing.html`, `pages/landing.css`)

Headline across the container; below it the three plain lines ("What it is", "Who it is for", "What to do next") and the
sign-in button on the left, and one verified project (a real one, or a clearly labelled example) on the right, so the
first screen is a single object, not a row of cards. Then: the three marks (stamp, claim, rule), how it works, who it is
for (two columns on a hairline), recent projects, the README badge, questions, and a dark closing band.

## Theme

Follows the device until the person clicks the button; the choice is kept in `localStorage`. `theme-init.js` applies it
before the first paint. The switch cross-fades with the View Transitions API where it exists and is instant otherwise or
with reduced motion. Both themes are checked by `scripts/contrast.py`.

## Motion (`motion.css`, `motion.js`)

Only transform and opacity move. Durations: 120ms (presses), 220ms (hovers, menus), 320ms (theme, the announcement),
700ms (sections). Kept: the halo, the proof-stamp strike, the announcement window, uptime bars, count-up, menus. Added:
calmer section reveals on scroll, card hover (a 2px lift, the cover zooms 3.5%), button press, the theme cross-fade.
`prefers-reduced-motion` shows the final state everywhere (`base.css` switches every animation and transition off, and
`pages/test_palette_motion.py` checks each animated selector has its own fallback). Loops run only while on screen and
stop in a hidden tab.

## Logo (`static/brand/`)

The mark is an S: three bars joined by two round turns, both stroke ends cut at 45 degrees like a punched hallmark. The
wordmark is Geist SemiBold set as outlines with the dot of the i redrawn as a square with one clipped corner, so the word
repeats the cut of the mark. `logo.svg` (lockup), `logo-mark.svg`, the dark copies, `app-icon.svg` (the mark in bone on an
ultramarine tile). `python manage.py make_icons` draws the favicon (16/32/48), the touch icon, the 512px app icon and the
1200x630 share image from those paths; `pages/test_brand.py` fails if they drift. Per-project share images
(`pages/og.py`) use the same ink card and Geist.

Three directions were drawn and compared at 16, 32, 64 and 128px (`docs/brand/logo-directions.svg`):

1. **Waterline**: a disc cut by a waterline, the lower half slipped aside (the Plimsoll mark on a ship's hull). Rejected:
   at 16px it falls into two dots.
2. **Stamp S**: chosen. One colour, one shape, still an S at 16px. A first, blocky version (seven-segment bars) read as the
   digit 5 and was dropped for round turns.
3. **Hull and mark**: a bowl hull with a clipped square stamp. Rejected: clip art.

## Accessibility

Text is at least 4.5:1 and every control edge, focus ring and halo colour at least 3:1 in both themes
(`scripts/contrast.py`, run by the tests). Focus is a 2px accent outline. Tap targets are 44px. Colour is never the only
cue (uptime bars differ by fill pattern, marks by fill and outline). Everything works with the keyboard; menus close with
Escape. Forced-colours mode has its own rules for the halo, stamps and tab marks.

## Performance and delivery

No build step and no Node: the CSS and JS in `static/` are written by hand and served as they are (WhiteNoise in
production). No script, style or font comes from another origin, so the CSP stays `default-src 'self'` with no inline
script or style. Fonts: Geist about 29 KB and Source Serif 4 about 122 KB for Latin pages, preloaded; other scripts only
when used.

## Badge (`projects/badges.py`)

The SVG badges keep their URLs and sizes (28px tall). Their palette follows the dark theme: an ink plate, bone text and the
periwinkle accent for earned marks. A badge sits on any page, so it uses fixed colours.

## Admin

django-unfold with `admin-palette.css` and the `UNFOLD` colours in `config/settings/base.py`, mapped onto the same tokens.
It is a staff tool on a third-party theme: it keeps that theme's 16px phone padding and is checked for horizontal scroll
only.
