<p align="center"><img src="assets/icon-512.png" width="96" alt="Finalarr"></p>

# Finalarr

[![CI](https://github.com/Abrechen2/Finalarr/actions/workflows/ci.yml/badge.svg)](https://github.com/Abrechen2/Finalarr/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Abrechen2/Finalarr?label=release)](https://github.com/Abrechen2/Finalarr/releases)
[![Image](https://img.shields.io/badge/image-ghcr.io-2496ed)](https://github.com/Abrechen2/Finalarr/pkgs/container/finalarr)
[![Licence](https://img.shields.io/badge/licence-GPL--3.0-blue)](LICENSE)

**Season-finale and season-complete notifier for Sonarr.** Finalarr tells you — once —
when a series or anime you follow has new episodes on disk, when its season finale has
landed and when the season is complete. It also tells you what you are still waiting for:
renewals, announced sequels, postponed episodes and the next air date.

> **Status:** 1.0, stable. It runs daily against a real library with Sonarr, Emby and
> Jellyfin. Plex is implemented but not yet tested against a real server — reports are
> welcome. Versions follow [SemVer](https://semver.org/): settings, environment variables
> and data carry over to every 1.x release, and upgrades from 0.4 on migrate automatically.

## What it does

- **Knows how long a season is.** Expected episode count from Sonarr, cross-checked with
  AniList for anime (split cours included). When the two disagree it says so instead of
  guessing; one click picks either number.
- **Reports each thing once:** new episodes on disk (as ranges, one message per
  batch), the season finale, a finished split-cour part, a complete season, a season or
  sequel announced before Sonarr knows it, and an episode whose air date was postponed.
  Nothing is reported for what was already on disk when you started following.
- **Shows what you are waiting for** on every series page: one sentence ("Season 3 is
  announced; the date is still open"), the next episode with a countdown, where to watch
  it, the trailer (loaded only on click) and season/episode news without merchandise.
- **Follows what you watch**: connect Emby, Jellyfin, Plex or [Trakt](docs/TRAKT.md), pick whose viewing counts, and
  Finalarr follows the series you actually watch — and shows who watched which episode and
  what is still unwatched. The *Watched* tab adds stats and a list of what you are behind
  on; *Watched it all* marks a whole series in one click.
- **Follows new series by default**, without a flood: nothing already on disk is reported.
- **Can write back, if you switch it on** (both off by default): monitor a new season of a
  followed series in Sonarr when Sonarr no longer monitors it, and send your watched marks
  to Emby and Jellyfin.
- **Calendar** in the app and as a subscribable iCal feed — finales only, premieres and
  finales, or every episode.
- **Channels:** Telegram, Discord, Pushover, a webhook or any
  [Apprise](https://github.com/caronc/apprise) URL; German or English messages, event
  filter and quiet hours per channel.
- One Docker container, SQLite, web UI in English and German, dark and light theme.

**Not for you** if you want a downloader, movie support (Radarr) or Sonarr v3.

## Install

Finalarr needs two keys. Generate them once and keep them:

```sh
openssl rand -hex 32                          # FINALARR_API_KEY (also your login)
openssl rand -base64 32 | tr '+/' '-_'        # FINALARR_SECRET_KEY (encrypts stored secrets)
```

### Docker Compose

```yaml
services:
  finalarr:
    image: ghcr.io/abrechen2/finalarr:latest   # or a release tag such as 1.0.0
    container_name: finalarr
    restart: unless-stopped
    ports:
      - "5790:5790"
    environment:
      - FINALARR_API_KEY=change-me
      - FINALARR_SECRET_KEY=change-me
      - PUID=1000
      - PGID=1000
      - TZ=Europe/Berlin
      # - FINALARR_AUTH=local   # no login from your home network
    volumes:
      - ./finalarr:/config
    stop_grace_period: 90s
```

```sh
docker compose up -d   # then open http://<host>:5790 and follow the setup
```

### Unraid

Search for **Finalarr** in Community Applications, or use the template in
[`unraid/my-finalarr.xml`](unraid/my-finalarr.xml).

Keep it inside your home network: don't forward port 5790; for remote access use a VPN or
a reverse proxy with HTTPS (see [docs/DEPLOY.md](docs/DEPLOY.md)).

### Setup

The setup page walks you through it: add your Sonarr (URL and API key), paste the
webhook URL Finalarr shows into *Sonarr → Settings → Connect → Webhook*, unfollow what does
not interest you (Finalarr follows every series by default) and add a notification channel. All other options, optional keys (TMDB, Trakt,
AnimeSchedule.net), backups, updates and reverse-proxy notes: [docs/DEPLOY.md](docs/DEPLOY.md).

## Privacy

Finalarr runs on your server and reports to nobody: no telemetry, no account, no update
check. abrechen2 receives nothing from it. What it contacts, and what it sends:

| Who | What Finalarr sends | When |
|---|---|---|
| Your Sonarr | API requests with your key | always; **writes** only with *Monitor new seasons* (off by default) |
| Trakt account | OAuth credentials, authorized profile, watched shows and show watchlist | optional read-only sync, separate from the metadata API key |
| Your Emby / Jellyfin / Plex | requests with your token | only if you connect one; **writes** watched marks to Emby/Jellyfin only with *Write back* (off by default) |
| Your notification channels | the messages | only the channels you add |
| AniList, Fribb's anime-lists (GitHub), MyAnimeList via Jikan, TVmaze | TVDB/AniList ids, series titles | on by default; each can be switched off |
| LiveChart.me, Anime News Network, Anime2You, Crunchyroll | nothing but the request for their public news feed | on by default; each can be switched off |
| Google News | the series title, for the news box | **off by default** |
| TMDB, Trakt, AnimeSchedule.net | ids and titles | only if you add their key |
| YouTube (youtube-nocookie.com) | the video id; your browser loads it | only when you click a trailer |

Series posters and backgrounds come from your Sonarr through Finalarr, so your browser only
talks to Finalarr. Your Sonarr address, keys and library are never sent to any of the
public sources. Every source can be switched off under *Settings → Data sources*, which also
links each one's terms.

## Development

```sh
cd backend && python3.12 -m venv .venv && . .venv/bin/activate \
  && pip install -r requirements.txt && pip install -e '.[dev]' && pytest
cd frontend && npm ci && npm test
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
