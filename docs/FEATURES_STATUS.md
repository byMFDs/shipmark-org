# Features status (branch `features-1`)

Brief: `docs/promts/features_master.md`. Plan: `docs/FEATURES_PLAN.md`.

## Stages
Order confirmed by the developer (2026-11-12): 2, 3, 4, 5, 6. Stage 2 is not postponed.

| # | Stage | Status |
|---|---|---|
| 0 | Plan | done 2026-11-12 |
| 1 | Foundations: I (screenshots bug, first), A, B models/admin, Sanction model/admin | done 2026-11-12 |
| 2 | Moderation: C | done 2026-11-12 |
| 3 | Profiles: D | done 2026-11-12 |
| 4 | Feed and news pages: E, public B | done 2026-11-12 |
| 5 | Design pass, buttons, effect, motion, copy: F, G | done 2026-11-12 |
| 6 | Leftovers, docs, legal, final tests: H | done 2026-11-12 (round complete, ready for review) |

## Decisions (proposed in the plan, change if the developer disagrees)
- Roles from one module `accounts/roles.py`; `can_moderate` = moderator badge or superuser, never `is_staff`.
- News lives in a new app `news`; public byline is always the system account "shipmark".
- Sanction expiry is computed per request; the active sanction is cached on the request.
- Profile tabs use `?tab=` (a path like `/u/<user>/log/` would collide with project slugs).
- "For you" score: likes, capped owner followers, hallmark count, Case/When recency buckets (portable SQL);
  SQL hallmark count has a parity test against `compute_hallmarks`.
- Explore stays; feed and explore share one filter parser. Not merged without approval.

## Stage 1 (done)
- I: cause = separate "Upload screenshot" form; Save/Publish never sent the file (dev DB had 0 screenshot rows,
  no `media/screenshots/`). Media serving, templates, pipeline and publish were fine. Fix: files in the main form,
  Publish button belongs to it (`form="project-form"`), thumbnails with Move/Remove via `form=` buttons, per-file errors.
- A: `UserBadge` (official/moderator), `accounts/roles.py` (can_moderate = moderator badge or superuser),
  `accounts/badges.py` (grant/revoke + AuditLog), admin inline + "Badges" list (superuser writes, staff reads),
  `grant_badge` command, reserved usernames, official-looking display names blocked (NFKC, case, punctuation),
  system account `shipmark` (migration, inactive, unusable password, official badge), marks next to names
  (profile, project page, feed, explore, landing, account menu), badges prefetched on lists.
- B: `news` app, `NewsPost` + admin (Django model permissions: superuser or staff with news.* perms), AuditLog.
- Sanction model + admin (superuser issues/changes/revokes, never deleted; staff read-only), `moderation/sanctions.py`.
- Extra (security): non-superuser staff can no longer edit is_staff/is_superuser/groups/permissions in the user admin
  (otherwise they could make themselves superuser and reach badges).

## Stage 2 (done)
- Report: statuses open / in review / resolved / dismissed, resolution note, `log_entry` target, `target_owner`,
  `source` (user / moderator). Reports on projects, profiles and build-log entries (`/report/log/...`).
- `/mod/` (moderator badge or superuser, 404 otherwise): queue with counts and filters, report detail with the
  object and the owner's history, one action form (reason required, shown to the person). Open count in the account menu.
- Decisions (`moderation/decisions.py`): dismiss, remove project (status `removed`, owner sees the reason),
  clear profile fields, mute, ban; restore and purge are superuser-only admin actions. All in AuditLog.
- Limits in settings: `MODERATION_MAX_MUTE` 7 days, `MODERATION_MAX_BAN` 14 days, `MODERATION_ACTIONS_PER_HOUR` 30.
  Permanent only for superusers. Moderators never act on superusers, official accounts, moderators, themselves.
- Enforcement: `accounts.roles.can_write` everywhere a user writes (mute blocks; settings, export, delete,
  unpublish and deleting own projects stay open). `BanMiddleware` ends the session and shows the ban page;
  GitHub sign-in of a banned account or a banned GitHub id is refused with the same page. Expiry per request.
