"""Series posters and backgrounds, served by Finalarr from Sonarr's own copies.

The browser would otherwise load them from TVDB's image servers on every page; this
way it only talks to Finalarr, and Finalarr only to your Sonarr. Images are kept in
``<data>/cache/images`` and refreshed after a week; while Sonarr is unreachable an
older copy is served.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from flask import Blueprint, Response, current_app, request
from flask.typing import ResponseReturnValue

from finalarr.api.common import ApiProblem, database, not_found, secrets
from finalarr.db.models import Series, SonarrInstance
from finalarr.services.images import image_path
from finalarr.sources.sonarr import SonarrClient, SonarrError

bp = Blueprint("images", __name__, url_prefix="/api/v1/series")

FRESH_SECONDS = 7 * 86400
BROWSER_MAX_AGE = 86400
# Sonarr's resized copies; the large background only on the series page.
FILES = {
    ("poster", "sm"): "poster-250.jpg",
    ("poster", "lg"): "poster-500.jpg",
    ("fanart", "sm"): "fanart.jpg",
    ("fanart", "lg"): "fanart.jpg",
}


def _client(instance: SonarrInstance) -> Any:
    factory = current_app.extensions.get("finalarr.sonarr_client")
    if factory is not None:
        return factory(instance)
    return SonarrClient(instance.url, secrets().decrypt(instance.api_key_enc))


def _send(path: Path) -> Response:
    kind = path.with_suffix(".type").read_text(encoding="ascii")
    response = Response(path.read_bytes(), mimetype=kind)
    response.headers["Cache-Control"] = f"private, max-age={BROWSER_MAX_AGE}"
    # Never sniffed or run as a document, even if a cached file were not an image.
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response


@bp.get("/<int:series_id>/<kind>")
def series_image(series_id: int, kind: str) -> ResponseReturnValue:
    size = request.args.get("size", "sm")
    name = FILES.get((kind, size))
    if name is None:
        raise not_found("Image")
    with database().session() as s:
        series = s.get(Series, series_id)
        if series is None or image_path(series, kind) is None:
            raise not_found("Image")
        instance, sonarr_id = series.instance, series.sonarr_id
        folder = current_app.extensions["finalarr.settings"].data / "cache" / "images"
        cached = folder / f"{instance.id}-{sonarr_id}-{name}"
        if cached.is_file() and time.time() - cached.stat().st_mtime < FRESH_SECONDS:
            return _send(cached)
        try:
            body, mimetype = _client(instance).media_cover(sonarr_id, name)
        except SonarrError as error:
            if cached.is_file():
                return _send(cached)  # stale beats nothing while Sonarr is away
            raise ApiProblem(502, "sonarr_unreachable", str(error)) from None
    folder.mkdir(parents=True, exist_ok=True)
    cached.with_suffix(".type").write_text(mimetype, encoding="ascii")
    cached.write_bytes(body)
    return _send(cached)
