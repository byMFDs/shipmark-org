# Design system (values live in `static/css/tokens.css`)

A public record of shipped work: each project is a framed record, and proof is a flat mark struck on it.
Upgrade part 2 (2026-11-20) made it soft and layered: the same brand colours, rounded geometry, light hairlines, a
graphite dark theme. Rules:
- Depth = layered surfaces (page < card < menu) + hairlines. No bevels, no gradient washes. A soft shadow only on
  floating things (menus, popovers, toasts) and on a hovered card. One gradient on purpose: the halo ring of a few
  buttons (Components).
- Lime (`--accent`, `#B6FF3B`) is the only green and the only bright colour: the action colour and the colour of
  earned proof (proof badges, proof notes, focus ring, "up" signals), always with ink text on it. Everything else is a
  calm neutral without tint (polish/core-fixes). No other accents. In the dark theme only buttons and stamps carry large lime fills.
- Corners follow the size of the object (Geometry). People are round.
- Mono uppercase labels (12px, tracked) name things: record headers, meta lines, eyebrows, stamp dates. Never on long
  sentences. Headlines are Manrope, body is Inter. Text is left-aligned.
- Motion answers an action, or marks a fact appearing (Motion). Transform and opacity only.

## Color (light / dark)

Roles, values and the measured matrix: `docs/PALETTE.md`. Check: `python scripts/contrast.py` (exit code 1 below AA);
`pages/test_tokens.py` runs the same rules on every test run. The dark theme is used by the toggle, by the OS setting
(the `prefers-color-scheme` block must equal the `[data-theme="dark"]` block; a test compares them), and always inside
`.band` and `.lightbox`. Never hard-code a colour in page CSS: a test fails on any hex or rgb() outside `tokens.css`,
`admin-palette.css` (the admin cannot load the site's tokens) and the styleguide's before/after sample.

Layers:

| Layer | Light | Dark | Used by |
|---|---|---|---|
| `--paper` | `#F5F5F3` | `#121212` | the page (with the thin grid; a lamp of light in the dark theme) |
| `--surface` | `#FFFFFF` | `#1F1F1F` | cards, records, panels, plates, feed and thread cards |
| `--raised` | `#FFFFFF` + shadow | `#2A2A2A` + shadow | menus, popovers, toasts, the phone menu, tooltips |
| `--field` | `#FAFAF8` | `#171717` | inputs, selects, textareas, checkboxes, code values, the theme switch track |
| `--line` | `#E2E2DE` | `#3B3B3B` | hairlines and card frames (decorative) |
| `--line-strong` | `#86868A` | `#76767A` | edges of controls only: fields, secondary buttons, checkboxes, halo ring (3:1) |

### Measured contrast (WCAG 2.x; AA = 4.5:1 text, 3:1 UI). Current values: `docs/PALETTE.md` and `scripts/contrast.py`
(the table below is from 2026-11-20, before the neutral palette).

| Pair | Light | Dark | Min |
|---|---|---|---|
| `--text` on paper / surface / raised / field | 16.20 / 17.59 / 17.59 / 16.79 | 15.80 / 14.05 / 12.60 / 15.27 | 4.5 |
| `--muted` on paper / surface / raised / field | 11.45 / 12.44 / 12.44 / 11.87 | 7.37 / 6.56 / 5.88 / 6.99 | 4.5 |
| `--muted` on the tint over raised (quiet hover) | 11.29 | 4.97 | 4.5 |
| `--accent-text` on paper / surface / raised | 11.45 / 12.44 / 12.44 | 11.26 / 10.01 / 8.98 | 4.5 |
| `--danger` on paper / surface / raised | 11.45 / 12.44 / 12.44 | 11.26 / 10.01 / 8.98 | 4.5 |
| ink on lime (primary button, hallmark, stamp) | 13.79 | 13.79 | 4.5 |
| ink on teal (primary button, hover) | 10.61 | 10.61 | 4.5 |
| `--paper` on `--text` (chosen theme option, skip link) | 16.20 | 15.80 | 4.5 |
| `--line-strong` on paper / surface / raised / field | 4.12 / 4.48 / 4.48 / 4.28 | 4.09 / 3.64 / 3.26 / 3.88 | 3 |
| focus ring (lime with an ink edge) on any layer | 16.20+ (ink edge) | 11.67+ (lime) | 3 |
| halo comet head on its lit track | 5.27 | 3.58 | 3 |
| `--surface` on `--paper` · `--raised` on `--surface` | 1.09 · 1.00 (shadow) | 1.12 · 1.12 | depth |
| `--line` on `--surface` | 1.41 | 1.44 | decorative |

## Type
- Manrope (variable 200-800; headlines, weight 500, tracking -0.03em) · Inter (variable; body and UI) ·
  IBM Plex Mono 400 (labels, code, numbers in records, stamp dates). Self-hosted woff2 (Latin, Latin-ext, Cyrillic by
  `unicode-range`), licences in `static/fonts/OFL.txt`. Fallbacks: local Arial / Liberation Sans scaled to each
  font's metrics (`size-adjust`), so swapping causes no layout shift.
- Root 100% (16px), 106.25% (17px) from 64em. Scale 1.25: fs--2 .75rem (mono labels, the smallest text) · fs--1 .8125 ·
  fs-0 1 · fs-1 1.25 · fs-2 1.563 · fs-3 1.953 · fs-4 2.441 · fs-5 3.052.
- Headings grow with the screen (`clamp()`): `--fs-h1` clamp(1.875rem, 1.35rem + 2.3vw, 3.052rem) (30px on a 360
  phone, 52px on a laptop; it was 39px on phones), `--fs-h2` clamp(1.5rem, 1.2rem + 1.4vw, 2.441rem), `--fs-h3`
  clamp(1.125rem, 1rem + .6vw, 1.5625rem); `--fs-h1-narrow` one step down for card and narrow pages, sheets, threads;
  `--fs-hero` clamp(2.25rem, 1.4rem + 4.6vw, 5.5rem) (landing). Page titles (`.page-head`, profile name, project
  title, content pages, errors) all use `--fs-h1`; nothing sets its own heading size per breakpoint any more.
- Body line-height 1.55, max line 68ch; body 16px on phones, 17px from 64em. `.lede` 1.0625rem on phones, 1.25rem from
  48em, muted, max 52ch. Inputs are at least 16px everywhere (iOS does not zoom).
- Headlines hyphenate (`hyphens: auto`) on phones so German and Polish never widen a 360px screen.

## Geometry and depth
- Corners (`tokens.css`): `--radius-card` 14px (cards, records, panels, plates, menus, popovers, toasts, empty states,
  profile card and stats, owner bar, auth cards, community cards, styleguide panels) · `--radius-btn` 10px (buttons,
  theme switch, language select, nav links, side navigation rows, menu items) · `--radius-field` 8px (inputs, selects,
  textareas, code values, notices, form errors, proof note, blockquotes and code blocks, embed preview, cover preview,
  the admin's fields) · `--radius-sm` 6px (thumbnails, screenshots in lists, checkboxes, tooltips, image tiles,
  composer previews) · `--radius-xs` 3px (uptime bar tops, inline code, small counters) · `--radius-pill` (chips, tags,
  hallmarks, status pills, compact stamps, counts) · avatars 50%.
- Nested corners stay concentric: inner = outer - gap. A picture at the top of a card gets the card's corner minus its
  1px border and the card clips it (`.card__media`, `.feed-card__cover`); the profile card clips its cover; menu items
  inside a 14px menu with 4px padding are 10px.
- Frames are 1px `--line` hairlines; only controls get the 3:1 `--line-strong` edge. Danger sections keep a 3px
  `--danger` rule on top.
- Hover on interactive cards (`.card`, `.feed-card`, `.news-card`, `.thread-card`, Discover and profile rows): a layer
  with the firmer frame and `--shadow-hover` fades in (opacity only), the cover scales 1.03. Floating things carry
  `--shadow-pop`.

## Space and mobile rules
- Space (4px base): s-1 .25rem ... s-9 6rem. Container side padding 16px on phones (`--pad`, plus safe-area insets),
  24px from 48em, 32px from 64em; content max 1200px.
- Vertical rhythm on phones is about a third tighter than before part 2: `--section` 40px (64px from 48em, 96px from
  64em; was 64px on phones); `.shell` 24px above / 48px below (32 / 64 from 48em, 48 / 96 from 64em); `.page-head`
  8px between lines and 24px after; records, panels, cards and empty states 16px inside on phones, 24px from 30em.
- Small things sit in rows that wrap, never one per line: meta lines, chips, stats, action buttons (the owner bar and
  error-page actions wrap instead of stacking full width).
- No horizontal page scroll at 360px (checked by `scripts/screens.py`, `overflow=0px`). Tabs and long rows scroll
  inside themselves without a visible scrollbar. Tap targets >= 44px (`--control-h`); `.btn--sm` is 36px only on
  `pointer: fine`. `dvh` for full-height things, `env(safe-area-inset-*)` on the header, footer, toasts, sheets and
  sticky tabs (sticky tabs use the inset as `top`, never as padding).

## Layout
- Page shell (`base.css`), used by every page except the landing: `<div class="container shell">`. Widths: default
  1200px, `.shell--narrow` 46rem (reading pages), `.shell--card` 32rem (sign in, report). Narrow widths are centred;
  text inside stays left-aligned.
- Header block: `.page-head` = optional mono eyebrow, h1, one lede, optional `.page-head__actions` (right of the text
  from 48em), closed by a hairline. Sheet pages use `.sheet__intro` in the left column instead.
- Pages that need columns declare them in their own CSS: 12 columns from 64em (project page, landing, `.sheet`), one
  column on phones. Project page: head across, then main (8) and proof column (4); phones: head, cover, marks, about,
  log, facts, embed. Form pages (`.sheet`): title left (4), framed panels right (8) from 64em.

## Hallmark
- Chip (`{% hallmark kind size earned fact %}`): a pill with a check and a mono label ("Repo owner", "Domain verified",
  "Steady"). Earned: lime fill, ink text. Not earned: dashed `--line-strong` outline, muted, "Not yet". Sizes S (lists),
  M, L (project page: chip + one fact line). Names stay English in every language except Ukrainian (docs/EDITING.md).
- The first mark proves repository ownership, never who wrote the code. Internal id `authored`; shown as "Repo owner".

## Hallmark stamp (`{% hallmark_stamp %}`, `includes/hallmark_stamp.html`)
The brand's own mark for earned proof, like an assay mark struck on metal: flat, precise, not a toy medal.
- `{% hallmark_stamp kind "compact" %}`: a pill with the hallmark's own glyph (commit node, ring with a dot, three
  bars: the shapes of the SVG badges) and the name, for cards and rows.
