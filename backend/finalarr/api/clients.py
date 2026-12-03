"""Clients for the user's Sonarr and media servers, built from the stored (encrypted)
credentials. Tests swap them through ``app.extensions``."""

from __future__ import annotations

from typing import Any

from flask import current_app

from finalarr.api.common import secrets
from finalarr.db.models import MediaServer, SonarrInstance
from finalarr.sources.media import client_for
from finalarr.sources.sonarr import SonarrClient


def sonarr_client(instance: SonarrInstance) -> Any:
    factory = current_app.extensions.get("finalarr.sonarr_client")
    if factory is not None:
        return factory(instance)
    return SonarrClient(instance.url, secrets().decrypt(instance.api_key_enc))


def media_client(server: MediaServer) -> Any:
    factory = current_app.extensions.get("finalarr.media_client", client_for)
    return factory(server.kind, server.url, secrets().decrypt(server.token_enc))
