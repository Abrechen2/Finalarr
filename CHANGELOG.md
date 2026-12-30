# Changelog

All notable changes to Finalarr are documented here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow SemVer.

## [Unreleased]

### Added

- **Wait for Emby** in Settings → Rules. Optionally wait for Emby to index new episodes
  before reporting them or marking the season complete.
- `batch_complete` event: a season that never settles on "complete" (the episode count is
  disputed) but whose listed episodes are all on disk and aired is reported once after a
  week without new files. Seasons that did not grow since Finalarr started watching them stay
  silent. Migration 0022.
- Radarr collections: connect a Radarr (read-only, Settings → Sonarr) and Finalarr reports a
  `collection_complete` event when every monitored movie of a TMDB collection is released and
  on disk. Collections that are already complete when first seen stay silent; a new movie added
  later makes the collection news again. Migration 0023.

## [1.2.1] – 2026-12-27

**Times are shown in your time zone.** No migration; you can update directly from 1.2.0.

### Fixed

- Air times on the series page and the times of the last sync, report and library check
  are shown in your time zone. They were off by your distance to UTC, one hour early in
  Germany in winter and two in summer.

## [1.2.0] – 2026-12-27

**Finalarr checks your library, collects its messages and connects to Trakt again.**

**Before upgrading**, back up your database and secret key. The first start applies
migrations 0019 and 0020. If you could not connect Trakt in 1.1.0, follow the updated
[Trakt guide](https://github.com/Abrechen2/Finalarr/blob/v1.2.0/docs/TRAKT.md).

### Added

- Collect a channel's reports into one hourly or daily message, grouped by type with
  complete seasons first. New episodes of a season share a line, and a complete
  season replaces its episode and finale lines. Set it per channel under
  Settings → Channels; existing channels keep sending at once. Schema 0019.
- **Library**, a new page that shows where Sonarr, the files and the series do not match:
  files for episodes Sonarr does not know, duplicates, untracked files, folders without
  a series, and series whose files have the wrong length or name another show. Aired,
  missing episodes that Sonarr does not monitor are listed apart as hints. The check runs
  every night and on request, reads through Sonarr (no access to your media needed) and
  changes nothing. Findings can be ignored. Schema 0020.
- New report type "Library: new findings". Channels with a selection of report types
  leave it out until you tick it; channels that receive every type include it.

### Fixed

- Line breaks in Discord messages and other plain-text services are kept.
- Connecting Trakt works again. Trakt no longer issues a client secret for new
  applications, so the field is optional. Watched episodes are requested the way
  Trakt expects since July 2026 and read page by page; before, every import stopped
  with "Incomplete Trakt history". The form now says what to enter on Trakt, and a
  declined or expired code or a wrong client ID is named as such.

## [1.1.0] – 2026-12-23

**Finalarr now shows which complete seasons you have yet to watch.** Connect
[Trakt](https://github.com/Abrechen2/Finalarr/blob/v1.1.0/docs/TRAKT.md) to bring
in watched episodes from Kodi and see which watchlisted shows are in Sonarr.

**Before upgrading**, back up your database and secret key. The first start
applies migrations 0017 and 0018. Trakt is optional and read-only.

### Series details

- Jump to the next playable episode, missing file or upcoming finale. See what
  is on disk and how much you have watched with separate progress bars.
- Estimate remaining time from regular episodes and the typical series runtime.
  Specials are excluded. Without viewing data the estimate covers the entire series.
- Flag gaps of 21 days or longer between consecutive air dates. For anime,
  gaps of 42 days or longer suggest a possible split cour. These hints never
  change episode counts or notification rules.
- Browse a timeline by season and event type. Schema 0018 adds the import date
  of the current file when Sonarr provides it. Older availability reports
  and the last known watched day are labelled separately.
- Rate shows locally in the browser and discover up to four series from your
  own library ranked by shared genres.

### Settings

- Grouped settings navigation with keyboard search, mobile section picker and
  light and dark theme previews.

### Viewing and tracking

- Read-only Trakt profiles for Kodi and other Trakt users, with device sign-in,
  import preview, token refresh, optional automatic following and a show watchlist.
- Complete unwatched seasons, gaps and upcoming premieres on the dashboard.
- Saved filters, compact rows, links to known media libraries, a next-finale
  shortcut and separate searches for viewing progress and the watchlist.
- Hide and restore individual shows in the browser. Hide unwatched episode
  titles and summaries and reveal individual episodes on demand.

### Changed

- Mobile navigation, settings, events and series headers fit narrow screens.
  The selected viewer, settings section and calendar month survive navigation.
- Schema 0017 adds Trakt account support, per-source follow permission
  and caches for show watchlists and media links. Use a separate data directory
  for the [preview](https://github.com/Abrechen2/Finalarr/blob/v1.1.0/docs/BETA.md).

### Security
- Build tooling updated to close Dependabot alerts in the frontend toolchain
  (`cross-spawn`, `minimatch`). Neither ships in the image; the running app was not affected.

### Dependencies
- Updated React Router 8, ESLint 10, Vite 8.4 and the rest of the frontend group,
  Python `markdown` 3.11.4, `cryptography` 51, Apprise 2.4, SQLAlchemy 2.1.10 and the other pinned
  libraries, cosign installer 4.1.4. No change in behaviour.

## [1.0.1] – 2026-12-03

### Added
- **Specials switch** (Rules): *Show specials (season 0) at all*. Off hides season 0 from
  the series list and page, the calendar and messages; nothing is deleted.
- **Episode details**: every season has a closed *Episode details* list with title,
  status, air date, runtime and description per episode. The text comes in the
  interface language where a source has it, in this order: TMDB (asked in your language;
  needs your TMDB key), the text your Emby/Jellyfin holds (its NFO files), then Sonarr's
  English text. An episode that only has an English text says so.
- **Next finale in *Keep watching***: the first line of a card says when the next season
  finale is: ready on disk, in 14 days, aired but not in the library yet, or date open.

- **Choose the episode count's source**: every source card has *Use this number*, and the
  one you picked can be taken back. When Finalarr does not know the count, that is how you
  tell it which source to believe. A new rule, *Believe Sonarr's episode count*
  (Rules, off by default), makes Sonarr's list the answer everywhere: AniList, TVmaze,
  TMDB and Trakt counts no longer dispute it. A number you set yourself always wins.

### Changed
- **Where the episode count comes from, redone**: a plain decision ("Finalarr goes with 24
  episodes. Based on AniList."), then one card per source with its number, a few facts and
  a *View on AniList / TVmaze / TMDB* button; the source Finalarr uses is marked. Sonarr
  shows what it lists and says why Finalarr counts fewer (unmonitored episodes). AniList
  entries show format, status and start date. It stays closed until you open it.
- **Season controls, rearranged.** The episode count in a season's header is a button:
  it opens where the count comes from, setting it by hand and *Check now* (open by itself
  when the count is unclear); the ⋯ menu is gone. *Whole season watched / unwatched* sit
  above the episode grid, and clicking an episode opens a small menu right at it (Escape
  or a click elsewhere closes it).

### Fixed
- *Watched it all* marked aired episodes that were not on disk (Sonarr often has
  placeholder dates for a coming season). It now counts up to the last episode on disk;
  only a series with nothing on disk (watched elsewhere) counts what has aired.
- Marking an episode as not watched inside a *Watched it all* mark had no visible effect;
  the mark now ends before that episode.
- Taking back a watched mark reported "not in its library" for episodes the media server
  does not have; there is nothing to take back there.

## [1.0.0] – 2026-12-01

The first stable release, with a stability promise: settings, environment variables and
data carry over to every 1.x release; a change that needs you to act comes only with 2.0.

### Added
- **Watched it all**: mark a series as watched in full, followed or not, on its page.
  It counts for every user and up to the last episode that has aired or is on disk;
  episodes that arrive later make it open again. The episode grid shows the marked
  episodes with the watched check, and the Watched tab lists the series as finished.
- **Follow new series automatically** (Rules, on by default): every series new to
  Finalarr is followed. The silent baseline keeps what is already on disk quiet, so even
  the first sync of a large library sends nothing.
- **Write watched marks back to Emby and Jellyfin** (Media servers, off by default): a
  per-episode correction goes to that person's server, *Watched it all* marks every
  episode the server has up to the mark for each selected user. Taking a mark back
  writes nothing; Plex is not written to. Problems are shown where you clicked. Tested
  against Jellyfin 12.4 (`e2e/jellyfin/run.sh`).
- **Monitor new seasons in Sonarr** (Rules, off by default — the first time Finalarr
  writes to Sonarr): when Sonarr lists a new season of a followed series that it does not
  monitor, Finalarr monitors the series and that season (older seasons stay as they
  are) and starts a season search if episodes already aired. Each change, or a refusal,
  comes as a "Monitored in Sonarr" message.

### Fixed
- The news box of a series could show news about another show: a Japanese AniList title
  such as "にごリリ 2" lost its letters when normalized and was left as "2", which matched
  any headline with that number ("Tune In to the Midnight Heart season 2" on 2.5
  Dimensional Seduction).

- The series filters *behind* / *caught up* and the dashboard's *continue watching*
  compared each series with the furthest episode watched in *any* series, so a series
  could be missing from *behind*. Each series now uses its own.

- Opening a series could fail one of its boxes (episode-count details, extras) with an
  error: two requests that both missed the cache wrote the same key, and the second one
  hit the unique constraint. Cache writes are a single upsert now.

### Changed
- **Posters and backgrounds come from your Sonarr through Finalarr.** The browser used to
  load them from TVDB's image servers on every page; now it only talks to Finalarr, which
  takes Sonarr's resized copies and keeps them for a week (an older copy is served while
  Sonarr is away).
- **Google News is off by default** for new installations: it receives the series title
  for the news box. Installations already in use keep their setting; switch it under
  *Settings → Data sources*.
- README: a privacy table of every service Finalarr contacts, what it sends and whether it
  is on by default.
- **Series cards, reworked**: the title stays on one line (shortened, full name on hover),
  and two chips say what comes next — airing 7/12, season 4 from a date, announced,
  complete, ended — and how far it was watched: watched it all (gold), unwatched count,
  caught up. One slim bar for the current season; on phones the follow button is just
  the bell.
- *Back to series* returns to the list as you left it: same filters, same scroll position
  and loaded pages. A series page opens at the top.
- *Follow all* also follows series Sonarr no longer monitors, since a new season can still
  be announced for them.
- The Unraid template is marked stable instead of beta; the README marks Plex as not yet
  tested against a real server.

## [0.5.0] – 2026-11-25

### Added
- **Watched tab**: for everyone or one person, episodes and hours watched, this week and
  month, a chart of episodes per week, and every started series with what is still
  missing: behind, untouched for over 30 days, caught up, finished, or not followed. Each
  row names the next unwatched episode; filters and sorting by last watched, most
  unwatched or title.
- **Episode counts for live action** from TVmaze, TMDB and Trakt (Forgejo #22): when they
  know more episodes than Sonarr lists, the season waits for them instead of being
  reported complete, as AniList already did for anime.
- Before a new version migrates the database, it is copied to
  `backups/finalarr-before-<revision>-<time>.db` (the newest five are kept).
- The system tab shows when each background job last ran, the error of a failed run, and
  flags a job without a good run for two intervals.
- A page that crashes shows a message instead of a blank app; unknown addresses get a
  not-found page.
- `e2e/jellyfin/run.sh`: acceptance test against a real Jellyfin in a throwaway container.

### Fixed
- **Jellyfin 12 connections failed** with "rejected the token": it accepts the key only in
  the `Authorization` header now. Older Jellyfin versions take it as well; Emby is
  unchanged.
- **Database upgrades could delete rows**: rebuilding a table during a migration cascaded
  into its children (the 0.4.0 upgrade re-created all seasons and episodes, and unlinked
  some events from their season). Foreign keys are off while migrations run and checked
  afterwards; a test upgrades a populated first-version database to the current one.
- A series missing from a single Sonarr answer was deleted with its follow state,
  overrides and watch history. It now goes only when two full syncs in a row miss it, and
  an empty list removes nothing.
- A Sonarr key or media-server token the current `FINALARR_SECRET_KEY` cannot decrypt is
  shown as that connection's error instead of stopping the sync.
- Selecting a second media-server user while a sync ran left them at zero episodes for up
  to 30 minutes; the sync now runs again right away. The same race could delay a Sonarr
  webhook by a few seconds, and made a scheduler test fail now and then (Forgejo #26).
- Failed actions on Sonarr instances and media servers (disable, sync, rotate, delete)
  are shown. Removing a media server, which deletes its watch history, asks first.
- The page language is set from the first render (screen readers), not only after a
  language switch.

### Changed
- The interface uses the full window width: series in two columns from 1400 px, the
  series page puts news beside the details.
- On phones, About moved from the bottom bar into the header to make room for Watched.
- Python libraries are pinned with hashes, so a release candidate and its final build
  ship the same versions; the release workflow also start-tests the pushed image digest.
- Docs: restore checklist, the delivery guarantee (at most a rare duplicate after a crash
  between sending and recording), English menu names.

## [0.4.1] – 2026-11-23

### Fixed
- **Memory:** the container was killed for exceeding its memory limit every one or two
  days. Python freed its objects, but glibc kept the freed memory and the many
  short-lived objects of each sync fragmented its heap; the weekly refresh of Fribb's
  anime list then added a 79 MB peak on top. Background jobs now hand free memory back
  to the system, the image limits glibc to two arenas, and the Fribb list is parsed once
  and stored with bulk inserts (peak 32 MB). Measured on a 700-series library: flat at
  ~124 MB instead of growing past 250 MB. A job that grows the process by 30 MB or more
  is now logged. The Compose example allows 384 MB.
- **Quiet hours** ended an hour late in winter (two in summer): the end of the window was
  stored in local time, and SQLite drops the offset, so it was read back as UTC.
- gunicorn 27 logged "Permission denied" on every start for its control socket, which
  Finalarr does not use; it is switched off.

### Changed
- Frontend builds with Vite 8 (Rolldown) and @vitejs/plugin-react 6; libraries ship as a
  separate chunk that stays cached across Finalarr updates.
- Dependencies: Apprise 2, icalendar 7, gunicorn 27, current ESLint plugins.

## [0.4.0] – 2026-11-15

The first release. Finalarr learns what you actually watch, and it includes everything
listed under 0.3.0 below, which was never released on its own.

### Added
- **Emby, Jellyfin and Plex**: connect one or more media servers (connection test, token
  stored encrypted) and pick whose viewing counts — family members and Plex Home managed
  users included. Finalarr reads which episodes they watched every 30 minutes and matches
  the series to Sonarr by TVDB id.
- **Follow automatically**: a series someone watched at least 2 episodes of within 30 days
  is followed on its own (both numbers adjustable, can be switched off). Each series has a
  follow mode: automatic, always (followed by hand) or never; what you followed before
  stays followed. Finalarr never unfollows on its own.
- **Watched state in the UI**: who watched how much of a series and when, which episodes
  in the grid are watched and by whom, how many episodes on disk are still unwatched and
  which one is next; list filters for started, behind and caught-up series and by follow
  mode; a "Weiterschauen" list on the dashboard. Without a media server none of this shows.

### Security
- Changing the address of a Sonarr instance or media server now needs the key again, so
  a stored key can never be sent to a new host.

### Privacy
- Stored per selected user: which episodes were watched and on which day. No viewing
  history, playback positions, devices or IP addresses; deselecting a user deletes their
  data.

## [0.3.0] – not released separately, part of 0.4.0

The first version that does the whole job: it watches Sonarr, knows how many episodes a
season will have, and tells you once — when new episodes are on disk, when the finale has
landed and when a season is complete.

### Added
- **Sonarr**: connect one or more instances (connection test, encrypted API key), webhook
  URL to paste into Sonarr (optional Basic auth, IP allowlist), sync every 30 minutes and
  right after each webhook. The webhook only triggers a sync; nothing in its body is trusted.
- **Series**: follow series one by one or all monitored ones at once; search and filter;
  per series you decide whether specials count and whether unmonitored episodes are ignored.
- **Season logic**: expected episode count from Sonarr, cross-checked with AniList for anime
  (split cours included). When the two disagree the season shows "Folgenzahl unklar" and
  waits; one click takes either number. Seasons Sonarr does not list yet are announced from
  AniList. "Jetzt prüfen" shows what Finalarr would report right now without sending anything.
- **Reports**: "verfügbar" (as episode ranges, one message per batch), "Finale", "Teil
  komplett" for split cours, "Staffel komplett" and "angekündigt" — each at most once, never
  for what was already on disk when you started following.
- **Channels**: Telegram, Discord, Pushover, generic webhook or any Apprise URL; message
  language, event filter and quiet hours per channel; test message; failed sends are
  retried twice and then shown with the reason; resend from the event log.
- **UI** in English and German (follows the browser, switchable): overview, series, events,
  settings, setup wizard, dark and light theme, with Finalarr's own look — a tally mark,
  dusk rose for what is running and gold for what is finished (docs/DESIGN.md).
- **Sequels announced early**: when AniList lists a sequel of a season you follow that has
  not started yet (e.g. a 2027 continuation), Finalarr reports it once as "Fortsetzung
  angekündigt", before TheTVDB or Sonarr know the season. Anime typed "Standard" in Sonarr
  now get AniList data too.
- **News on every series page**: Finalarr's own announcements and matched headlines,
  then the latest web headlines about the series — only season and episode news that name
  the series in the headline (no merchandise, films, manga, games, listicles or reviews) (Google News, in your UI language,
  cached for 6 hours; can be switched off in the rules).
- **Calendar**: a month view of what you are waiting for and a subscribable iCal feed
  (Google, Apple, Outlook). Choose season finales only, premieres and finales, or every
  episode; hide what is already on disk; show announced start dates; switch single series
  off. The feed address is secret, can be renewed and switched off.
- **More sources**: TVmaze (no key) and, with a free key each, TMDB and Trakt announce
  renewed TV seasons early; MyAnimeList (Jikan) backs up AniList for anime sequels;
  LiveChart.me and Anime News Network headlines that name a followed series arrive as
  "In den News" hints with a link. One message per season or sequel, whatever the source.
- **What you are waiting for**, on every series page in one sentence ("Staffel 3 ist
  angekündigt, der Termin ist noch offen", "2 ausgestrahlte Folgen fehlen noch", …), plus
  the next episode with a countdown and its exact time (Sonarr, AniList or TVmaze), the
  channel, "where to watch" links (AniList; per country from TMDB/JustWatch with a key), a
  trailer that loads from YouTube only after a click, and Sonarr's overview, network,
  runtime, genres and fanart. The dashboard counts down to the next episode too.
- **Postponed episodes**: when an upcoming episode's air date moves back by a day or more
  (or disappears), Finalarr reports "verschoben" with the old and new date and marks the
  episode in the grid and the calendar.
- **Typed news**: headlines are sorted into renewal, announcement, cancellation, delay,
  date and trailer, with the sentence that carries the news; Anime2You (DE) and Crunchyroll
  News (EN) join the news feeds.
- **English dub dates** from AnimeSchedule.net with an optional app token
  (`FINALARR_ANIMESCHEDULE_TOKEN`).
- `FINALARR_AUTH=local`: no login from your home network; the API key is still needed from
  anywhere else.
- **Data sources page** (*Einstellungen → Datenquellen*): every outside service Finalarr
  asks, what for and under which terms, each with an on/off switch. The About page credits
  the sources (TMDB logo and notice, TVmaze under CC BY-SA, JustWatch), and the series page
  links back to the source of each piece of data.
- **Setup shows that it works**: the first sync with Sonarr and the first webhook call
  (Sonarr's "Test" button) are confirmed live.
- **Backups while running**: `docker exec finalarr python -m finalarr.backup`.
- **Open source** on GitHub: CI, release images on GHCR (amd64; arm64 too for final
  releases; published only after CI and a start test, with SBOM, provenance and a cosign
  signature), Unraid Community Applications template, issue templates, private security
  reporting, licence notices in the image (`/licenses/INDEX.txt`).
- Runs as one Docker container (non-root, PUID/PGID, healthcheck, data in `/config`);
  refuses to start without `FINALARR_API_KEY` and `FINALARR_SECRET_KEY`.

### Security
- `FINALARR_AUTH=local` no longer trusts forwarded requests unless
  `FINALARR_TRUSTED_PROXIES` is set; behind an unconfigured proxy every visitor looked local.
- Logs strip bot tokens, webhook secrets, passwords and token parameters from HTTP(S)
  URLs that Apprise prints.