- `{% hallmark_stamp kind "full" True earned_at confirmed_at %}`: a 10px-cornered stamp with the glyph in a ring, the
  name, and mono lines "Earned <date>" and "Last confirmed <date>" (a missing date leaves its line out: Steady is a
  rolling window and has no single start date).
- Not earned (`False`, either size): dashed outline, muted ink, "Not yet", never a date.
- Earned stamps: a flat lime fill with ink and ONE thin edge, `--proof-edge` (olive `#5B7A1A` in the light theme, a
  deeper lime `#9DC447` in the dark one; >= 3:1 against every layer). No inner rim, outer ring, halo or shadow
  (upgrade part 6). Focus belongs to the control around a stamp (`:focus-visible` only).
- Struck once when it first comes into view: drops in slightly rotated and scaled, presses (0.96) and settles, 460ms,
  60ms apart in a row (`motion.css` "Удар штампа", `motion.js`). Without JS, with reduced motion or if the script
  fails, the stamp is simply there.
- Data (dates) is passed in by the page; parts 4 (Proof wall) and 5 (project page) connect it. Shown on /styleguide/.

## Components (`components.css`; every one is on /styleguide/ in both themes)
- Cards in a row (audience cards, project cards, builder cards, plan cards later): the card is a column, its last
  row (actions, footer line) is pushed to the bottom with `margin-top: auto` and has a fixed minimum height, so buttons
  and bottom lines sit on one line across the row whatever the content above. Buttons side by side share one variant
  and size.