- Ban evasion: `BannedIdentity` = HMAC-SHA256 of the GitHub id keyed from SECRET_KEY (+ fallbacks), kept only
  until the ban ends or is revoked; `prune_bans` daily. Documented in privacy, terms (7 languages), DATA_INVENTORY.
- In-app `Notice` for decisions (never names the reporter); mute banner; export includes sanctions and notices.
- "Moderate" menu on project pages, profiles, feed and list rows, log entries; acting links the newest open report
  or creates one in the moderator's name.

## Stage 3 (done)
- `User`: `headline`, `about` (≤1000 markdown), `location`, `status`, `skills` (M2M `Tag`, ≤10), `avatar`, `avatar_source`,
  `cover`; `ProfileLink` (≤6), `PinnedProject` (≤3). Migration 0006 copies `bio` to `about` and `website` to a website link;
  the old columns stay (deprecated, `editable=False`) until a cleanup migration. Tested on a DB copy (forward, back, forward).
- Pictures: one pipeline (`projects.images.clean_image`: checked, centre-cropped to 512×512 / 1500×500, WebP, no metadata,
  random names). "Use my GitHub picture" downloads once through `safe_fetch` from `avatars.githubusercontent.com` only.
  Files are deleted on replace, remove, moderation clear and account deletion (`accounts/avatars.py`, `accounts/signals.py`).
- Links: http(s) only, no passwords; GitHub / X / LinkedIn / Telegram must point to their own sites (`accounts/links.py`).
- Profile page: cover, avatar, marks, headline, status, location, links, stats, pinned, tabs Projects / Build log / About
  (built-with summary labelled self-declared), inviting empty states, picture as the social preview image.
- Settings: one form with grouped sections and a live preview card; data export has the new fields; moderators' "clear
  profile fields" now means picture and cover / headline and About / links.
- Muted users: the whole public profile is read-only (decided after review); they keep the language setting, export and
  deletion. Rate limits: 20 picture uploads and 5 GitHub downloads per hour per user.
- To do later: drop the deprecated `User.bio` / `User.website` columns (stage 6 or after).

## Stage 4 (done)
- `/feed/`: three tabs For you (default for everyone), Following, News. Desktop three columns (navigation, feed 640px,
  panel with filters, latest 3 news, tips), tablet two, phones one with sticky tabs and folded filters. Empty states have no
  dashed frame (`.empty--plain`).
- Filters in the URL, plain GET form (no JS needed): tag, tool, hallmark, time range, sort. They belong to For you.
  `?tab=latest` is kept as the old name (For you, newest first). "Load more" JSON plus Newer / Load more links.
- Ranking in SQL (`social/ranking.py`, formula and decay steps documented there): `(2 likes + followers/5 + 3 marks + 1) x decay`
  in whole numbers. SQL marks only rank; cards and the hallmark filter use `compute_hallmarks`. Parity test with 25 cases;
  the one known difference (verified row of an old domain) can only rank a project higher.
- Cards: small cover (thumbnail), owner with badges, tagline, marks, latest build-log update, like and follow (optimistic, social.js).
  Removed, hidden, draft, suspended and banned content excluded everywhere (tabs, filters, tag list, JSON).
- `/news/`, `/news/<slug>/`: public, anonymous OK, byline Shipmark + official badge, OG tags, sanitized markdown, drafts and
  scheduled posts 404, no write endpoints, plain pagination.
- Screenshots get a small WebP copy (`Screenshot.thumb`, max 640px) on save; feed cards, profile rows, Explore rows and landing
  cards use it; `manage.py make_thumbs` backfills old rows (once after deploy). The project page keeps the full image.
- Query counts do not depend on the number of cards (tested for every tab, filter path, signed in and out, JSON).
- Explore untouched; "News" added to the header navigation. Merge proposal: `docs/FEATURES_PLAN.md` section 7.
- Time range uses the launch time (`launched_at`, else `created_at`); no separate `published_at` column was needed.

