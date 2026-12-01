import os
import time

from finalarr.db import models as m
from finalarr.sources.sonarr import SonarrUnreachable


class FakeCovers:
    def __init__(self):
        self.calls = []
        self.down = False

    def media_cover(self, series_id, name):
        if self.down:
            raise SonarrUnreachable("Sonarr cannot be reached")
        self.calls.append((series_id, name))
        return b"\xff\xd8" + name.encode(), "image/jpeg"


def _series(app, poster=True):
    with app.extensions["finalarr.db"].session() as s:
        instance = m.SonarrInstance(name="H", url="http://s", api_key_enc="x", webhook_token="t")
        series = m.Series(
            instance=instance,
            sonarr_id=42,
            title="Slime",
            poster_url="https://artworks.thetvdb.com/p.jpg" if poster else None,
            fanart_url="https://artworks.thetvdb.com/f.jpg",
        )
        s.add(series)
        s.commit()
        return series.id


def test_posters_come_from_sonarr_through_finalarr_and_are_cached(api, app):
    covers = FakeCovers()
    app.extensions["finalarr.sonarr_client"] = lambda instance: covers
    sid = _series(app)
    first = api.get(f"/api/v1/series/{sid}/poster")
    assert first.status_code == 200 and first.mimetype == "image/jpeg"
    assert first.data == b"\xff\xd8poster-250.jpg"
    assert "max-age" in first.headers["Cache-Control"]
    api.get(f"/api/v1/series/{sid}/poster")
    assert covers.calls == [(42, "poster-250.jpg")]  # second time from the cache
    assert api.get(f"/api/v1/series/{sid}/poster?size=lg").data.endswith(b"poster-500.jpg")
    assert api.get(f"/api/v1/series/{sid}/fanart").data.endswith(b"fanart.jpg")


def test_the_list_points_the_browser_at_finalarr_not_at_tvdb(api, app):
    sid = _series(app)
    item = api.get("/api/v1/series").get_json()["items"][0]
    assert item["poster_url"] == f"/api/v1/series/{sid}/poster"
    assert api.get(f"/api/v1/series/{sid}").get_json()["details"]["fanart_url"] == (
        f"/api/v1/series/{sid}/fanart"
    )


def test_a_stale_copy_is_served_while_sonarr_is_down(api, app, settings):
    covers = FakeCovers()
    app.extensions["finalarr.sonarr_client"] = lambda instance: covers
    sid = _series(app)
    api.get(f"/api/v1/series/{sid}/poster")
    old = time.time() - 30 * 86400
    for path in (settings.data / "cache" / "images").iterdir():
        os.utime(path, (old, old))
    covers.down = True
    assert api.get(f"/api/v1/series/{sid}/poster").status_code == 200


def test_missing_and_unknown(api, app):
    covers = FakeCovers()
    covers.down = True
    app.extensions["finalarr.sonarr_client"] = lambda instance: covers
    sid = _series(app, poster=False)
    assert api.get(f"/api/v1/series/{sid}/poster").status_code == 404  # Sonarr has none
    assert api.get(f"/api/v1/series/{sid}/fanart").status_code == 502  # Sonarr down
    assert api.get("/api/v1/series/999/poster").status_code == 404
    assert api.get(f"/api/v1/series/{sid}/banner").status_code == 404


def test_images_need_the_login(client, app):
    sid = _series(app)
    assert client.get(f"/api/v1/series/{sid}/poster").status_code == 401


def test_images_cannot_run_as_active_content(api, app):
    app.extensions["finalarr.sonarr_client"] = lambda instance: FakeCovers()
    sid = _series(app)
    response = api.get(f"/api/v1/series/{sid}/poster")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in response.headers["Content-Security-Policy"]