- Buttons: `.btn--primary` (lime, ink label, ink edge) · `.btn--secondary` (surface, 3:1 edge) · `.btn--ghost`
  (= `.btn--quiet`, text only) · `.btn--danger` (outline; `.btn--danger-solid` only for the final confirmation). Sizes
  `.btn--sm` 36px (44px on touch), default 44px, `.btn--lg` 52px; `.btn--icon` square. States change only `--btn-bg`,
  `--btn-fg`, `--btn-edge`: hover, press (scale .98 + hover colour), focus (2px lime ring with an ink edge, offset 3px),
  disabled (tint fill, muted label; a button waiting for a reply, `aria-busy`, keeps its look), loading (`aria-busy`;
  `busy.js` adds `data-busy-ring`: transparent label, a turning ring, same size).
- Halo (`.btn--halo`): GitHub sign-in buttons, "New project", "Publish project", the landing hero button and the Pro
  checkout buttons. At rest the ring is 1px, exactly like the edge of a plain secondary button beside it (primary: its
  ink edge). Lit (hover, focus, loading) it is 2px and a comet runs round it without end (one linear turn in 2.4 s, so the
  end of a turn is its start). The turning layer is always there and paused at rest: when the pointer leaves, the light
  stops in place and fades out (320 ms) instead of jumping back. Colours (`--halo-lit` track, `--halo-glow` body,
  `--halo-spark` head; neutral since polish/core-fixes, the motion itself unchanged): light theme ink track with a grey
  comet (`#141414` / `#48484B` / `#848488`); dark theme the 3:1 control edge with a light grey body and a lime head
  (`#76767A` / `#D6D6D4` / `#B6FF3B`). Every colour >= 3:1 on paper, surface and raised (`scripts/contrast.py`). Without conic-gradient: a static
  2px ring in the track colour. Reduced motion: the same ring, standing still. Forced colours: a plain border.
