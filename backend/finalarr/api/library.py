"""Library check: findings, ignore, start a run."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from flask import Blueprint, current_app
from flask.typing import ResponseReturnValue
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from finalarr.api.common import database, not_found, parse_body
from finalarr.core.library_check import HINT_TYPES
from finalarr.db.models import LibraryCheck, LibraryFinding, SonarrInstance, utcnow

bp = Blueprint("library", __name__, url_prefix="/api/v1/library")


class FindingPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ignored: bool


def open_findings(s: Session) -> int:
    """Findings to look at: not ignored, hints left out."""
    query = select(func.count(LibraryFinding.id)).where(
        LibraryFinding.ignored_at.is_(None), LibraryFinding.type.not_in(HINT_TYPES)
    )
    return s.scalar(query) or 0


def _finding(row: LibraryFinding) -> dict[str, Any]:
    items = json.loads(row.items_json)
    return {
        "id": row.id,
        "type": row.type,
        "series_id": row.series_id,
        "title": row.series.title if row.series else items[0],
        "season": row.season,
        "items": items,
        "details": json.loads(row.details_json),
        "first_seen": row.first_seen.isoformat(),
        "ignored": row.ignored_at is not None,
    }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _check(instance: SonarrInstance, state: LibraryCheck | None) -> dict[str, Any]:
    started = state.started_at if state else None
    finished = state.finished_at if state else None
    running = started is not None and (finished is None or finished < started)
    return {
        "instance": instance.name,
        "running": running or state is None or state.requested_at is not None,
        "finished_at": _iso(finished),
        "error": state.error if state else None,
        "checked": state.checked if state else None,
        "failed": state.failed if state else 0,
    }


@bp.get("")
def library() -> ResponseReturnValue:
    with database().session() as s:
        rows = s.scalars(select(LibraryFinding).options(joinedload(LibraryFinding.series))).all()
        findings = [_finding(row) for row in rows]
        findings.sort(key=lambda f: (f["title"].lower(), f["type"], f["season"] or 0))
        instances = s.scalars(
            select(SonarrInstance)
            .where(SonarrInstance.enabled.is_(True))
            .order_by(SonarrInstance.name)
        ).all()
        checks = [_check(i, s.get(LibraryCheck, i.id)) for i in instances]
    return {"findings": findings, "checks": checks}


@bp.patch("/findings/<int:finding_id>")
def patch_finding(finding_id: int) -> ResponseReturnValue:
    body = parse_body(FindingPatch)
    with database().session() as s:
        row = s.get(LibraryFinding, finding_id)
        if row is None:
            raise not_found("Finding")
        row.ignored_at = utcnow() if body.ignored else None
        if body.ignored:
            row.report_pending = False
        s.commit()
        return _finding(row)


@bp.post("/check")
def start_check() -> ResponseReturnValue:
    with database().session() as s:
        for instance_id in s.scalars(
            select(SonarrInstance.id).where(SonarrInstance.enabled.is_(True))
        ).all():
            state = s.get(LibraryCheck, instance_id) or LibraryCheck(instance_id=instance_id)
            s.add(state)
            state.requested_at = utcnow()
        s.commit()
    current_app.extensions["finalarr.nudge_library"]()
    return {"queued": True}, 202
