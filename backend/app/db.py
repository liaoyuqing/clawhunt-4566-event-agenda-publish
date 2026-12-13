"""数据库引擎与会话；所有对象落在独立 schema（默认 evt4566）内。"""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from .config import settings


def _engine():
    if not settings.database_url:
        raise RuntimeError(
            "未配置 DATABASE_URL：请复制 .env.example 为 .env 并填写 PostgreSQL 16 连接串"
        )
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        future=True,
        connect_args={"options": "-c search_path=" + settings.app_schema},
    )


engine = _engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def ensure_schema() -> None:
    """建 schema（迁移脚本也会建；这里保证首次连库可用）。"""
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS " + settings.app_schema))
