"""现场执行表：需登录（EVT-09 鉴权组件的桩），默认显示活动所在地当天。"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session as OrmSession

from ..auth import require_exec
from ..db import get_db
from ..services.snapshot import current_version, event_public_dict, exec_agenda, load_event

router = APIRouter(prefix="/api/exec", tags=["现场执行表"])


@router.get("/events/{event_id}/agenda")
def agenda(
    event_id: uuid.UUID,
    date: str | None = Query(default=None),
    focus: str | None = Query(default=None, description="定位到的环节 id（供 EVT-05 核验页跳转）"),
    db: OrmSession = Depends(get_db),
    actor: str = Depends(require_exec),
) -> dict:
    event = load_event(db, event_id)
    version = current_version(db, event)
    if version is None:
        return {"event": event_public_dict(event), "version": None, "sessions": [], "actor": actor}
    payload = exec_agenda(version.snapshot, event.timezone, date, focus)
    payload["actor"] = actor
    payload["auth"] = "exec"
    return payload
