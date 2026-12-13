"""后台管理：发布中心、草稿编辑、入口与渠道登记、定向链接、导出、审计。"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from ..auth import require_staff
from ..db import get_db
from ..formatting import iso_utc, local_date_of
from ..models import Cooperation, Entry, Event, PartnerLink, PublishVersion, Session as SessionRow
from ..schemas import EntryIn, EntryPatchIn, EntryReplaceIn, PartnerLinkIn, PublishIn, SessionMoveIn
from ..services import audit, entries as entries_service, export as export_service
from ..services.publish import draft_state, publish as publish_service
from ..services.snapshot import (
    NotFound,
    current_version,
    load_event,
    version_meta,
    visible_sessions,
)
from ..services.validate import ValidatorUnavailable, collect_conflicts

router = APIRouter(prefix="/api/admin", tags=["后台管理"], dependencies=[Depends(require_staff)])


def _event_for_update(db: OrmSession, event_id: uuid.UUID) -> Event:
    event = db.scalars(select(Event).where(Event.id == event_id).with_for_update()).one_or_none()
    if event is None or event.deleted_at is not None:
        raise NotFound("活动不存在")
    return event


@router.get("/events/{event_id}/draft")
def get_draft(event_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    event = load_event(db, event_id)
    return draft_state(db, event)


@router.post("/events/{event_id}/agenda/validate")
def validate_agenda(event_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    event = load_event(db, event_id)
    try:
        conflicts = collect_conflicts(db, event)
    except ValidatorUnavailable as exc:
        return {"ok": False, "conflicts": [], "error": str(exc)}
    return {"ok": not conflicts, "conflicts": conflicts}


@router.post("/events/{event_id}/agenda/publish")
def publish_agenda(event_id: uuid.UUID, body: PublishIn, db: OrmSession = Depends(get_db)) -> dict:
    event = _event_for_update(db, event_id)
    version = publish_service(db, event, body.actor, body.note)
    db.commit()
    return {
        "ok": True,
        "version": version_meta(version.snapshot, event.timezone),
        "session_count": len(visible_sessions(version.snapshot)),
    }


@router.patch("/sessions/{session_id}")
def move_session(session_id: uuid.UUID, body: SessionMoveIn, db: OrmSession = Depends(get_db)) -> dict:
    row = db.get(SessionRow, session_id)
    if row is None or row.deleted_at is not None:
        raise NotFound("环节不存在")
    event = load_event(db, row.event_id)
    before = {
        "day": row.day.isoformat(),
        "start_at": iso_utc(row.start_at),
        "end_at": iso_utc(row.end_at),
        "area_id": str(row.area_id),
        "title": row.title,
    }
    if body.area_id is not None:
        from ..models import Area

        area = db.get(Area, body.area_id)
        if area is None or area.event_id != event.id or area.deleted_at is not None:
            raise NotFound("场区不属于本活动")
        row.area_id = body.area_id
    if body.start_at is not None:
        row.start_at = body.start_at.astimezone(timezone.utc)
    if body.end_at is not None:
        row.end_at = body.end_at.astimezone(timezone.utc)
    if body.day is not None:
        row.day = body.day
    elif body.start_at is not None:
        row.day = local_date_of(row.start_at, event.timezone)
    for field in ("title", "host_text", "owner_name", "equipment_notes", "prep_notes", "status", "is_public"):
        value = getattr(body, field)
        if value is not None:
            setattr(row, field, value)
    row.updated_at = datetime.now(timezone.utc)
    audit.record(
        db,
        actor="活动负责人",
        action="session.update",
        event_id=event.id,
        target_type="session",
        target_id=row.id,
        payload={
            "before": before,
            "after": {
                "day": row.day.isoformat(),
                "start_at": iso_utc(row.start_at),
                "end_at": iso_utc(row.end_at),
                "area_id": str(row.area_id),
                "title": row.title,
            },
        },
    )
    db.flush()
    return {"ok": True, "session": draft_state(db, event)["draft_sessions"]}


@router.get("/events/{event_id}/cooperations")
def list_cooperations(event_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    from ..models import Cooperation

    event = load_event(db, event_id)
    rows = db.scalars(
        select(Cooperation).where(Cooperation.event_id == event.id).order_by(Cooperation.name)
    ).all()
    return {"items": [{"id": str(r.id), "name": r.name, "level": r.level} for r in rows]}


@router.get("/events/{event_id}/versions")
def list_versions(event_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    event = load_event(db, event_id)
    rows = db.scalars(
        select(PublishVersion)
        .where(PublishVersion.event_id == event.id)
        .order_by(PublishVersion.version_no.desc())
    ).all()
    current = event.published_version_id
    return {
        "items": [
            {
                **version_meta(row.snapshot, event.timezone),
                "id": str(row.id),
                "current": row.id == current,
                "session_count": len(visible_sessions(row.snapshot)),
                "note": row.note,
            }
            for row in rows
        ]
    }


@router.get("/events/{event_id}/audit")
def list_audit(event_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    from ..models import AuditLog

    event = load_event(db, event_id)
    rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.event_id == event.id)
        .order_by(AuditLog.created_at.desc())
        .limit(50)
    ).all()
    return {
        "items": [
            {
                "id": str(row.id),
                "actor": row.actor,
                "action": row.action,
                "target_type": row.target_type,
                "target_id": row.target_id,
                "payload": row.payload,
                "created_at": iso_utc(row.created_at),
            }
            for row in rows
        ]
    }


@router.get("/events/{event_id}/entries")
def list_entries(event_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    event = load_event(db, event_id)
    today = entries_service.today_in(event)
    return {
        "event": entries_service.event_entry_fields(event),
        "entries": [
            entries_service.entry_dict(row, today)
            for row in entries_service.list_entries(db, event, include_inactive=True)
        ],
        "today": today.isoformat(),
    }


@router.post("/events/{event_id}/entries")
def create_entry(event_id: uuid.UUID, body: EntryIn, db: OrmSession = Depends(get_db)) -> dict:
    event = load_event(db, event_id)
    row = Entry(
        event_id=event.id,
        channel_type=body.channel_type,
        label=body.label,
        open_method=body.open_method,
        qr_asset_id=body.qr_asset_id,
        qr_asset_version=body.qr_asset_version,
        expired_at=body.expired_at,
        sort_order=body.sort_order,
        note=body.note,
        created_by="运营",
    )
    db.add(row)
    db.flush()
    audit.record(db, actor="运营", action="entry.create", event_id=event.id, target_type="entry", target_id=row.id)
    db.commit()
    return {"ok": True, "entry": entries_service.entry_dict(row, entries_service.today_in(event))}


def _entry(db: OrmSession, entry_id: uuid.UUID) -> Entry:
    row = db.get(Entry, entry_id)
    if row is None or row.deleted_at is not None:
        raise NotFound("入口不存在")
    return row


@router.patch("/entries/{entry_id}")
def patch_entry(entry_id: uuid.UUID, body: EntryPatchIn, db: OrmSession = Depends(get_db)) -> dict:
    row = _entry(db, entry_id)
    event = load_event(db, row.event_id)
    for field in ("label", "open_method", "qr_asset_id", "qr_asset_version", "expired_at", "enabled", "sort_order"):
        value = getattr(body, field)
        if value is not None:
            setattr(row, field, value)
    row.updated_at = datetime.now(timezone.utc)
    audit.record(
        db,
        actor="运营",
        action="entry.update",
        event_id=event.id,
        target_type="entry",
        target_id=row.id,
        payload=body.model_dump(mode="json", exclude_none=True),
    )
    db.commit()
    return {"ok": True, "entry": entries_service.entry_dict(row, entries_service.today_in(event))}


@router.post("/entries/{entry_id}/disable")
def disable_entry(entry_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    row = _entry(db, entry_id)
    event = load_event(db, row.event_id)
    row.enabled = False
    row.updated_at = datetime.now(timezone.utc)
    audit.record(db, actor="运营", action="entry.disable", event_id=event.id, target_type="entry", target_id=row.id)
    db.commit()
    return {"ok": True, "entry": entries_service.entry_dict(row, entries_service.today_in(event))}


@router.post("/entries/{entry_id}/replace")
def replace_entry(entry_id: uuid.UUID, body: EntryReplaceIn, db: OrmSession = Depends(get_db)) -> dict:
    row = _entry(db, entry_id)
    event = load_event(db, row.event_id)
    before = {"label": row.label, "qr_asset_id": row.qr_asset_id, "qr_asset_version": row.qr_asset_version}
    row.label = body.label
    if body.qr_asset_id is not None:
        row.qr_asset_id = body.qr_asset_id
    if body.qr_asset_version is not None:
        row.qr_asset_version = body.qr_asset_version
    if body.open_method is not None:
        row.open_method = body.open_method
    row.enabled = True
    row.updated_at = datetime.now(timezone.utc)
    audit.record(
        db,
        actor=body.actor,
        action="entry.replace",
        event_id=event.id,
        target_type="entry",
        target_id=row.id,
        payload={
            "before": before,
            "after": {"label": row.label, "qr_asset_id": row.qr_asset_id, "qr_asset_version": row.qr_asset_version},
        },
    )
    db.commit()
    return {"ok": True, "entry": entries_service.entry_dict(row, entries_service.today_in(event))}


@router.get("/events/{event_id}/entry-preview")
def entry_preview(
    event_id: uuid.UUID, entry_id: uuid.UUID | None = None, db: OrmSession = Depends(get_db)
) -> dict:
    """后台手机预览：与公开入口页同一份数据构造函数，只是不按 enabled/过期过滤。"""
    event = load_event(db, event_id)
    return entries_service.entry_page_payload(db, event, entry_id=entry_id, preview=True)


@router.get("/events/{event_id}/partner-links")
def list_partner_links(event_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    event = load_event(db, event_id)
    rows = db.scalars(
        select(PartnerLink).where(PartnerLink.event_id == event.id).order_by(PartnerLink.created_at.desc())
    ).all()
    names = {
        coop.id: coop.name
        for coop in db.scalars(select(Cooperation).where(Cooperation.event_id == event.id)).all()
    }
    return {
        "items": [
            {
                "id": str(row.id),
                "token": row.token,
                "cooperation_id": str(row.cooperation_id),
                "cooperation_name": names.get(row.cooperation_id),
                "audience": row.audience or names.get(row.cooperation_id),
                "expires_at": iso_utc(row.expires_at) if row.expires_at else None,
                "revoked_at": iso_utc(row.revoked_at) if row.revoked_at else None,
                "url": "/partner/" + row.token,
            }
            for row in rows
        ]
    }


@router.post("/events/{event_id}/partner-links")
def create_partner_link(event_id: uuid.UUID, body: PartnerLinkIn, db: OrmSession = Depends(get_db)) -> dict:
    import secrets
    from datetime import timedelta

    event = load_event(db, event_id)
    version = current_version(db, event)
    if version is None:
        raise NotFound("活动尚未发布，不能签发摘要链接")
    coop = db.get(Cooperation, body.cooperation_id)
    if coop is None or coop.event_id != event.id:
        raise NotFound("合作方不存在")
    token = secrets.token_urlsafe(12)
    row = PartnerLink(
        event_id=event.id,
        token=token,
        version_id=version.id,
        cooperation_id=body.cooperation_id,
        audience=body.audience or coop.name,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=body.ttl_hours),
        created_by="运营",
    )
    db.add(row)
    db.flush()
    audit.record(
        db,
        actor="运营",
        action="partner_link.create",
        event_id=event.id,
        target_type="partner_link",
        target_id=row.id,
        payload={"cooperation_id": str(body.cooperation_id), "ttl_hours": body.ttl_hours},
    )
    db.commit()
    return {"ok": True, "token": token, "url": "/partner/" + token, "version": version_meta(version.snapshot, event.timezone)}


@router.post("/partner-links/{link_id}/revoke")
def revoke_partner_link(link_id: uuid.UUID, db: OrmSession = Depends(get_db)) -> dict:
    row = db.get(PartnerLink, link_id)
    if row is None:
        raise NotFound("链接不存在")
    row.revoked_at = datetime.now(timezone.utc)
    audit.record(
        db,
        actor="运营",
        action="partner_link.revoke",
        event_id=row.event_id,
        target_type="partner_link",
        target_id=row.id,
    )
    db.commit()
    return {"ok": True, "revoked_at": iso_utc(row.revoked_at)}


def _resolve_version(db: OrmSession, event: Event, version: str) -> PublishVersion:
    if version in ("", "latest", "current"):
        current = current_version(db, event)
        if current is None:
            raise NotFound("活动尚未发布，没有可导出的版本")
        return current
    try:
        number = int(version)
    except ValueError:
        raise NotFound("版本号应为整数或 latest")
    row = db.scalars(
        select(PublishVersion).where(
            PublishVersion.event_id == event.id, PublishVersion.version_no == number
        )
    ).first()
    if row is None:
        raise NotFound("该版本不存在")
    return row


@router.get("/events/{event_id}/export")
def export(event_id: uuid.UUID, format: str = Query(default="xlsx"), version: str = Query(default="latest"), db: OrmSession = Depends(get_db)) -> Response:
    event = load_event(db, event_id)
    row = _resolve_version(db, event, version)
    snapshot = row.snapshot
    if format == "xlsx":
        payload = export_service.render_xlsx(snapshot, event.timezone)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        name = export_service.filename(snapshot, "xlsx")
    elif format == "pdf":
        payload = export_service.render_pdf(snapshot, event.timezone)
        media = "application/pdf"
        name = export_service.filename(snapshot, "pdf")
    else:
        raise NotFound("format 只支持 xlsx 或 pdf")
    audit.record(
        db,
        actor="活动负责人",
        action="agenda.export",
        event_id=event.id,
        target_type="publish_version",
        target_id=row.id,
        payload={"format": format, "version_no": row.version_no},
    )
    db.commit()
    return StreamingResponse(
        iter([payload]),
        media_type=media,
        headers={"Content-Disposition": 'attachment; filename="' + name + '"', "X-Version-No": str(row.version_no)},
    )
