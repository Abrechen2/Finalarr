"""Radarr instances (read-only, for collection events): CRUD, connection test, sync."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, current_app
from flask.typing import ResponseReturnValue
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from finalarr.api.common import ApiProblem, database, not_found, parse_body, secrets
from finalarr.crypto import mask
from finalarr.db.models import RadarrInstance
from finalarr.sources.radarr import RadarrClient
from finalarr.sources.sonarr import SonarrAuthError, SonarrError, validate_base_url

bp = Blueprint("radarr", __name__, url_prefix="/api/v1/radarr")


class ConnectionIn(BaseModel):
    url: str
    api_key: str = Field(min_length=1, max_length=200)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        return validate_base_url(value)


class RadarrIn(ConnectionIn):
    name: str = Field(min_length=1, max_length=100)


class RadarrPatch(BaseModel):
    enabled: bool


def serialize(instance: RadarrInstance) -> dict[str, Any]:
    return {
        "id": instance.id,
        "name": instance.name,
        "url": instance.url,
        "api_key": mask(secrets().decrypt(instance.api_key_enc)),
        "enabled": instance.enabled,
        "last_sync_at": instance.last_sync_at.isoformat() if instance.last_sync_at else None,
        "last_error": instance.last_error,
        "collections": len(instance.collections),
        "complete": sum(c.complete for c in instance.collections),
    }


def _load(session: Any, instance_id: int) -> RadarrInstance:
    instance = session.get(RadarrInstance, instance_id)
    if instance is None:
        raise not_found("Radarr")
    return instance  # type: ignore[no-any-return]


def _check(url: str, api_key: str) -> ResponseReturnValue:
    try:
        status = RadarrClient(url, api_key).system_status()
    except SonarrAuthError as error:
        raise ApiProblem(502, "radarr_auth", str(error)) from None
    except SonarrError as error:
        raise ApiProblem(502, "radarr_unreachable", str(error)) from None
    return {"ok": True, "version": status.version}


def _nudge() -> None:
    nudge = current_app.extensions.get("finalarr.nudge_collections")
    if nudge:
        nudge()


@bp.get("")
def list_instances() -> ResponseReturnValue:
    with database().session() as s:
        return [
            serialize(i) for i in s.scalars(select(RadarrInstance).order_by(RadarrInstance.name))
        ]


@bp.post("")
def create_instance() -> ResponseReturnValue:
    body = parse_body(RadarrIn)
    with database().session() as s:
        instance = RadarrInstance(
            name=body.name.strip(), url=body.url, api_key_enc=secrets().encrypt(body.api_key)
        )
        s.add(instance)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise ApiProblem(409, "conflict", "A Radarr with this name exists already") from None
        result = serialize(instance)
    _nudge()
    return result, 201


@bp.post("/test")
def test_unsaved() -> ResponseReturnValue:
    body = parse_body(ConnectionIn)
    return _check(body.url, body.api_key)


@bp.patch("/<int:instance_id>")
def patch_instance(instance_id: int) -> ResponseReturnValue:
    body = parse_body(RadarrPatch)
    with database().session() as s:
        instance = _load(s, instance_id)
        instance.enabled = body.enabled
        s.commit()
        return serialize(instance)


@bp.delete("/<int:instance_id>")
def delete_instance(instance_id: int) -> ResponseReturnValue:
    with database().session() as s:
        s.delete(_load(s, instance_id))
        s.commit()
    return "", 204


@bp.post("/<int:instance_id>/sync")
def sync_instance(instance_id: int) -> ResponseReturnValue:
    with database().session() as s:
        _load(s, instance_id)
    _nudge()
    return {"queued": True}, 202