- Fields: `--field` well, 3:1 edge, 8px corners, >= 16px text; hover and focus firm the edge to `--text`, focus adds the
  lime ring. Error = danger edge + message with an icon under the field (`aria-invalid`, `aria-describedby`); a failed
  form gets an error summary that takes focus. Select has its own chevron (`.select-wrap`). Checkbox (6px corners) and
  radio: 20px controls in a 44px row. Switch (`.switch`, `role="switch"`): a pill track with a knob that moves with
  transform; on = ink track. `.code-value` + `.btn--copy` for values to paste.
- Tabs (`.tabs`, `.feed-tabs`, `.community-tabs`, the header nav): plain links with `aria-current`; current = text
  colour + a 2px rounded bar (`.tab-mark`, slides between pages with a view transition); phones scroll the row sideways
  with no visible scrollbar. Side navigation (feed, community boards): 10px rows, current = tint fill.
- Chips and tags (`.chip`): mono pills; current = ink fill. Status pill (`.status-chip`): sentence case, a teal dot with
  a soft ring (`--quiet`: grey dot), not mono caps, never proof lime: it is the person's own statement.
- Avatars (`{% avatar %}`, `{% user_avatar %}`): round; sizes xs 24 · s 32 · m 48 · l 96 · xl 128 (classes
  `avatar--24` ... `avatar--128`); the profile card shows 96 on phones, 128 from 48em.
