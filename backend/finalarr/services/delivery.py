"""Delivery queue: one row per (event, channel), retried with backoff.

Deliveries are created in the same transaction as their events (outbox). A
send is at-least-once: a crash between the provider's OK and the commit can
repeat one message; that window is accepted and documented. Channels with a digest
collect: their deliveries wait for the next slot and leave as one message.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, tzinfo

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from finalarr.crypto import SecretBox, SecretDecryptError
from finalarr.db import models as m
from finalarr.db.session import Database
from finalarr.notify.digest import DigestItem, build_digest, message_limit, next_digest
from finalarr.notify.messages import render
from finalarr.notify.quiet import QuietHours, quiet_until
from finalarr.notify.sender import Sender, SendError

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
BACKOFF = (timedelta(minutes=1), timedelta(minutes=5))
BATCH = 50


def channel_accepts(channel: m.Channel, event_type: str) -> bool:
    wanted = json.loads(channel.event_filter_json or "[]")
    return channel.enabled and (not wanted or event_type in wanted)


def create_deliveries(session: Session, events: list[m.Event], now: datetime | None = None) -> None:
    due = now or datetime.now(UTC)
    channels = session.scalars(select(m.Channel).where(m.Channel.enabled.is_(True))).all()
    for event in events:
        for channel in channels:
            if channel_accepts(channel, event.type):
                session.add(
                    m.Delivery(event_id=event.id, channel_id=channel.id, next_attempt_at=due)
                )


def resend(
    session: Session, event_id: int, channel_id: int | None = None, now: datetime | None = None
) -> int:
    """Reset deliveries to pending; adds rows for enabled channels that had none."""
    event = session.get_one(m.Event, event_id)
    existing = {d.channel_id: d for d in event.deliveries}
    query = select(m.Channel).where(m.Channel.enabled.is_(True))
    if channel_id is not None:
        query = query.where(m.Channel.id == channel_id)
    count = 0
    for channel in session.scalars(query):
        delivery = existing.get(channel.id)
        if delivery is None:
            delivery = m.Delivery(event_id=event.id, channel_id=channel.id)
            session.add(delivery)
        delivery.status, delivery.attempts, delivery.last_error = "pending", 0, None
        delivery.next_attempt_at = now or datetime.now(UTC)
        count += 1
    return count


def reschedule(session: Session, channel_id: int, now: datetime | None = None) -> None:
    """After a digest change the worker works out again when waiting reports are due."""
    session.execute(
        update(m.Delivery)
        .where(m.Delivery.channel_id == channel_id, m.Delivery.status == "pending")
        .values(next_attempt_at=now or datetime.now(UTC))
    )


class DeliveryWorker:
    def __init__(
        self,
        db: Database,
        box: SecretBox,
        sender: Sender,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        public_url: str | None = None,
        zone: tzinfo = UTC,
    ) -> None:
        self._zone = zone
        self._db = db
        self._box = box
        self.sender = sender
        self._clock = clock
        self._public_url = public_url.rstrip("/") if public_url else None

    def run(self) -> None:
        now = self._clock()
        with self._db.session() as s:
            due = (
                select(m.Delivery)
                .join(m.Delivery.channel)
                .where(m.Delivery.status == "pending", m.Delivery.next_attempt_at <= now)
                .order_by(m.Delivery.id)
            )
            for delivery in s.scalars(due.where(m.Channel.digest.is_(None)).limit(BATCH)).all():
                if self._ready(delivery, now):
                    self._attempt(delivery, now)
                s.commit()
            # No limit here: a digest is only one message if it sees everything that is due.
            collected: dict[int, list[m.Delivery]] = {}
            for delivery in s.scalars(due.where(m.Channel.digest.is_not(None))).all():
                if self._ready(delivery, now):
                    collected.setdefault(delivery.channel_id, []).append(delivery)
            s.commit()
            for deliveries in collected.values():
                self._send_digest(s, deliveries, now)

    def _ready(self, delivery: m.Delivery, now: datetime) -> bool:
        """False if the channel is off or wants to wait; waiting is not a failed attempt."""
        channel = delivery.channel
        if not channel.enabled:
            delivery.status, delivery.last_error = "failed", "Channel disabled"
            return False
        if channel.digest:
            # Counted from the event, so a retry or a resend does not wait another day.
            created = delivery.event.created_at.replace(tzinfo=UTC)
            slot = next_digest(channel.digest, created, self._zone)
            if slot > now:
                delivery.next_attempt_at = slot
                return False
        until = self._quiet_until(channel, now)
        if until is not None:
            delivery.next_attempt_at = until
            return False
        return True

    def _quiet_until(self, channel: m.Channel, now: datetime) -> datetime | None:
        if not channel.quiet_hours_json:
            return None
        window = json.loads(channel.quiet_hours_json)
        return quiet_until(QuietHours(window["start"], window["end"]), now, self._zone)

    def _link(self, event: m.Event) -> str | None:
        if not self._public_url:
            return None
        if event.type == "library_findings":
            return f"{self._public_url}/library"
        if not event.series_id:
            return None
        return f"{self._public_url}/series/{event.series_id}"

    def _attempt(self, delivery: m.Delivery, now: datetime) -> None:
        event, channel = delivery.event, delivery.channel
        payload = json.loads(event.payload_json)
        body = render(event.type, payload, channel.language, self._link(event))
        self._send(channel, body, [delivery], now)

    def _send_digest(self, s: Session, deliveries: list[m.Delivery], now: datetime) -> None:
        channel = deliveries[0].channel
        by_id = {d.id: d for d in deliveries}
        items = [
            DigestItem(
                delivery_ids=(d.id,),
                type=d.event.type,
                payload=json.loads(d.event.payload_json),
                season_id=d.event.season_id,
                link=self._link(d.event),
            )
            for d in deliveries
        ]
        for message in build_digest(items, channel.language, message_limit(channel.kind)):
            self._send(channel, message.body, [by_id[i] for i in message.delivery_ids], now)
            s.commit()  # per message: a later failure must not repeat this one

    def _send(
        self, channel: m.Channel, body: str, deliveries: list[m.Delivery], now: datetime
    ) -> None:
        """Send one message and record the result on every delivery it carries."""
        error: str | None = None
        final = False
        try:
            self.sender.send(self._box.decrypt(channel.apprise_url_enc), body)
        except SecretDecryptError as failure:
            error, final = str(failure), True
        except SendError as failure:
            error = str(failure)[:500]
        for delivery in deliveries:
            delivery.attempts += 1
            delivery.last_error = error
            if error is None:
                delivery.status, delivery.sent_at = "sent", now
            elif final or delivery.attempts >= MAX_ATTEMPTS:
                delivery.status = "failed"
                log.warning(
                    "Delivery %s to %s failed for good: %s", delivery.id, channel.name, error
                )
            else:
                delivery.next_attempt_at = now + BACKOFF[delivery.attempts - 1]
