<p align="center"><img src="assets/icon-512.png" width="80" alt=""></p>
<h1 align="center">Finalarr</h1>
<p align="center"><strong>Know when the whole season is ready to watch.</strong></p>
<p align="center">
  <a href="#install">Install</a> · <a href="#upgrade">Upgrade</a> · <a href="docs/TRAKT.md">Connect Trakt</a> · <a href="docs/DEPLOY.md">Deployment guide</a> · <a href="CHANGELOG.md">Changelog</a>
</p>

[![CI](https://github.com/Abrechen2/Finalarr/actions/workflows/ci.yml/badge.svg)](https://github.com/Abrechen2/Finalarr/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Abrechen2/Finalarr?label=release)](https://github.com/Abrechen2/Finalarr/releases)
[![Image](https://img.shields.io/badge/image-ghcr.io-2496ed)](https://github.com/Abrechen2/Finalarr/pkgs/container/finalarr)
[![Licence](https://img.shields.io/badge/licence-GPL--3.0-blue)](LICENSE)

The finale just aired. Episode 9 is still missing. You find out halfway through your weekend marathon.

**Finalarr checks your Sonarr library and tells you when every episode is there.**
Get one notification when a season is complete, see which files are missing, or follow
each new episode as it arrives. Works with TV series and anime.

![Finalarr showing the next episode, two complete seasons, one missing episode and the week's finales](assets/screenshots/dashboard.png)

**New in [1.2.0](CHANGELOG.md)** · A nightly library check for duplicates and mismatched
files, one collected message per hour or day, and a working [Trakt connection](docs/TRAKT.md).
Screenshots use a [fictional library you can explore locally](docs/BETA.md).

## What can I watch tonight?

| In your library | What Finalarr tells you |
| --- | --- |
| The finale landed, but one episode is missing | Open the season to find the gap. The complete-season alert waits. |
| All 12 episodes are on disk | Get a single alert in Discord, Telegram, Pushover or another Apprise channel. |
| You stopped at episode 4 | See episode 5 in **Continue watching**. If it is missing, Finalarr flags the gap. |
| You follow a split-cour anime | Compare Sonarr and AniList episode counts and decide which one to use. |
| The next season has a date | See it on the calendar or subscribe to the iCal feed. |

<p align="center">
  <img src="assets/screenshots/library.png" width="31%" alt="Mobile library with filters and episode counts">
  <img src="assets/screenshots/series.png" width="31%" alt="Series page with the next episode and viewer progress">
  <img src="assets/screenshots/watchlist.png" width="31%" alt="Trakt watchlist grouped by availability in Sonarr">
</p>

### How much is left?

Open a series to see how much viewing time remains across its seasons and how many
episodes are available right now. Jump from a gap to the exact episode. The timeline
separates air dates, file imports and watched days. Give the series a private browser
rating and find other shows in your library that share its genres.

### Start with Sonarr. Add watch history when you want it.

**Sonarr v4 is enough** for completion alerts. Finalarr reads your library, groups
new episodes into one message per batch and skips files you already had when you
started following a show. You can connect multiple Sonarr instances, pick series
by tag, set quiet hours and collect reports into one hourly or daily message.
Finalarr never requests downloads.

**The library check** compares Sonarr with the files on disk every night: unknown or
duplicate episodes, folders without a series, files that look like another show. It reads
through Sonarr and only reports; nothing is moved, renamed or deleted.

**Emby, Jellyfin, Plex or [Trakt](docs/TRAKT.md)** add viewing history. If Kodi
already reports to Trakt, connect that account to Finalarr. Review the matches
before importing. A watchlist entry never starts a download or follows a show by itself.

<details>
<summary><strong>See viewing history and spoiler controls</strong></summary>

![Viewing activity by week with filters for series in progress](assets/screenshots/progress.png)

Choose a viewer or see the household together. Search progress and watchlist
separately. Hide a show you have put on hold and restore it from **Hidden** later.
Your history and notifications stay the same.

Enable spoiler protection in **Settings → Appearance** to hide unseen episode titles
and descriptions. Reveal one episode at a time. The episode grid uses the combined
history of selected viewers, so an episode watched by someone else can be visible.

</details>

## Install

Use Docker Compose on amd64 or arm64, or install the [Unraid template](unraid/my-finalarr.xml).
The interface supports English and German, light and dark themes. Finalarr stores
its database in SQLite and needs no separate database service.

**1. Generate two keys** in a new directory. Keep both keys with your backups.
The API key is your login. The secret key unlocks saved credentials.

```sh
umask 077
echo "FINALARR_API_KEY=$(openssl rand -hex 32)" > .env
echo "FINALARR_SECRET_KEY=$(openssl rand -base64 32 | tr '+/' '-_')" >> .env
```

**2. Save this as `compose.yaml`** next to `.env` and run `docker compose up -d`.

```yaml
services:
  finalarr:
    image: ghcr.io/abrechen2/finalarr:latest
    restart: unless-stopped
    ports:
      - "5790:5790"
    env_file: .env
    environment:
      TZ: Europe/Berlin
    volumes:
      - ./finalarr:/config
    stop_grace_period: 90s
```

**3. Open `http://<your-server>:5790`** and sign in with `FINALARR_API_KEY` from `.env`.
Add your Sonarr URL and API key. In Sonarr, open **Settings → Connect → Webhook**
and paste the URL Finalarr displays. Choose which series to follow, then send a test
notification to your preferred channel.

Keep port 5790 private. For backups, HTTPS, remote access and optional metadata
providers, see the [deployment guide](docs/DEPLOY.md).

## Upgrade

Back up your database and keep your original `FINALARR_SECRET_KEY` safe.
Version 1.2.0 and later migrate the database on first start. If you pin image versions,
set the tag to `ghcr.io/abrechen2/finalarr:1.2.1` in your Compose file.

```sh
docker compose exec finalarr python -m finalarr.backup
docker compose pull finalarr
docker compose up -d --no-deps finalarr
```

Check `http://<your-server>:5790/health` after startup. The first Sonarr sync
fills in import dates where available. To roll back, restore your pre-upgrade
backup with the previous image. See the [deployment guide](docs/DEPLOY.md).

We especially welcome feedback on Trakt imports, alternate episode numbering
and Plex links. [Report an issue](https://github.com/Abrechen2/Finalarr/issues/new/choose)
with the version, server type and steps to reproduce it. Remove tokens, webhook
URLs and private viewing history before sharing logs.

## Privacy

Finalarr runs on your server with no telemetry or update checks. Everyone with
access to Finalarr can see the imported viewing history. Viewer filters are for
convenience and do not restrict access.

<details>
<summary>Which services does Finalarr contact?</summary>

| Who | What Finalarr sends | When |
|---|---|---|
| Your Sonarr | API requests with your key | always; **writes** only with *Monitor new seasons* (off by default) |
| Trakt account | App credentials and device code for sign-in, access token for profile, watch history and watchlist requests | Optional read-only sync. Separate from the metadata key. |
| Your Emby / Jellyfin / Plex | requests with your token | only if you connect one; **writes** watched marks to Emby/Jellyfin only with *Write back* (off by default) |
| Your notification channels | the messages | only the channels you add |
| AniList, Fribb's anime-lists (GitHub), MyAnimeList via Jikan, TVmaze | TVDB/AniList ids, series titles | on by default; each can be switched off |
| LiveChart.me, Anime News Network, Anime2You, Crunchyroll | nothing but the request for their public news feed | on by default; each can be switched off |
| Google News | the series title, for the news box | **off by default** |
| TMDB, Trakt, AnimeSchedule.net | ids and titles | only if you add their key |
| YouTube (youtube-nocookie.com) | the video id; your browser loads it | only when you click a trailer |

Finalarr fetches posters and backgrounds through Sonarr. Metadata sources may receive
series titles or identifiers as listed above. Manage these lookups under *Settings → Data sources*.

</details>

## Development

```sh
(cd backend && python3.12 -m venv .venv && . .venv/bin/activate \
  && pip install -r requirements.txt && pip install -e '.[dev]' && pytest)
(cd frontend && npm ci && npm test)
docker compose up --build   # http://localhost:5790
e2e/run.sh                  # end-to-end test with a demo Sonarr
e2e/jellyfin/run.sh         # acceptance test against a real Jellyfin (Docker)
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Design notes: [docs/DESIGN.md](docs/DESIGN.md).
Security issues: [SECURITY.md](SECURITY.md).

## Licence

GPL-3.0 — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
This product uses the TMDB API but is not endorsed or certified by TMDB.

---

A project by [`<abrechen2 />`](https://www.abrechen2.de/en/).
