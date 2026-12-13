"""参与者入口页与后台入口登记。

入口可见性由查询条件决定（而不是前端隐藏）：
  enabled = true AND (expired_at IS NULL OR expired_at >= 活动所在地的今天)
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from ..formatting import local_date_of, range_label
from ..models import Entry, Event


def today_in(event: Event, now: Any = None) -> date:
    from datetime import datetime, timezone

    return local_date_of(now or datetime.now(timezone.utc), event.timezone)


def is_active(entry: Entry, today: date) -> bool:
    return bool(entry.enabled) and (entry.expired_at is None or entry.expired_at >= today)


def qr_url(entry: Entry) -> str | None:
    if not entry.qr_asset_id:
        return None
    return (
        "/api/public/assets/qr/"
        + entry.qr_asset_id
        + ".png?v="
        + str(entry.qr_asset_version or "1")
    )


def entry_dict(entry: Entry, today: date) -> dict[str, Any]:
    return {
        "id": str(entry.id),
        "channel_type": entry.channel_type,
        "label": entry.label,
        "open_method": entry.open_method,
        "qr": {
            "asset_id": entry.qr_asset_id,
            "version": entry.qr_asset_version,
            "url": qr_url(entry),
        },
        "enabled": entry.enabled,
        "expired_at": entry.expired_at.isoformat() if entry.expired_at else None,
        "active": is_active(entry, today),
        "sort_order": entry.sort_order,
    }


def event_entry_fields(event: Event) -> dict[str, Any]:
    """入口页必须落位的六项：名称、时间、地址、报名方式、适用人群、到场提示。"""
    return {
        "id": str(event.id),
        "name": event.name,
        "theme": event.theme,
        "range_label": range_label(event.start_date, event.end_date),
        "time_label": event.start_date.strftime("%Y年%m月%d日").replace("年0", "年").replace("月0", "月")
        + "–"
        + event.end_date.strftime("%m月%d日").replace("月0", "月"),
        "timezone": event.timezone,
        "venue_name": event.venue_name,
        "address": event.address,
        "registration_method": event.registration_method,
        "audience": event.audience,
        "arrival_tips": event.arrival_tips,
    }


def list_entries(db: OrmSession, event: Event, include_inactive: bool = False) -> list[Entry]:
    rows = list(
        db.scalars(
            select(Entry)
            .where(Entry.event_id == event.id, Entry.deleted_at.is_(None))
            .order_by(Entry.sort_order, Entry.created_at)
        ).all()
    )
    if include_inactive:
        return rows
    today = today_in(event)
    return [e for e in rows if is_active(e, today)]


def entry_page_payload(
    db: OrmSession, event: Event, entry_id: uuid.UUID | str | None = None, preview: bool = False
) -> dict[str, Any]:
    today = today_in(event)
    rows = list_entries(db, event, include_inactive=preview)
    if entry_id is not None:
        wanted = str(entry_id)
        rows = [e for e in rows if str(e.id) == wanted]
    return {
        "event": event_entry_fields(event),
        "entries": [entry_dict(e, today) for e in rows],
        "preview": preview,
        "today": today.isoformat(),
    }