- Badges after a name (official, moderator): one component, a glyph button with a mono tooltip (6px corners) that opens
  the shared popover (14px corners; a bottom sheet with rounded top on phones).
- Card (`.card`), record (`.record`: frame + mono header row), plate, panel (`.panel`, `--danger`), empty state
  (`.empty`: dashed 14px frame, three unstruck marks, one action; `.empty--plain` without the frame), toast (raised,
  14px, shadow; error = 3px danger edge on the left), dropdown menus (`.user-menu__panel`, `.mod-menu__panel`,
  `.site-search__panel`: raised, 14px, 4px inside, 10px items), proof note (8px; lime in light, a card with a lime edge
  in dark).
- Uptime bars: 3px rounded tops; state is never colour alone (up = solid teal, partial = striped, down = ink at the
  minimum, no checks = hollow).

## Landing (`pages/landing.html`, `landing.css`; upgrade part 3)
- Order: hero · How it works · What we check, and what we don't · Who it is for · Recently shipped (3 or 6 real
  projects, from three, when there are fewer than three in "Shipped this week"; `includes/shipped_week.html`) · README badge · FAQ ·
  closing band ("Less claim. More shipped."). Signed-in people go to For You.
- Hero: mono eyebrow, H1 "Proof of what you shipped with AI." (two lines on a 390 phone, sized by its column with
  `cqi`), lede, "Create your portfolio" (GitHub sign-in) + "Browse builders", one muted line of facts. On phones the
  two actions share a row and long labels wrap inside the buttons. Both touch targets are at least 44 px high.
- Hero card (`_hero_card.html`, a `.record`): the real published project with the most earned marks (compact stamps,
  checked facts, View project / Visit live) or, on a new site, the made-up "Relay" with an "Example" pill and caption.
  No image, so nothing delays the first paint.
- What we check: three full stamps, each with one sentence of its rule (numbers from the code), and a dashed
  "Self-declared, never checked" box with chips (dashed = not a mark).
- Recently shipped on phones: one row of cards that scrolls sideways inside itself (scroll snap, no scrollbar).
- FAQ: native `<details>` rows between hairlines, a chevron that turns; works without JS.
- Measured 2026-11-20 (fixtures of `scripts/screens.py`): 390 px wide 7322 → 4919 px tall (the footer is 669 of it); 1440 px 4900 → 4390.

## How proof works (`pages/how_proof_works.html`)
The markdown is split at its `## Title {#anchor}` headings (`pages.content.split_sections`): "On this page" lists them as
pills under the lede (they wrap on phones), and the sections `#authored`, `#live`, `#steady` open with the hallmark's
full stamp. Section heads carry the hairline; anchors keep working (`scroll-margin-top`).

## Header (`includes/site_header.html`, `site_nav.html`, `components.css` "Шапка")
- Phones: logo and the menu button in a 56px row (64px from 48em). The only space above the logo is the safe-area inset
  (status bar under `viewport-fit=cover`); sticky tabs below use the inset as `top`, not as padding (that padding was
  what doubled the gap on phones with a notch).
- The menu (a `<details>`, works without JS) opens a floating 14px card under the header, never past the screen (it
  scrolls inside): search, navigation (current page: tint fill + lime dot), "<n> verified projects" when shown, the main
  action, the account links in two columns, then language and theme (`includes/prefs.html`). `menu.js`: Escape, a tap
  outside, choosing a link and coming back with the Back button close it; while it is open Tab cycles inside it.
- 48-80em: the main action ("New project" / "Sign in with GitHub") stays beside the menu button.
- From 80em one balanced line: logo · For You, Discover, News, Community (only when the community is on) · the count
  (right) · search · main action · account. Not sticky on purpose: the feed and community tabs stick on phones, and two
  sticky bars would take a sixth of a small screen.
