<p align="center"><img src="assets/icon-512.png" width="80" alt=""></p>
<h1 align="center">Finalarr</h1>
<p align="center"><strong>Know when the whole season is ready to watch.</strong></p>
<p align="center">
  <a href="#install">Install</a> · <a href="https://www.abrechen2.de/en/finalarr/">Website</a> · <a href="https://www.abrechen2.de/en/finalarr/wiki/">Wiki</a> · <a href="CHANGELOG.md">Changelog</a>
</p>

[![CI](https://github.com/Abrechen2/Finalarr/actions/workflows/ci.yml/badge.svg)](https://github.com/Abrechen2/Finalarr/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Abrechen2/Finalarr?label=release)](https://github.com/Abrechen2/Finalarr/releases)
[![Licence](https://img.shields.io/badge/licence-GPL--3.0-blue)](LICENSE)

The finale just aired, but one episode is still missing. You find out halfway through
your weekend marathon. **Finalarr watches your Sonarr library and tells you once, when
every episode is there.** For TV series and anime, self-hosted, in English and German.

![Overview with the next episodes, complete seasons, a missing episode and the week's finales](assets/screenshots/dashboard.png)

<p align="center">
  <img src="assets/screenshots/series.png" width="31%" alt="Series page with the next episode, a gap and the finale date">
  <img src="assets/screenshots/library.png" width="31%" alt="Library check with a duplicate, an unknown episode and a folder without a series">
  <img src="assets/screenshots/watchlist.png" width="31%" alt="Trakt watchlist grouped by availability in Sonarr">
</p>

<p align="center"><sub>Screenshots use a fictional library you can <a href="docs/BETA.md">explore locally</a>.</sub></p>

## Features

- **One message per season** — when a season is complete, when the finale lands or for each
  new batch of episodes. Discord, Telegram, Pushover or any Apprise channel, with quiet
  hours or as one hourly or daily digest.
- **Gaps and dates at a glance** — see which episode is missing, what airs next and when the
  next season starts. Calendar with an optional iCal feed.
- **Episode counts you can trust** — compares Sonarr with AniList and other sources, split-cour
  anime included. When they disagree, you decide.
- **Watch progress** — reads history from Emby, Jellyfin, Plex or
  [Trakt](docs/TRAKT.md) and shows what to continue and how much is left. Optional
  spoiler protection.
- **Library check** — looks every night for duplicate, unknown and untracked files and for
  folders without a series. It only reports; nothing is moved, renamed or deleted.

Finalarr only reads from Sonarr and your media servers. Two switches, both off by default,
change that: monitoring and searching new seasons in Sonarr, and writing watched marks back
to Emby or Jellyfin.

<details>
<summary>More details</summary>

![Viewing activity by week with filters for series in progress](assets/screenshots/progress.png)

- Connect several Sonarr instances and pick series by tag.
- Turn on **Settings → Rules → Wait for Emby** to delay alerts for new imports until a
  selected user on an enabled Emby server can see the episode. Finalarr matches the
  series by TVDB ID and checks season and episode numbers. If Emby is unreachable
  or no match exists, the next sync checks again. Sonarr still supplies the file list.
  This is off by default and does not change the silent first sync.
- Files you already had when you started following a show stay quiet.
- Open a series to see the remaining viewing time, a timeline of air dates, imports and
  watched days, and related shows from your library.
- Choose a viewer or see the household together. Hide shows you have put on hold.
- A Trakt watchlist entry never starts a download or follows a show by itself.
- Light and dark theme.

</details>

## Install

You need Docker on amd64 or arm64 and Sonarr v4. On Unraid, install Finalarr from
Community Applications.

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

Keep port 5790 inside your home network. Backups, updates, HTTPS and remote access are
covered in the [deployment guide](docs/DEPLOY.md).

### Update

Back up first and keep both keys. New versions migrate the database on first start.

```sh
docker compose exec finalarr python -m finalarr.backup
docker compose pull finalarr && docker compose up -d finalarr
```

## Privacy

No telemetry and no update checks. Everyone with access to Finalarr can see the imported
viewing history.

<details>
<summary>Which services does Finalarr contact?</summary>

| Who | What Finalarr sends | When |
|---|---|---|
| Your Sonarr | API requests with your key | always; **writes** only with *Monitor new seasons* (off by default): monitors the season and starts a search |
| Trakt account | app credentials and device code for sign-in, access token for profile, watch history and watchlist requests | only if you connect an account; read-only, separate from the metadata key |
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

## Links

[Website](https://www.abrechen2.de/en/finalarr/) · [Wiki](https://www.abrechen2.de/en/finalarr/wiki/) · [Privacy (EN)](https://www.abrechen2.de/en/finalarr/privacy/) · [Privacy (DE)](https://www.abrechen2.de/finalarr/datenschutz/) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Report an issue](https://github.com/Abrechen2/Finalarr/issues/new/choose)

## Licence

[GPL-3.0](LICENSE). Third-party notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
This product uses the TMDB API but is not endorsed or certified by TMDB.

<a href="https://www.abrechen2.de/en/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/abrechen2-wordmark-dark.svg">
    <img src="assets/abrechen2-wordmark-light.svg" width="140" alt="abrechen2">
  </picture>
</a>

A project by [abrechen2](https://www.abrechen2.de/en/).