## Stage 5 (done)
- G: hero eyebrow "For builders who ship with AI", supporting text replaced (uk as given in the brief), headline kept.
  "Live" is displayed as "Domain verified" (uk "Домен підтверджено", other languages keep the English name like "Repo owner")
  in chips, filters, tips, domain panel, admin actions, SVG badges, landing example and about / how-proof-works / terms /
  privacy in 7 languages. Internal id `live` unchanged. Steady wording untouched.
- F: page shell for every page (`.container.shell`, `--narrow` 46rem, `--card` 32rem, centred), `.page-head` header block with a
  hairline, `.sheet` panels reach the right edge, feed side columns equal (16rem, outer edges), profile stats full width.
- Buttons: 10px radius token, variant variables, press colour on touch, loading ring (`busy.js`, export forms opt out).
- Halo: GitHub sign-in buttons (header, login, feed nav, hero, closing), "New project", "Publish project"; idle shimmer on the
  hero button only. The specimen drift loop was removed so the hero keeps 3 loops (test guards one idle shimmer).
- Motion on inner pages: page rise, staggered lists, card hover/press, count-up on profile stats, empty-state marks.
- Fixed on the way: feed cards on phones put the marks in a second grid column (names wrapped letter by letter).
- Tests that hard-coded the placeholder contact email now read `branding.CONTACT_EMAIL` (the developer set a real one).
- Checked in headless Firefox (reduced motion) at 1440 and 390 px, light and dark: feed, explore, profile, project, edit, settings,
  login, how proof works, news, /mod/, landing. Not checked: real iOS/Android, the moving halo (screenshots are static).

## Stage 6 (done)
- Repo check: the 10-minute cooldown belongs to project + repository name, so a fixed typo or another repository is checked
  at once; hourly caps 6 per project and 20 per person; refused checks start no cooldown; the wait is a neutral (info) toast
  with the minutes left, and the edit page shows it too; a stored result for an older repository name is not shown.
- Sign-in toast language: the callback switches to the saved language before allauth writes the message; our own texts
  "Signed in as …" / "You are signed out." (7 languages); the language cookie follows the saved preference, so the page
  after sign-out stays in the same language.
- Footer: already printed `brand.LEGAL_OWNER_NAME` (config/branding.py); "YOUR NAME" was the old placeholder in a mono
  uppercase label. The same value fills "run by …" in privacy and terms (EDITING.md explains).
- Legal drafts (7 languages, dated 12 November 2026): privacy (profile fields, picture and cover pipeline and deletion,
  moderator access and what moderators see, appeals contact, retention, export and deletion), terms (pictures, cleared
  fields), cookies (language cookie). `TERMS_VERSION` not bumped (site not public yet; DEPLOY_NOTES says when to bump).
- Docs: internal project notes (structure, data model, reserved names, language cookie), EDITING.md, DEPLOY_NOTES (uploads, outbound
  hosts, deletion, backups and restore), DATA_INVENTORY (language cookie, cooldown keys). DESIGN.md: no UI change here.
- 858 tests, `check --deploy` clean with production settings.

## Decisions taken without answers (plan section 6, change if needed)
- `is_suspended` kept as it is (admin-level; suspended owners also cannot delete or unpublish projects).
- Publicly, a ban hides the person like a suspension: profile and projects 404, left out of every list and badge.
- A ban signs the person out; export or deletion during a ban go through the contact email (shown on the ban page).
- Skills reuse the shared `Tag` words (plan question 3). Explore: decided in stage 4.
- "About" on a profile has its own translation context ("Про себе"), separate from the site's About page.
- System account is excluded from the dashboard user counts.

## Open questions
- Plan section 6, questions 1-10: still open.
- Plan question 8 changed: banned users cannot export or delete in the app (they are signed out); OK?
- Reports on build-log entries can lead to removing the whole project, mute or ban; there is no "remove one entry"
  action yet (not in the brief).