- "<n> verified projects" (`.site-count`, `pages/stats.py`): published projects of visible owners with at least one
  earned hallmark, cached 5 minutes, shown only from `PUBLIC_VERIFIED_COUNT_MIN` (default 9). A static lime dot (no
  pulse), the number counts up once. The old "<n> people joined" is gone.

## Footer (`includes/site_footer.html`)
- One 12-column grid: brand block (logo, `SITE_DOMAIN`, tagline) and three link columns (Product, Company, Legal; mono
  headings): 3 + 3 + 3 + 3 from 64em, brand across + 4 + 4 + 4 from 48em, brand across + two columns on phones.
- Bottom bar: "© <year> Shipmark" (`SITE_NAME`, never a person's name) and the controls. Language and theme share one
  row on every width; under 30em the theme options show icons only (their names stay for screen readers). Both share
  `--pref-h` (44px, 52px on touch), 10px corners and a 3:1 edge. The language select sends the form on change
  (`language.js`); without JS its "Change" button stays, joined to the select.

## Motion (`motion.css`, `motion.js`)
- Part 2 additions: the stamp strike (above) and the card hover layer (Geometry). Colour is never animated (the
  palette test allows only transform, opacity and clip-path in keyframes and transitions).
- Animations use transform and opacity only. Exception, on purpose: hover/focus colour and border-colour fades
  (120-200 ms, paint only, no layout). Nothing animates width, height, margin, top/left or font size.
- Loops run only while their block is on screen (`.is-inview`, IntersectionObserver) and stop in a hidden tab
  (`html.is-paused`, which also reaches `::before/::after`). At most 3 loops visible at once. These pause rules
  apply only when JS runs (`.js` is set in `<head>`); without JS nothing loops, nothing is hidden, and the strike
  shows its final state.
- Reduced motion: `base.css` turns off every animation and transition, so each element shows its final state;
  no reveal, no page transition, the tick head is hidden.
- Landing (upgrade part 3): the hero card's compact stamps strike once (60 ms apart), the full stamps of "What we check"
  strike as they scroll in, the idle shimmer on the hero's "Create your portfolio" is the only loop, every section rises
  in once. FAQ chevrons turn 180° when an answer opens. A hovered or focused halo is an answer to the person, not an
  ambient loop.
- Inner pages (every `.shell`), once, CSS only, `animation-fill-mode: backwards` (nothing keeps a transform afterwards, clicks work
  during it): the shell's children rise 10px into place (60 ms apart); list items (`.feed-list`, `.plate-list`, `.news__list`,
  `.mod-list`) follow one after another (first 8, 50 ms apart; later ones and "Load more" together); the three dashed marks of an
  empty state are set down and the first is pressed once and does not take. Cards (`.feed-card`, `.news-card`, `.card`): the frame
  firms up to `--line-strong` and the cover scales 1.03 inside its frame on hover; a press on the card's own link pushes it to
  .995. Profile stats count up once when in view (`[data-count]`, motion.js; skipped with reduced motion; the HTML has the real
  number).
- Error pages: one mark comes down, does not take and lifts away (once, 1.3 s); the dashed "Not yet" mark stays.
- Chrome: the footer's blocks rise in one after another when it comes into view (`data-reveal`), a hairline grows under a
  hovered footer link, the theme fill slides to the chosen option; the badge panel opens with a 160 ms fade-and-rise (sheet:
  slides up); the header count counts up once on load (800 ms, over a hidden copy of the final text, so no layout shift);
  the support "Received" stamp is pressed once. All transform/opacity, all off with reduced motion.
- Project page: marks strike in order on load (300 / 650 / 1000 ms), one tick highlight over the 30 uptime
  cells (1 loop). Everywhere: hover, press and focus answers, like/follow pop, menu and toast fades, page
  cross-fade.
- Page cross-fade is `@view-transition` (180 ms) inside `prefers-reduced-motion: no-preference`. Browsers
  without view transitions ignore the rule and navigate normally; `view-transition-name: site-header` is
  harmless there.
