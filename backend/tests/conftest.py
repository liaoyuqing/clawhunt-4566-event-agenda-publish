"""集成测试基座：连接真实 PostgreSQL 16 的 evt4566 schema（不使用 SQLite）。"""
from __future__ import annotations

import runpy
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Area, Cooperation, Event, PublishVersion, Session as SessionRow  # noqa: E402

EVENT_CODE = "EVT-2026-1218"


@pytest.fixture()
def seeded() -> dict:
    """重放演示数据（干净重建 + 发布 v1），返回测试需要的固定标识。"""
    runpy.run_path(str(ROOT / "scripts" / "seed_demo.py"), run_name="__main__")
    with SessionLocal() as db:
        event = db.scalars(select(Event).where(Event.code == EVENT_CODE)).one()
        coop_a = db.scalars(
            select(Cooperation).where(Cooperation.event_id == event.id, Cooperation.name == "云启科技")
        ).one()
        coop_b = db.scalars(
            select(Cooperation).where(Cooperation.event_id == event.id, Cooperation.name == "星野渠道")
        ).one()
        areas = {
            a.name: str(a.id)
            for a in db.scalars(select(Area).where(Area.event_id == event.id)).all()
        }
        moved = db.scalars(
            select(SessionRow).where(
                SessionRow.event_id == event.id, SessionRow.title == "产品分论坛：新版本能力"
            )
        ).one()
        return {
            "event_id": str(event.id),
            "coop_a": str(coop_a.id),
            "coop_b": str(coop_b.id),
            "area_main": areas["主会场"],
            "area_a": areas["分会场A"],
            "moved_id": str(moved.id),
            "start": event.start_date.isoformat(),
            "middle": (event.start_date + timedelta(days=1)).isoformat(),
            "last": (event.start_date + timedelta(days=2)).isoformat(),
        }


@pytest.fixture()
def client(seeded) -> TestClient:
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def staff() -> dict:
    return {"X-Staff-Token": settings.staff_token}


@pytest.fixture(scope="session")
def exec_headers() -> dict:
    return {"X-Exec-Token": settings.exec_token}
