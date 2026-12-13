"""审计留痕：发布、入口停用/替换、定向链接签发/撤回。"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session as OrmSession

from ..models import AuditLog


def record(
    db: OrmSession,
    actor: str,
    action: str,
    event_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> AuditLog:
    row = AuditLog(
        event_id=event_id,
        actor=actor or "system",
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id else None,
        payload=payload,
    )
    db.add(row)
    return row
