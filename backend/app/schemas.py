"""请求/响应模型。"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class PublishIn(BaseModel):
    actor: str = Field(default="活动负责人", max_length=120)
    note: str | None = None


class SessionMoveIn(BaseModel):
    """把草稿环节移到另一天/另一场区/另一时段（EVT-03 草稿编辑的最小接口）。"""

    day: date | None = None
    area_id: uuid.UUID | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    title: str | None = None
    host_text: str | None = None
    owner_name: str | None = None
    equipment_notes: str | None = None
    prep_notes: str | None = None
    is_public: bool | None = None
    status: str | None = None


class EntryIn(BaseModel):
    channel_type: str = Field(default="wechat_group", max_length=40)
    label: str = Field(min_length=1, max_length=120)
    open_method: str = Field(default="qr_code", max_length=40)
    qr_asset_id: str | None = Field(default=None, max_length=80)
    qr_asset_version: str | None = Field(default=None, max_length=40)
    expired_at: date | None = None
    sort_order: int = 0
    note: str | None = None


class EntryPatchIn(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=120)
    open_method: str | None = None
    qr_asset_id: str | None = None
    qr_asset_version: str | None = None
    expired_at: date | None = None
    enabled: bool | None = None
    sort_order: int | None = None


class EntryReplaceIn(BaseModel):
    """替换入口：新群名称 + 新二维码素材版本 + 打开方式。"""

    label: str = Field(min_length=1, max_length=120)
    qr_asset_id: str | None = None
    qr_asset_version: str | None = None
    open_method: str | None = None
    actor: str = "运营"


class PartnerLinkIn(BaseModel):
    cooperation_id: uuid.UUID
    audience: str | None = Field(default=None, max_length=120)
    ttl_hours: int = Field(default=72, ge=1, le=24 * 30)


class StaffLoginIn(BaseModel):
    pin: str


class ExecLoginIn(BaseModel):
    pin: str
