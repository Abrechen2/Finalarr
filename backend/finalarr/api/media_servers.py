"""Media servers and Trakt accounts: connect, pick users, see sync status."""

from __future__ import annotations

import json
import time
from typing import Any, Literal

from flask import Blueprint, current_app
from flask.typing import ResponseReturnValue
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from finalarr.api.common import ApiProblem, database, not_found, parse_body, secrets
from finalarr.crypto import SecretDecryptError, mask
from finalarr.db.models import MediaServer, MediaUser, Series, WatchedEpisode
from finalarr.services.images import image_path
from finalarr.services.watch_sync import _rows, _series_by_tvdb
from finalarr.sources.media import MediaClient, MediaError, client_for
from finalarr.sources.media.trakt import TraktAccount, TraktHttpError, oauth
from finalarr.sources.sonarr import validate_base_url

bp = Blueprint("media_servers", __name__, url_prefix="/api/v1/media-servers")
Kind = Literal["emby", "jellyfin", "plex"]


class _Url(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("url", check_fields=False)
    @classmethod
    def _url(cls, value: str | None) -> str | None:
        return None if value is None else validate_base_url(value)


class ConnectionIn(_Url):
    kind: Kind
    url: str
    token: str = Field(min_length=1, max_length=500)


class ServerIn(ConnectionIn):
    name: str = Field(min_length=1, max_length=100)


class ServerTest(ConnectionIn):
    """The add-server form; testing it before saving sends the same body."""

    name: str | None = Field(default=None, max_length=100)


class ServerPatch(_Url):
    allow_follow: StrictBool | None = None
    name: str | None = Field(default=None, min_length=1, max_length=100)
    url: str | None = None
    token: str | None = Field(default=None, min_length=1, max_length=500)
    enabled: StrictBool | None = None


class UserPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected: StrictBool


def _client(kind: str, url: str, token: str) -> MediaClient:
    factory = current_app.extensions.get("finalarr.media_client", client_for)
    client: MediaClient = factory(kind, url, token)
    return client


def _check(client: MediaClient) -> str:
    try:
        return client.test()
    except MediaError as error:
        raise ApiProblem(502, "media_unreachable", str(error)) from None


def serialize(s: Session, server: MediaServer, version: str | None = None) -> dict[str, Any]:
    counts = dict(
        s.execute(
            select(WatchedEpisode.user_id, func.count())
            .join(MediaUser)
            .where(MediaUser.server_id == server.id)
            .group_by(WatchedEpisode.user_id)
        ).all()
    )
    return {
        "id": server.id,
        "kind": server.kind,
        "name": server.name,
        "url": server.url,
        "allow_follow": server.allow_follow,
        "token": "***" if server.kind == "trakt" else mask(secrets().decrypt(server.token_enc)),
        "enabled": server.enabled,
        "version": version,
        "last_sync_at": server.last_sync_at.isoformat() if server.last_sync_at else None,
        "last_error": server.last_error,
        "unmatched": json.loads(server.unmatched_json or "[]"),
        "users": [
            {
                "id": u.id,
                "name": u.name,
                "selected": u.selected,
                "watched_episodes": counts.get(u.id, 0),
            }
            for u in server.users
        ],
    }


def _load(s: Session, server_id: int) -> MediaServer:
    server = s.get(MediaServer, server_id)
    if server is None:
        raise not_found("Media server")
    return server


def _commit(s: Session) -> None:
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        raise ApiProblem(409, "conflict", "A media server with this name exists already") from None


def _nudge() -> None:
    nudge = current_app.extensions.get("finalarr.nudge_media")
    if nudge:
        nudge()


@bp.get("")
def list_servers() -> ResponseReturnValue:
    with database().session() as s:
        return [serialize(s, server) for server in s.scalars(select(MediaServer))]


@bp.post("/test")
def test_unsaved() -> ResponseReturnValue:
    body = parse_body(ServerTest)
    return {"version": _check(_client(body.kind, body.url, body.token))}


@bp.post("")
def create_server() -> ResponseReturnValue:
    body = parse_body(ServerIn)
    client = _client(body.kind, body.url, body.token)
    version = _check(client)
    try:
        users = client.users()
    except MediaError as error:
        raise ApiProblem(502, "media_unreachable", str(error)) from None
    with database().session() as s:
        server = MediaServer(
            kind=body.kind,
            name=body.name,
            url=body.url,
            token_enc=secrets().encrypt(body.token),
            users=[MediaUser(remote_id=u.remote_id, name=u.name, selected=False) for u in users],
        )
        s.add(server)
        _commit(s)
        return serialize(s, server, version), 201


@bp.patch("/<int:server_id>")
def patch_server(server_id: int) -> ResponseReturnValue:
    body = parse_body(ServerPatch)
    with database().session() as s:
        server = _load(s, server_id)
        if (
            server.kind == "trakt"
            and body.allow_follow is not None
            and body.model_fields_set == {"allow_follow"}
        ):
            server.allow_follow = body.allow_follow
            _commit(s)
            _nudge()
            return serialize(s, server)
        if server.kind == "trakt":
            raise ApiProblem(400, "validation", "Reconnect through Trakt")
        if body.url is not None and body.url != server.url and body.token is None:
            # The stored token must never go to an address it was not given for.
            # "token" names the form field (Bandit B105 false positive).
            missing = {"token": "required when the URL changes"}  # nosec B105
            raise ApiProblem(400, "validation", "Invalid input", missing)
        if body.token is not None:
            _check(_client(server.kind, body.url or server.url, body.token))
        if body.name is not None:
            server.name = body.name
        if body.url is not None:
            server.url = body.url
        if body.token is not None:
            server.token_enc = secrets().encrypt(body.token)
        if body.enabled is not None:
            server.enabled = body.enabled
        _commit(s)
        return serialize(s, server)


@bp.delete("/<int:server_id>")
def delete_server(server_id: int) -> ResponseReturnValue:
    with database().session() as s:
        s.delete(_load(s, server_id))
        s.commit()
    return "", 204


@bp.patch("/<int:server_id>/users/<int:user_id>")
def patch_user(server_id: int, user_id: int) -> ResponseReturnValue:
    body = parse_body(UserPatch)
    with database().session() as s:
        user = s.get(MediaUser, user_id)
        if user is None or user.server_id != server_id:
            raise not_found("Media server user")
        user.selected = body.selected
        if not body.selected:
            # Nothing is kept about people who are not selected; selecting again starts
            # with a fresh baseline.
            s.execute(delete(WatchedEpisode).where(WatchedEpisode.user_id == user.id))
            user.baseline_at = None
        s.commit()
        result = {"id": user.id, "name": user.name, "selected": user.selected}
    if body.selected:
        _nudge()
    return result


@bp.post("/<int:server_id>/sync")
def sync_server(server_id: int) -> ResponseReturnValue:
    with database().session() as s:
        _load(s, server_id)
    _nudge()
    return {"queued": True}, 202


class DeviceIn(BaseModel):
    client_id: str = Field(min_length=1, max_length=256)
    client_secret: str = Field(default="", max_length=256)


class TicketIn(BaseModel):
    ticket: str = Field(max_length=8192)


class ConfirmIn(TicketIn):
    follow: StrictBool = False


def _ticket(kind: str, data: dict[str, Any]) -> str:
    return secrets().encrypt(json.dumps({"purpose": "trakt-" + kind, "data": data}))


def _read_ticket(body: TicketIn, kind: str) -> dict[str, Any]:
    try:
        value = json.loads(secrets().decrypt(body.ticket))
        if value["purpose"] == "trakt-" + kind and value["data"]["expires"] > time.time():
            data: dict[str, Any] = value["data"]
            return data
    except (SecretDecryptError, KeyError, ValueError, TypeError):
        pass
    raise ApiProblem(400, "validation", "Expired Trakt login")


@bp.post("/trakt/device")
def device() -> ResponseReturnValue:
    body = parse_body(DeviceIn)
    try:
        codes = oauth("device/code", client_id=body.client_id)
    except MediaError as e:
        raise ApiProblem(502, "media_unreachable", str(e)) from None
    return {
        "ticket": _ticket("device", {**body.model_dump(), **codes}),
        **{key: codes[key] for key in ("url", "user_code", "interval", "expires")},
    }


@bp.post("/trakt/preview")
def preview() -> ResponseReturnValue:
    codes = _read_ticket(parse_body(TicketIn), "device")
    try:
        auth = oauth(
            "device/token",
            code=codes["code"],
            client_id=codes["client_id"],
            client_secret=codes["client_secret"],
        )
    except MediaError as e:
        status = e.status if isinstance(e, TraktHttpError) else None
        if status == 400:
            return {"pending": True}
        if status == 429:
            return {"pending": True, "slow": True}
        raise ApiProblem(502, "media_unreachable", str(e)) from None
    try:
        account = TraktAccount(auth)
        user = account.users()[0]
        watched = account.watched(user.remote_id)
        listed = account.watchlist()
    except MediaError as e:
        raise ApiProblem(502, "media_unreachable", str(e)) from None
    with database().session() as s:
        rows, missing = _rows(watched, _series_by_tvdb(s))
        ids = {k[0] for k in rows}
        names = list(
            s.scalars(select(Series.title).where(Series.id.in_(ids)).order_by(Series.title))
        )
    return {
        "ticket": _ticket(
            "confirm",
            {"expires": time.time() + 600, "auth": auth, "id": user.remote_id, "name": user.name},
        ),
        "name": user.name,
        "matched": names,
        "episodes": len(rows),
        "missing": sorted(missing),
        "listed": len(listed),
    }


@bp.post("/trakt/confirm")
def confirm() -> ResponseReturnValue:
    body = parse_body(ConfirmIn)
    info = _read_ticket(body, "confirm")
    with database().session() as s:
        server = s.scalar(
            select(MediaServer)
            .join(MediaUser)
            .where(MediaServer.kind == "trakt", MediaUser.remote_id == info["id"])
        )
        if server is None:
            server = MediaServer(
                kind="trakt",
                url="https://api.trakt.tv",
                name="Trakt · " + info["name"],
                users=[MediaUser(remote_id=info["id"], name=info["name"], selected=True)],
            )
            s.add(server)
        server.enabled = True
        server.users[0].selected = True
        server.allow_follow = body.follow
        server.token_enc = secrets().encrypt(json.dumps(info["auth"]))
        _commit(s)
        result = serialize(s, server)
    _nudge()
    return result


@bp.get("/trakt/watchlist")
def watchlist() -> ResponseReturnValue:
    with database().session() as s:
        library = _series_by_tvdb(s)
        shows = []
        for server in s.scalars(
            select(MediaServer).where(MediaServer.kind == "trakt", MediaServer.enabled.is_(True))
        ):
            for user in server.users:
                if user.selected:
                    for show in json.loads(server.watchlist_json):
                        shows.append(
                            {
                                **show,
                                "ids": library.get(show["tvdb"], []),
                                "user": user.name,
                                "user_id": user.id,
                            }
                        )
        ids = {i for show in shows for i in show["ids"]}
        posters = {
            series.id: image_path(series, "poster")
            for series in s.scalars(select(Series).where(Series.id.in_(ids)))
        }
        return {"shows": shows, "posters": posters}
