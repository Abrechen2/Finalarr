"""Loopback-only UI preview using an ephemeral library and no background jobs.

From the repo root after building the frontend:
PYTHONPATH=backend backend/.venv/bin/python scripts/preview.py
"""

import json
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet
from finalarr.app import create_app
from finalarr.config import Settings
from finalarr.db import models as m
from flask import Response, request

# Fictional series, episode count, aired, present, watched, days to next, palette
SHOWS = [
    ("Northern Signal", 8, 7, 7, 4, 2, "#226386", "#f0ac50"),
    ("Paper Moons", 12, 12, 12, 0, 0, "#993860", "#ffcda3"),
    ("Thirty Below", 6, 6, 6, 0, 0, "#28468d", "#8ce3fb"),
    ("The Glass District", 10, 9, 8, 6, 4, "#855124", "#ffbe5e"),
    ("After the Rain", 8, 0, 0, 0, 3, "#314b47", "#94dfc8"),
    ("Meridian", 12, 5, 5, 5, 5, "#6435ae", "#ffae6c"),
    ("Lost Harbour", 8, 8, 8, 8, 0, "#1a6387", "#ff9c6a"),
    ("Studio Seven", 10, 8, 8, 2, 1, "#9d3440", "#efe596"),
]

# Library check: type, series (position in SHOWS), season, items, details
FINDINGS = [
    ("duplicate", 7, 1, ["Lost Harbour - S01E04 - Low Tide 720p.mkv"], {}),
    ("suspect_series", 6, None, ["Meridian"], {"minutes": 24, "expected": 48}),
    ("unknown_episode", 2, 1, ["Paper Moons - S01E13 - Encore.mkv"], {}),
    ("unknown_folder", None, None, ["Quiet Orbit (2021)"], {}),
    ("gap", 4, 1, ["S01E09"], {}),
]


def seed(app):
    now = datetime.now(UTC)
    enc = app.extensions["finalarr.secrets"].encrypt
    with app.extensions["finalarr.db"].session() as db:
        sonarr = m.SonarrInstance(
            name="Demo",
            url="http://127.0.0.1:1",
            api_key_enc=enc("demo"),
            webhook_token=secrets.token_hex(24),
            basic_pass_enc=enc("demo"),
            last_sync_at=now,
        )
        channel = m.Channel(
            name="Discord", kind="discord", apprise_url_enc=enc("json://127.0.0.1:1")
        )
        viewer = m.MediaUser(name="Alex", remote_id="demo", selected=True)
        trakt = m.MediaServer(
            name="Trakt · Alex",
            kind="trakt",
            url="https://api.trakt.tv",
            token_enc=enc("{}"),
            users=[viewer],
            last_sync_at=now,
            allow_follow=False,
            watchlist_json=json.dumps(
                [
                    {"title": SHOWS[i][0], "tvdb": i + 1, "trakt": 100 + i}
                    for i in [1, 2, 4]
                ]
                + [{"title": "Orbit Station", "tvdb": 1001, "trakt": None}]
            ),
        )
        db.add_all([sonarr, channel, trakt])
        db.flush()
        for idx, (title, count, aired, have, seen, days, *_) in enumerate(SHOWS, 1):
            show = m.Series(
                instance_id=sonarr.id,
                sonarr_id=idx,
                tvdb_id=idx,
                title=title,
                sort_title=title.lower(),
                title_slug=title.lower().replace(" ", "-"),
                poster_url="demo",
                year=2026,
                runtime=45,
                followed=True,
                status="ended" if count == aired else "continuing",
            )
            season = m.Season(
                number=1,
                expected_count=count,
                expected_source="sonarr",
                state="complete"
                if have == count
                else "airing"
                if aired
                else "scheduled",
            )
            show.seasons.append(season)
            db.add(show)
            db.flush()
            for n in range(1, count + 1):
                air = now + timedelta(days=days + 7 * (n - aired - 1))
                season.episodes.append(
                    m.Episode(
                        sonarr_episode_id=idx * 100 + n,
                        number=n,
                        title=[
                            "First Light",
                            "Echoes",
                            "Crossing",
                            "Zero Hour",
                            "Static",
                            "In Transit",
                            "The Return",
                            "Last Light",
                            "Frost",
                            "The Visitor",
                            "After Dark",
                            "Home",
                        ][n - 1],
                        air_date_utc=air,
                        has_file=n <= have,
                        finale_type="season" if n == count else None,
                    )
                )
                if n <= seen:
                    db.add(
                        m.WatchedEpisode(
                            user_id=viewer.id,
                            series_id=show.id,
                            season_number=1,
                            episode_number=n,
                            watched_on=(
                                now - timedelta(days=(seen - n) * idx + idx - 1)
                            ).date(),
                        )
                    )
            if idx in (1, 2, 4, 7):
                payload = {
                    "title": title,
                    "season": 1,
                    "expected": count,
                    "have": have,
                    "episodes": [have],
                }
                event = m.Event(
                    type="season_complete" if have == count else "episodes_available",
                    fingerprint=str(idx),
                    series_id=show.id,
                    season_id=season.id,
                    payload_json=json.dumps(payload),
                    created_at=now - timedelta(hours=idx * 3),
                )
                event.deliveries.append(
                    m.Delivery(channel_id=channel.id, status="sent", attempts=1)
                )
                db.add(event)
        db.flush()
        db.add(
            m.LibraryCheck(
                instance_id=sonarr.id, started_at=now, finished_at=now, checked=len(SHOWS)
            )
        )
        for kind, show_id, season_number, items, details in FINDINGS:
            db.add(
                m.LibraryFinding(
                    instance_id=sonarr.id,
                    type=kind,
                    series_id=show_id,
                    key=f"{kind}-{show_id}",
                    season=season_number,
                    items_json=json.dumps(items),
                    details_json=json.dumps(details),
                )
            )
        db.commit()


