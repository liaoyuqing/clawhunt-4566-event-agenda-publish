"""ORM 模型（SQLAlchemy 2.0 声明式）。

统一业务字段：id(UUID) / created_at / created_by / updated_at / deleted_at（软删除），
单场活动数据带 event_id；时间列一律 timestamptz 存 UTC，展示按 event.timezone。
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .config import settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    metadata = MetaData(schema=settings.app_schema)


class RowMixin:
    """统一主键与审计列。"""

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Event(RowMixin, Base):
    """活动（event）。"""

    __tablename__ = "event"

    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    theme: Mapped[str | None] = mapped_column(String(200))
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Shanghai")
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    venue_name: Mapped[str | None] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(String(300))
    registration_method: Mapped[str | None] = mapped_column(Text)
    audience: Mapped[str | None] = mapped_column(Text)
    arrival_tips: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    published_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("publish_version.id", use_alter=True, name="fk_event_published_version")
    )


class Area(RowMixin, Base):
    """场区（area）。"""

    __tablename__ = "area"

    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str | None] = mapped_column(String(40))
    floor: Mapped[str | None] = mapped_column(String(60))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (Index("ix_area_event", "event_id"),)


class Cooperation(RowMixin, Base):
    """合作（cooperation）：合作方与权益归属；本单只用其名称做摘要筛选。"""

    __tablename__ = "cooperation"

    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    level: Mapped[str | None] = mapped_column(String(40))
    contact_name: Mapped[str | None] = mapped_column(String(60))


class Person(RowMixin, Base):
    """人员（person）：嘉宾、主持、负责人。"""

    __tablename__ = "person"

    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str | None] = mapped_column(String(120))
    org: Mapped[str | None] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(20), nullable=False, default="guest")
    is_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Session(RowMixin, Base):
    """环节（session）：草稿态数据的唯一存放处，发布时被冻结进发布版本快照。"""

    __tablename__ = "session"

    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event.id"), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    area_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("area.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    topic: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(30), nullable=False, default="talk")
    cooperation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cooperation.id"))
    host_text: Mapped[str | None] = mapped_column(String(200))
    owner_name: Mapped[str | None] = mapped_column(String(120))
    equipment_notes: Mapped[str | None] = mapped_column(Text)
    prep_notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="confirmed")
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        Index("ix_session_event_day", "event_id", "day"),
        Index("ix_session_area_start", "area_id", "start_at"),
    )


class SessionPerson(RowMixin, Base):
    """环节与人员的关联，role 区分 guest / host / owner。"""

    __tablename__ = "session_person"

    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("session.id"), nullable=False)
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("person.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="guest")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("session_id", "person_id", "role", name="uq_session_person_role"),
        Index("ix_session_person_session", "session_id"),
    )


class PublishVersion(RowMixin, Base):
    """发布版本：一次成功发布生成一行，snapshot 冻结当时的全部对外内容。"""

    __tablename__ = "publish_version"

    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event.id"), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_by: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)

    __table_args__ = (
        UniqueConstraint("event_id", "version_no", name="uq_publish_version_no"),
        Index("ix_publish_version_event", "event_id"),
    )


class Entry(RowMixin, Base):
    """参与者固定入口（报名渠道）：群里/问卷等，可替换、可停用、可过期。"""

    __tablename__ = "entry"

    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event.id"), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(40), nullable=False, default="wechat_group")
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    open_method: Mapped[str] = mapped_column(String(40), nullable=False, default="qr_code")
    qr_asset_id: Mapped[str | None] = mapped_column(String(80))
    qr_asset_version: Mapped[str | None] = mapped_column(String(40))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    expired_at: Mapped[date | None] = mapped_column(Date)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_entry_event", "event_id"),)


class PartnerLink(RowMixin, Base):
    """合作方定向链接：令牌、版本、合作方、有效期、撤回时间。"""

    __tablename__ = "partner_link"

    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event.id"), nullable=False)
    token: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("publish_version.id"), nullable=False)
    cooperation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cooperation.id"), nullable=False)
    audience: Mapped[str | None] = mapped_column(String(120))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(RowMixin, Base):
    """审计日志：发布、停用/替换入口、签发/撤回定向链接都留痕（EVT-09 落地前的本地实现）。"""

    __tablename__ = "audit_log"

    event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("event.id"))
    actor: Mapped[str] = mapped_column(String(120), nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(40))
    target_id: Mapped[str | None] = mapped_column(String(80))
    payload: Mapped[dict | None] = mapped_column(JSONB)

    __table_args__ = (Index("ix_audit_event", "event_id", "action"),)
