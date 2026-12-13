"""发布快照的生成与读取：对外视图的唯一事实源。

- 草稿（session / area / person 表）只在发布瞬间被读取一次，冻结进 publish_version.snapshot；
- 公开页、执行表、桌面已发布视图、汇总接口、导出、合作方摘要全部从快照读，互不拼接草稿。
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from ..formatting import (
    date_label,
    datetime_label,
    iso_utc,
    local_date_of,
    local_dt,
    range_label,
    time_label,
    WEEKDAY_CN,
)
from ..models import Area, Cooperation, Event, Person, PublishVersion, Session as SessionRow, SessionPerson


class NotFound(Exception):
    """资源不存在；路由层转 404。"""


class PublishConflict(Exception):
    def __init__(self, conflicts: list[dict[str, Any]], message: str = "议程存在冲突，已拒绝发布"):
        self.conflicts = conflicts
        self.message = message
        super().__init__(message)


def load_event(db: OrmSession, event_id: uuid.UUID) -> Event:
    event = db.get(Event, event_id)
    if event is None or event.deleted_at is not None:
        raise NotFound("活动不存在")
    return event


def current_version(db: OrmSession, event: Event) -> PublishVersion | None:
    if not event.published_version_id:
        return None
    return db.get(PublishVersion, event.published_version_id)


def event_public_dict(event: Event) -> dict[str, Any]:
    return {
        "id": str(event.id),
        "code": event.code,
        "name": event.name,
        "theme": event.theme,
        "timezone": event.timezone,
        "start_date": event.start_date.isoformat(),
        "end_date": event.end_date.isoformat(),
        "venue_name": event.venue_name,
        "address": event.address,
        "range_label": range_label(event.start_date, event.end_date),
    }


def build_snapshot(
    db: OrmSession,
    event: Event,
    version_no: int,
    published_at: datetime,
    published_by: str,
) -> dict[str, Any]:
    """把当前草稿完整冻结成一份快照（时间标签在此刻算定，之后各端一致）。"""
    tz = event.timezone
    areas = db.scalars(
        select(Area).where(Area.event_id == event.id, Area.deleted_at.is_(None)).order_by(Area.sort_order, Area.name)
    ).all()
    area_map = {a.id: a for a in areas}
    cooperations = db.scalars(
        select(Cooperation).where(Cooperation.event_id == event.id, Cooperation.deleted_at.is_(None))
    ).all()
    coop_map = {c.id: c for c in cooperations}
    rows = db.scalars(
        select(SessionRow)
        .where(SessionRow.event_id == event.id, SessionRow.deleted_at.is_(None))
        .order_by(SessionRow.day, SessionRow.start_at, SessionRow.sort_order)
    ).all()
    links = db.scalars(
        select(SessionPerson).where(SessionPerson.session_id.in_([r.id for r in rows]) if rows else False)
    ).all()
    person_ids = {link.person_id for link in links}
    persons = (
        db.scalars(select(Person).where(Person.id.in_(person_ids))).all() if person_ids else []
    )
    person_map = {p.id: p for p in persons}

    sessions: list[dict[str, Any]] = []
    for row in rows:
        area = area_map.get(row.area_id)
        guests: list[dict[str, Any]] = []
        hosts: list[dict[str, Any]] = []
        owners: list[dict[str, Any]] = []
        for link in sorted([l for l in links if l.session_id == row.id], key=lambda l: l.sort_order):
            person = person_map.get(link.person_id)
            if person is None:
                continue
            item = {
                "name": person.name,
                "title": person.title,
                "org": person.org,
                "is_confirmed": person.is_confirmed,
                "is_public": person.is_public,
            }
            if link.role == "guest":
                guests.append(item)
            elif link.role == "host":
                hosts.append(item)
            else:
                owners.append(item)
        coop = coop_map.get(row.cooperation_id) if row.cooperation_id else None
        sessions.append(
            {
                "id": str(row.id),
                "day": row.day.isoformat(),
                "start_at": iso_utc(row.start_at),
                "end_at": iso_utc(row.end_at),
                "time_label": time_label(row.start_at, row.end_at, tz),
                "area": {"id": str(area.id), "name": area.name} if area else {"id": None, "name": "待定场区"},
                "title": row.title,
                "topic": row.topic,
                "kind": row.kind,
                "status": row.status,
                "is_public": row.is_public,
                "host_text": row.host_text,
                "owner_name": row.owner_name,
                "equipment_notes": row.equipment_notes,
                "prep_notes": row.prep_notes,
                "cooperation": {"id": str(coop.id), "name": coop.name} if coop else None,
                "guests": guests,
                "hosts": hosts,
                "owners": owners,
            }
        )
    return {
        "version_no": version_no,
        "published_at": iso_utc(published_at),
        "published_by": published_by,
        "event": event_public_dict(event),
        "areas": [
            {"id": str(a.id), "name": a.name, "code": a.code, "floor": a.floor} for a in areas
        ],
        "cooperations": [{"id": str(c.id), "name": c.name} for c in cooperations],
        "sessions": sessions,
    }


def version_meta(snapshot: dict[str, Any], tz: str) -> dict[str, Any]:
    published_at = datetime.fromisoformat(snapshot["published_at"].replace("Z", "+00:00"))
    return {
        "no": snapshot["version_no"],
        "label": "v" + str(snapshot["version_no"]),
        "published_at": snapshot["published_at"],
        "published_at_local": datetime_label(published_at, tz),
        "published_by": snapshot.get("published_by"),
    }


def _public_guest(guest: dict[str, Any]) -> dict[str, Any]:
    return {"name": guest.get("name"), "title": guest.get("title"), "org": guest.get("org")}


def public_session(sess: dict[str, Any]) -> dict[str, Any]:
    """公开页白名单序列化：主持、负责人、设备提醒、准备事项都不出现在响应里。"""
    return {
        "id": sess["id"],
        "date": sess["day"],
        "start_at": sess["start_at"],
        "end_at": sess["end_at"],
        "time_label": sess["time_label"],
        "area": {"id": sess["area"]["id"], "name": sess["area"]["name"]},
        "title": sess["title"],
        "topic": sess["topic"],
        "kind": sess["kind"],
        "guests": [
            _public_guest(g) for g in sess.get("guests", []) if g.get("is_confirmed") and g.get("is_public")
        ],
    }


def exec_session(sess: dict[str, Any]) -> dict[str, Any]:
    """执行表白名单序列化：在公开信息之外补现场字段。"""
    payload = public_session(sess)
    payload.update(
        {
            "status": sess.get("status"),
            "host_text": sess.get("host_text")
            or ("、".join(h.get("name") or "" for h in sess.get("hosts", [])) or None),
            "owner_name": sess.get("owner_name")
            or ("、".join(o.get("name") or "" for o in sess.get("owners", [])) or None),
            "equipment_notes": sess.get("equipment_notes"),
            "prep_notes": sess.get("prep_notes"),
        }
    )
    return payload


def visible_sessions(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for s in snapshot.get("sessions", []) if s.get("is_public") and s.get("status") != "cancelled"]


def exec_sessions(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """执行表口径：未取消的全部环节，含不对公开页展示的闭门会。"""
    return [s for s in snapshot.get("sessions", []) if s.get("status") != "cancelled"]


def day_options(
    snapshot: dict[str, Any], sessions: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    event = snapshot["event"]
    start = date.fromisoformat(event["start_date"])
    end = date.fromisoformat(event["end_date"])
    counts: dict[str, int] = {}
    for sess in sessions if sessions is not None else visible_sessions(snapshot):
        counts[sess["day"]] = counts.get(sess["day"], 0) + 1
    days: list[dict[str, Any]] = []
    cursor = start
    while cursor <= end:
        key = cursor.isoformat()
        days.append(
            {
                "date": key,
                "label": date_label(cursor),
                "weekday": WEEKDAY_CN[cursor.weekday()],
                "session_count": counts.get(key, 0),
            }
        )
        cursor = cursor + timedelta(days=1)
    return days


def select_date(snapshot: dict[str, Any], tz: str, requested: str | None, now: datetime | None = None) -> date:
    """默认「活动所在地的今天」，超出活动区间则收敛到首/末日。"""
    event = snapshot["event"]
    start = date.fromisoformat(event["start_date"])
    end = date.fromisoformat(event["end_date"])
    if requested:
        try:
            picked = date.fromisoformat(requested)
        except ValueError:
            raise NotFound("日期格式应为 YYYY-MM-DD")
        if picked < start or picked > end:
            raise NotFound("日期不在活动区间内")
        return picked
    today = _now_in(tz, now).date()
    if today < start:
        return start
    if today > end:
        return end
    return today


def public_agenda(snapshot: dict[str, Any], tz: str, requested: str | None = None) -> dict[str, Any]:
    sessions = visible_sessions(snapshot)
    days = day_options(snapshot)
    selected = None
    if requested:
        selected = select_date(snapshot, tz, requested)
        sessions = [s for s in sessions if s["day"] == selected.isoformat()]
    return {
        "event": snapshot["event"],
        "version": version_meta(snapshot, tz),
        "timezone": tz,
        "date": selected.isoformat() if selected else None,
        "days": days,
        "sessions": [public_session(s) for s in sessions],
        "session_count": len(sessions),
    }


def _now_in(tz: str, now: datetime | None) -> datetime:
    """把「当前时刻」换到指定时区；未给出时取系统当前时间（UTC）。"""
    from zoneinfo import ZoneInfo

    moment = now or datetime.now(tz=ZoneInfo("UTC"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo("UTC"))
    return moment.astimezone(ZoneInfo(tz))


def mark_current_next(
    sessions: list[dict[str, Any]], tz: str, now: datetime | None
) -> tuple[str | None, str | None]:
    """在给定日期内标出当前环节与下一环节（按活动时区的本地时刻比较）。"""
    from zoneinfo import ZoneInfo

    moment = _now_in(tz, now)
    current_id = None
    next_id = None
    upcoming: list[dict[str, Any]] = []
    for sess in sessions:
        start = datetime.fromisoformat(sess["start_at"].replace("Z", "+00:00")).astimezone(ZoneInfo(tz))
        end = datetime.fromisoformat(sess["end_at"].replace("Z", "+00:00")).astimezone(ZoneInfo(tz))
        if start <= moment < end:
            current_id = sess["id"]
        elif start > moment:
            upcoming.append((start, sess["id"]))
    if upcoming:
        upcoming.sort(key=lambda item: item[0])
        next_id = upcoming[0][1]
    return current_id, next_id


def exec_agenda(
    snapshot: dict[str, Any],
    tz: str,
    requested: str | None,
    focus: str | None,
    now: datetime | None = None,
) -> dict[str, Any]:
    selected = select_date(snapshot, tz, requested, now)
    all_rows = exec_sessions(snapshot)
    rows = [s for s in all_rows if s["day"] == selected.isoformat()]
    current_id, next_id = mark_current_next(rows, tz, now)
    event_id = snapshot["event"]["id"]
    sessions = []
    for sess in rows:
        item = exec_session(sess)
        item["is_current"] = sess["id"] == current_id
        item["is_next"] = sess["id"] == next_id
        item["deep_link"] = "/exec/" + event_id + "?date=" + selected.isoformat() + "&focus=" + sess["id"]
        sessions.append(item)
    return {
        "event": snapshot["event"],
        "version": version_meta(snapshot, tz),
        "timezone": tz,
        "date": selected.isoformat(),
        "date_label": date_label(selected),
        "days": day_options(snapshot, all_rows),
        "sessions": sessions,
        "current_session_id": current_id,
        "next_session_id": next_id,
        "focus_session_id": focus,
        "server_now": _now_in("UTC", now).isoformat().replace("+00:00", "Z"),
        "exec_link": "/exec/" + event_id + "?date=" + selected.isoformat(),
    }


def summary_day(snapshot: dict[str, Any], tz: str, requested: str | None, now: datetime | None = None) -> dict[str, Any]:
    """按 EVT-01 约定提供的当日排期汇总接口。"""
    selected = select_date(snapshot, tz, requested, now)
    rows = [s for s in visible_sessions(snapshot) if s["day"] == selected.isoformat()]
    current_id, next_id = mark_current_next(rows, tz, now)
    return {
        "event": snapshot["event"],
        "version": version_meta(snapshot, tz),
        "for": "day",
        "date": selected.isoformat(),
        "date_label": date_label(selected),
        "timezone": tz,
        "sessions": [public_session(s) for s in rows],
        "current_session_id": current_id,
        "next_session_id": next_id,
        "counts": {
            "sessions": len(rows),
            "areas": len({s["area"]["id"] for s in rows}),
        },
    }
