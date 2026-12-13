"""免登录公开面：参与者公开页、入口页、当日排期汇总、二维码图片。"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from ..db import get_db
from ..models import Area, Event
from ..services import entries as entries_service
from ..services.qr import qr_png
from ..services.snapshot import (
    current_version,
    event_public_dict,
    load_event,
    public_agenda,
    summary_day,
    version_meta,
)

router = APIRouter(prefix="/api/public", tags=["公开面"])


@router.get("/events")
def list_events(db: OrmSession = Depends(get_db)) -> dict:
    rows = db.scalars(
        select(Event).where(Event.deleted_at.is_(None)).order_by(Event.start_date)
    ).all()
    items = []
    for event in rows:
        version = current_version(db, event)
        items.append(
            {
                **event_public_dict(event),
                "published_version": version_meta(version.snapshot, event.timezone) if version else None,
            }
        )
    return {"items": items, "count": len(items)}


@router.get("/events/{event_id}")
def event_detail(event_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    event = load_event(db, event_id)
    version = current_version(db, event)
    areas = db.scalars(
        select(Area).where(Area.event_id == event.id, Area.deleted_at.is_(None)).order_by(Area.sort_order)
    ).all()
    return {
        "event": {
            **event_public_dict(event),
            "registration_method": event.registration_method,
            "audience": event.audience,
            "arrival_tips": event.arrival_tips,
        },
        "version": version_meta(version.snapshot, event.timezone) if version else None,
        "areas": [{"id": str(a.id), "name": a.name} for a in areas],
    }


@router.get("/events/{event_id}/agenda")
def agenda(
    event_id: uuid.UUID,
    date: str | None = Query(default=None, description="YYYY-MM-DD；不传则为总议程"),
    db: OrmSession = Depends(get_db),
) -> dict:
    event = load_event(db, event_id)
    version = current_version(db, event)
    if version is None:
        return {"event": event_public_dict(event), "version": None, "sessions": [], "days": []}
    return public_agenda(version.snapshot, event.timezone, date)


@router.get("/events/{event_id}/summary")
def day_summary(
    event_id: uuid.UUID,
    date: str | None = Query(default=None),
    for_: str = Query(default="day", alias="for"),
    db: OrmSession = Depends(get_db),
) -> dict:
    event = load_event(db, event_id)
    version = current_version(db, event)
    if version is None:
        return {"event": event_public_dict(event), "version": None, "sessions": [], "for": for_}
    return summary_day(version.snapshot, event.timezone, date)


@router.get("/events/{event_id}/entry")
def entry_page(event_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    event = load_event(db, event_id)
    return entries_service.entry_page_payload(db, event)


@router.get("/assets/qr/{asset_id}.png")
def qr_image(asset_id: str, v: str = Query(default="1")) -> Response:
    return Response(
        content=qr_png(asset_id, v),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=600"},
    )