def poster(i):
    *_, bg, sun = SHOWS[i - 1]
    x = 26 + 13 * (i % 5)
    y = 28 + 10 * (i % 4)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 150">
    <defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="{bg}"/>
    <stop offset="1" stop-color="{sun}"/></linearGradient></defs>
    <rect width="100" height="150" fill="url(#sky)"/>
    <circle cx="{x}" cy="{y}" r="{14 + i * 2}" fill="{sun}"/>
    <path d="M0 94L{x} 56L100 99V150H0" fill="{bg}" opacity=".72"/>
    <path d="M0 117L{100 - x} 81L100 118V150H0" fill="{bg}"/>
    <path d="M0 99L100 {119 - i * 3}V150H0" fill="#14152a" opacity=".8"/>
    </svg>"""
    return Response(svg, mimetype="image/svg+xml")


def main():
    with TemporaryDirectory() as data:
        settings = Settings(
            api_key=secrets.token_hex(32),
            secret_key=Fernet.generate_key().decode(),
            auth="local",
            data=Path(data),
            trusted_proxies=0,
        )
        app = create_app(
            settings, Path(__file__).resolve().parents[1] / "frontend/dist"
        )
        seed(app)

        @app.before_request
        def demo():
            if request.host not in ("127.0.0.1:15792", "localhost:15792"):
                return "", 403
            if request.method != "GET":
                return {"error": {"code": "demo", "message": "Read-only preview"}}, 403
            if request.path.endswith("/poster") and request.view_args:
                i = request.view_args.get("series_id", 0)
                if i in range(1, len(SHOWS) + 1):
                    return poster(i)
            if request.path.endswith("/news"):
                return {"items": [], "web_enabled": False, "web_error": False}
            if request.path.endswith("/extras"):
                return {
                    "watch": [],
                    "errors": [],
                    "next_episode": None,
                    "trailer": None,
                    "channel": None,
                    "dub": None,
                }
            return None

        app.run(host="127.0.0.1", port=15792, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