- Tab marks (Polish-3 stage 4): the current link's underline is an element, `.tab-mark` (header nav, Discover, For You,
  profile, /mod/ tabs). Each row has its own `view-transition-name` (`nav-mark`, `discover-tab-mark`, ...), so on a
  page-to-page navigation the mark slides to the new tab in 240 ms while the page cross-fades; a row on one side only
  just fades. Names are set only with motion welcome; the phone-menu copy is `display: none` (a duplicate name would
  cancel the transition).
- Theme switch: the page cross-fades to the new colours (same-document view transition, 180 ms; skipped with reduced
  motion and where unsupported).
- Reading progress (legal/content pages, news posts): a 2px `--muted` hairline at the top, scroll-driven
  (`animation-timeline: scroll()`), no JS; hidden where unsupported, with reduced motion and on pages too short to scroll.
- Answers in place: opened disclosures (hallmark explanation, DNS/meta help, phone filter and board folds) drop 4px in;
  a just-posted build log entry rises in (`.is-new`); the domain status after "Verify now" rises in (`.is-updated`); the
  "new replies" dot is set down once on load.
- Guard: `pages/test_motion.py` (keyframes move only transform/opacity; `@view-transition` and tab-mark names only with
  motion welcome; endless animations only in `[data-loop]` or on a hovered/focused/busy button).

## Performance
- Self-hosted woff2 in the browser (Latin set per page ~88 KB: Inter 48, Manrope 25, Plex Mono 15; Cyrillic and Latin-ext
  load only when the text needs them, by `unicode-range`). Inter + Manrope Latin (and Cyrillic for `uk`) are
  preloaded. Fallback fonts are size-adjusted, so the swap does not move the layout.
- Core CSS per page (tokens, base, components, motion): 85 KB raw, 21 KB gzip (2026-11-14; about half the raw size is comments); one page file on top. Core JS
  (6 small ES modules, deferred by `type="module"`): 8.7 KB raw, 3.1 KB gzip. Only `theme-init.js` is blocking
  (it sets the theme and `.js` before first paint).
- Images carry width/height and use `loading="lazy"` in project galleries and cards. Production
  `collectstatic` hashes every file (`CompressedManifestStaticFilesStorage`).
- Dead CSS check: a class that no template, JS or Python file mentions is removed (dynamic names such as
  `avatar--{size}` and `is-{status}` are the exceptions; search before deleting).

## Accessibility
- Skip link first in the tab order (44px, shown on focus), one `<main id="main">`, one `h1` per page, headings
  in order (an empty state under the page title is an `h2`).
- Focus: 2px `--focus` outline, offset 2px, on every control. No positive `tabindex`.
- Menus are native `<details>` (work without JS; `menu.js` adds Escape and outside click). Tabs are plain links
  with `aria-current`. The theme switch is a group of buttons with `aria-pressed`. The language switch is a
  labelled `<select>` in a POST form; with JS it sends on change, without JS a "Change" button sends it. Badges are buttons
  (`aria-haspopup="dialog"`, `aria-expanded`, label = kind); the header count has a hidden sentence with the exact number. Toasts live in an `aria-live="polite"` region; errors use `role="alert"`.
- Form fields have visible labels, `aria-invalid` and `aria-describedby` for errors; a failed form shows an
  error summary that takes focus.
- Checked 2026-11-11 in Firefox at 360/390/768/1024/1440 px, light and dark, `uk` (and `de` at 360 for long
  words): no horizontal scroll. Not checked: real iOS/Android, screen readers.

## Badge (`projects/badges.py`)
Drawn in Python with fixed colors from the light tokens (plate, graphite, steel, line) and green for stamps and
the count. Square corners. Pairs measured 2026-11-11: plate/graphite 15.46, steel/plate 6.14, plate/proof 7.89,
white/proof 7.96, line/plate 3.49 (border).

