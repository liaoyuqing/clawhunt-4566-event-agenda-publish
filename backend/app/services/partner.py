"""合作方摘要：先校验定向链接令牌，再读内容。

- 令牌校验接 EVT-09（配置 EVT09_TOKEN_URL 时走远程，否则用本地 partner_link 表）；
- 任何「不存在 / 已撤回 / 已过期 / 校验不通过」都返回同一个 404 且响应体为空，
  不区分原因、不暴露活动是否存在；
- 通过后才按环节关联的合作方过滤，甲只能看到甲的环节。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from ..config import settings
from ..formatting import iso_utc
from ..models import Cooperation, Event, PartnerLink, PublishVersion
from .snapshot import NotFound, public_session, version_meta, visible_sessions


def remote_check(token: str) -> dict[str, Any] | None:
    """EVT-09 定向链接校验桩/接入点；返回 None 表示未接入本单不判。"""
    if not settings.evt09_token_url:
        return None
    try:
        with httpx.Client(timeout=4.0) as client:
            response = client.post(settings.evt09_token_url, json={"token": token})
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:  # 校验服务不可用：失败关闭
        raise NotFound("链接不可用") from exc
    if not payload.get("valid"):
        raise NotFound("链接不可用")
    return payload


def resolve(db: OrmSession, token: str) -> PartnerLink:
    payload = remote_check(token)
    if payload is not None:
        link = db.scalars(select(PartnerLink).where(PartnerLink.token == token)).first()
        if link is None:
            raise NotFound("链接不可用")
        return link
    link = db.scalars(select(PartnerLink).where(PartnerLink.token == token)).first()
    if link is None or link.revoked_at is not None:
        raise NotFound("链接不可用")
    if link.expires_at is not None and link.expires_at <= datetime.now(timezone.utc):
        raise NotFound("链接不可用")
    return link


def summary(db: OrmSession, token: str) -> dict[str, Any]:
    link = resolve(db, token)
    version = db.get(PublishVersion, link.version_id)
    event = db.get(Event, link.event_id)
    cooperation = db.get(Cooperation, link.cooperation_id)
    if version is None or event is None or cooperation is None:
        raise NotFound("链接不可用")
    snapshot = version.snapshot
    coop_id = str(cooperation.id)
    rows = [
        s
        for s in visible_sessions(snapshot)
        if (s.get("cooperation") or {}).get("id") == coop_id
    ]
    return {
        "cooperation": {"id": coop_id, "name": cooperation.name, "level": cooperation.level},
        "audience": link.audience,
        "expires_at": iso_utc(link.expires_at) if link.expires_at else None,
        "event": snapshot["event"],
        "version": version_meta(snapshot, event.timezone),
        "timezone": event.timezone,
        "sessions": [
            {**public_session(s), "cooperation_id": coop_id, "cooperation_name": cooperation.name}
            for s in rows
        ],
        "session_count": len(rows),
    }
