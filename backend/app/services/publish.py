"""发布事务与草稿差异。

发布是一个事务：校验 -> 冻结快照 -> 写版本行 -> 移动指针 -> 写审计。
任何一步失败（含校验冲突）都不落版本行，对外视图继续停在上一版。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from ..formatting import date_label, iso_utc
from ..models import Event, PublishVersion, Session as SessionRow
from . import audit
from .snapshot import PublishConflict, build_snapshot, current_version, version_meta, visible_sessions
from .validate import collect_conflicts


def draft_state(db: OrmSession, event: Event) -> dict[str, Any]:
    """后台「发布中心」用：当前发布版本 + 草稿差异 + 冲突清单。"""
    tz = event.timezone
    version = current_version(db, event)
    snapshot = version.snapshot if version is not None else None
    rows = list(
        db.scalars(
            select(SessionRow)
            .where(SessionRow.event_id == event.id, SessionRow.deleted_at.is_(None))
            .order_by(SessionRow.day, SessionRow.start_at, SessionRow.sort_order)
        ).all()
    )
    published = {s["id"]: s for s in (snapshot or {}).get("sessions", [])}
    changes: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        before = published.get(str(row.id))
        if before is None:
            changes.append({"kind": "added", "session_id": str(row.id), "title": row.title})
            continue
        seen.add(str(row.id))
        moved_fields = []
        if before.get("day") != row.day.isoformat():
            moved_fields.append("日期 " + before.get("day", "") + " -> " + row.day.isoformat())
        if before.get("start_at") != iso_utc(row.start_at):
            moved_fields.append("开始时间 " + before.get("start_at", "") + " -> " + iso_utc(row.start_at))
        if before.get("area", {}).get("name") != _area_name(db, row.area_id):
            moved_fields.append("场区 " + str(before.get("area", {}).get("name")) + " -> " + str(_area_name(db, row.area_id)))
        if before.get("title") != row.title:
            moved_fields.append("标题 -> " + row.title)
        if moved_fields:
            changes.append(
                {
                    "kind": "edited",
                    "session_id": str(row.id),
                    "title": row.title,
                    "details": moved_fields,
                }
            )
    for sid, before in published.items():
        if sid not in seen:
            changes.append({"kind": "removed", "session_id": sid, "title": before.get("title")})

    validator_error = None
    try:
        conflicts = collect_conflicts(db, event)
    except Exception as exc:  # 校验服务不可用时后台仍可打开，只提示
        conflicts = []
        validator_error = str(exc)
    return {
        "event": {
            "id": str(event.id),
            "name": event.name,
            "timezone": tz,
            "start_date": event.start_date.isoformat(),
            "end_date": event.end_date.isoformat(),
        },
        "published_version": version_meta(snapshot, tz) if snapshot else None,
        "dirty": bool(changes),
        "changes": changes,
        "conflicts": conflicts,
        "validator_error": validator_error,
        "draft_sessions": [
            {
                "id": str(row.id),
                "date": row.day.isoformat(),
                "date_label": date_label(row.day),
                "start_at": iso_utc(row.start_at),
                "end_at": iso_utc(row.end_at),
                "area": {"id": str(row.area_id), "name": _area_name(db, row.area_id)},
                "title": row.title,
                "status": row.status,
                "is_public": row.is_public,
            }
            for row in rows
        ],
    }


def _area_name(db: OrmSession, area_id: uuid.UUID) -> str:
    from ..models import Area

    area = db.get(Area, area_id)
    return area.name if area else "未知场区"


def publish(db: OrmSession, event: Event, actor: str, note: str | None = None) -> PublishVersion:
    """校验通过后生成新版本；冲突时抛 PublishConflict（路由转 409）。"""
    conflicts = collect_conflicts(db, event)
    if conflicts:
        raise PublishConflict(conflicts)

    latest = db.scalar(
        select(func.max(PublishVersion.version_no)).where(PublishVersion.event_id == event.id)
    )
    version_no = (latest or 0) + 1
    published_at = datetime.now(timezone.utc).replace(microsecond=0)
    snapshot = build_snapshot(db, event, version_no, published_at, actor)
    version = PublishVersion(
        event_id=event.id,
        version_no=version_no,
        published_at=published_at,
        published_by=actor,
        note=note,
        snapshot=snapshot,
        created_by=actor,
    )
    db.add(version)
    db.flush()
    event.published_version_id = version.id
    event.updated_at = published_at
    audit.record(
        db,
        actor=actor,
        action="agenda.publish",
        event_id=event.id,
        target_type="publish_version",
        target_id=version.id,
        payload={"version_no": version_no, "published_at": snapshot["published_at"], "note": note},
    )
    db.flush()
    return version