## Logo
- Mark C, "struck slash": a square with a slash and a full stop cut out. Path
  `M0 0H32V32H0ZM4 26H12L22 6H14ZM20 18H28V26H20Z` (even-odd). Files: `logo.svg`, `logo-mark.svg`, `favicon.svg`,
  PNGs for the touch icon and OG image; `logo-dark.svg` and `logo-mark-dark.svg` are light copies for the dark
  admin. `favicon.ico` (16/32/48, opaque: dark square, paper slash and stop, readable on light and dark tab bars) and
  `apple-touch-icon.png` are drawn from `logo-mark.svg` by `manage.py make_icons`; `favicon.svg` switches to the light
  mark under `prefers-color-scheme: dark`. Icon links use `{% static_v %}` (content hash), so a new logo is a new URL. Options A and B live in `static/brand/options/` (styleguide only).
- Wordmark: lowercase "shipmark" in Manrope 700 as outlines. Header and footer inline the SVG so it follows the theme.
  `SITE_NAME` stays "Shipmark" (capitalised in running text and page titles); only the logo files and the OG image spell
  it lowercase. `SITE_DOMAIN = "shipmark.org"` is shown in the footer, badges and embed snippets. The OG image
  (`og-default.png`) has the headline and the three marks baked in, with "Repo owner" as the first mark.

## Admin
django-unfold with the site's palette in both themes (`UNFOLD["COLORS"]` in `config/settings/base.py`: one scale from
paper to graphite; `static/css/admin-palette.css`: page paper, white / graphite cards, field wells, soft hairlines,
3:1 field edges, lime with ink for primary actions and the current sidebar item, 14px cards and 8px for the rest
(`BORDER_RADIUS`)). Logo and name from `branding.py`.

## Builder profiles and directory

- The profile uses a rounded cover, a circular avatar, a row of fact pills and a single row of primary actions. The four statistics reuse the count-up animation. Ship Week uses thirteen numbered cells, with the proof tokens for shipped weeks and a text description for each cell.
- Pinned projects use cover cards in a horizontal snap strip below 768 px. Proof wall groups full stamps by project and includes dates of first earning and last confirmation. The owner's completion checklist is a disclosure.
- Builders cards share the same row height and selection through a stretched profile link. Follow, Contact and role badges have their own controls. The grid grows from one to two to three columns. The GET filters collapse on the phone and keep the number of active filters visible.
- Settings sections use a side navigation at 768 px and up and a horizontally scrollable navigation on phones. Share & badge holds the profile URL and both SVG badge variants. The Users list in the admin shows verified-project and shipping-week columns and hiring filters. The change page shows read-only hallmark dates.

## Project cards, detail and sharing images

- `templates/projects/_card.html` serves the home page, For You, Discover and profile, plus related projects. The wide feed cover has a height cap. The default cover uses 16:10 and compact cards use 2:1. Covers use the stored thumbnail or a brand-colour initial. Cards stretch to the row height and align their actions at the bottom.
- A single row holds the earned compact stamps. On narrow cards with three stamps, the icons retain their accessible names and tooltips. The editorial Featured chip sits above the title. Weekly cards show Launched or Updated.
- The detail page keeps Visit live, GitHub, Like and Copy link on one row on mobile. The first screenshot retains its proportions and the rest use thumbnails. The shared native dialog opens a full screenshot, moves with the arrow keys and closes on Escape. Every screenshot has a direct file link.
- Proof follows the gallery in document order and sits in the right column on desktop. Full stamps use hallmark history dates. The uptime strip starts at 40 checks and a native progress bar shows the sample count before then.
- `pages/og.py` draws 1200×630 PNGs with Pillow, the brand mark and the server-only Manrope TTF from `pages/og_fonts/`. Layout measures text in pixels, wraps titles and adds ellipses to long lines. The PNG address changes with the visible text, hallmarks or renderer version. The standard storage caches it on the first image request. The page serves a stable image URL and the image route uses the standard PNG on error.
