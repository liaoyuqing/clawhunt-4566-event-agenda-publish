"""发布前校验：内置规则引擎 + EVT-03 校验接口接入点。

约定（与 EVT-03 的接口契约，见 README「对接点」）：
  POST <EVT03_VALIDATE_URL>  body={"event_id","event":{"start_date","end_date","timezone"},
                                    "sessions":[{id,day,start_at,end_at,area_id,title,status}]}
  -> {"conflicts":[{"type","severity","session_ids","window","message"}]}
未配置 EVT03_VALIDATE_URL 时使用本仓库内置规则（同一套字段与语义），
配置后远程结果与内置结果合并，任一非空即拒绝发布。
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from ..config import settings
from ..formatting import date_label, iso_utc, local_date_of, time_label
from ..models import Area, Event, Person, Session as SessionRow, SessionPerson


class ValidatorUnavailable(Exception):
    """EVT-03 校验接口不可用：发布必须失败关闭（fail closed），不能放行。"""


def draft_rows(db: OrmSession, event: Event) -> list[SessionRow]:
    return list(
        db.scalars(
            select(SessionRow)
            .where(SessionRow.event_id == event.id, SessionRow.deleted_at.is_(None))
            .order_by(SessionRow.day, SessionRow.start_at, SessionRow.sort_order)
        ).all()
    )


def _conflict(
    kind: str,
    severity: str,
    rows: list[SessionRow],
    tz: str,
    message: str,
    area: Area | None = None,
) -> dict[str, Any]:
    first = min(rows, key=lambda r: r.start_at)
    last = max(rows, key=lambda r: r.end_at)
    item: dict[str, Any] = {
        "type": kind,
        "severity": severity,
        "session_ids": [str(r.id) for r in rows],
        "titles": [r.title for r in rows],
        "window": {
            "date": first.day.isoformat(),
            "date_label": date_label(first.day),
            "start": time_label(first.start_at, first.end_at, tz).split("–")[0],
            "end": time_label(last.start_at, last.end_at, tz).split("–")[-1],
        },
        "message": message,
    }
    if area is not None:
        item["area"] = {"id": str(area.id), "name": area.name}
    return item


def local_conflicts(db: OrmSession, event: Event) -> list[dict[str, Any]]:
    """内置规则：场区撞车、跨出活动日期、日期与当地时间不符、缺现场负责人、时长非法。"""
    tz = event.timezone
    rows = draft_rows(db, event)
    areas = {
        a.id: a
        for a in db.scalars(
            select(Area).where(Area.event_id == event.id, Area.deleted_at.is_(None))
        ).all()
    }
    owners: dict[uuid.UUID, int] = defaultdict(int)
    for link in db.scalars(select(SessionPerson).where(SessionPerson.role == "owner")):
        owners[link.session_id] += 1

    conflicts: list[dict[str, Any]] = []
    for row in rows:
        area = areas.get(row.area_id)
        if area is None:
            conflicts.append(
                _conflict(
                    "unknown_area",
                    "error",
                    [row],
                    tz,
                    "「" + row.title + "」引用了不属于本活动的场区或已删除场区",
                )
            )
        if not (event.start_date <= row.day <= event.end_date):
            conflicts.append(
                _conflict(
                    "out_of_range",
                    "error",
                    [row],
                    tz,
                    "「" + row.title + "」落在活动日期区间之外",
                    area,
                )
            )
        if row.end_at <= row.start_at:
            conflicts.append(
                _conflict("invalid_window", "error", [row], tz, "「" + row.title + "」的结束时间不晚于开始时间", area)
            )
        if local_date_of(row.start_at, tz) != row.day:
            conflicts.append(
                _conflict(
                    "day_mismatch",
                    "warning",
                    [row],
                    tz,
                    "「" + row.title + "」的日期字段与开始时间的当地日期不一致",
                    area,
                )
            )
        if row.status == "confirmed" and not (row.owner_name or owners.get(row.id)):
            conflicts.append(
                _conflict("missing_owner", "warning", [row], tz, "「" + row.title + "」缺少现场负责人", area)
            )

    grouped: dict[uuid.UUID, list[SessionRow]] = defaultdict(list)
    for row in rows:
        grouped[row.area_id].append(row)
    for area_id, group in grouped.items():
        ordered = sorted(group, key=lambda r: r.start_at)
        for index, current in enumerate(ordered):
            for other in ordered[index + 1 :]:
                if other.start_at >= current.end_at:
                    break
                if current.start_at < other.end_at and other.start_at < current.end_at:
                    area = areas.get(area_id)
                    conflicts.append(
                        _conflict(
                            "area_overlap",
                            "error",
                            [current, other],
                            tz,
                            "同一场区「" + (area.name if area else "未知") + "」时段重叠："
                            + current.title
                            + " / "
                            + other.title,
                            area,
                        )
                    )
    # 同一时刻同场区同名环节重复（删+建式的「移动」会留下两条）
    seen: dict[tuple[str, str, str], SessionRow] = {}
    for row in rows:
        key = (row.day.isoformat(), str(row.area_id), row.start_at.isoformat())
        if key in seen and seen[key].title == row.title:
            conflicts.append(
                _conflict(
                    "duplicate_slot",
                    "error",
                    [seen[key], row],
                    tz,
                    "同一时段同一场区出现重复环节「" + row.title + "」",
                    areas.get(row.area_id),
                )
            )
        seen.setdefault(key, row)
    return conflicts


def remote_conflicts(event: Event, rows: list[SessionRow]) -> list[dict[str, Any]]:
    """调用 EVT-03 的校验接口；返回其 conflicts 列表。"""
    if not settings.evt03_validate_url:
        return []
    body = {
        "event_id": str(event.id),
        "event": {
            "start_date": event.start_date.isoformat(),
            "end_date": event.end_date.isoformat(),
            "timezone": event.timezone,
        },
        "sessions": [
            {
                "id": str(r.id),
                "day": r.day.isoformat(),
                "start_at": iso_utc(r.start_at),
                "end_at": iso_utc(r.end_at),
                "area_id": str(r.area_id),
                "title": r.title,
                "status": r.status,
            }
            for r in rows
        ],
    }
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.post(settings.evt03_validate_url, json=body)
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:  # 网络错误、超时、非 2xx、非 JSON 一律视为不可用
        raise ValidatorUnavailable("EVT-03 校验接口不可用：" + str(exc)) from exc
    conflicts = payload.get("conflicts") or []
    for item in conflicts:
        item.setdefault("severity", "error")
        item.setdefault("session_ids", [])
        item.setdefault("titles", [])
        item.setdefault("window", {})
        item.setdefault("type", "evt03_conflict")
    return conflicts


def collect_conflicts(db: OrmSession, event: Event) -> list[dict[str, Any]]:
    rows = draft_rows(db, event)
    conflicts = local_conflicts(db, event)
    conflicts.extend(remote_conflicts(event, rows))
    return conflicts
