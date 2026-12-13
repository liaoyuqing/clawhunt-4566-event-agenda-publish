"""合作方摘要页：定向链接令牌校验通过后才返回内容。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session as OrmSession

from ..db import get_db
from ..services import partner as partner_service
from ..services.snapshot import NotFound

router = APIRouter(prefix="/api/partner", tags=["合作方摘要"])


@router.get("/{token}")
def summary(token: str, db: OrmSession = Depends(get_db)) -> Response:
    try:
        payload = partner_service.summary(db, token)
    except NotFound:
        # 不存在 / 已撤回 / 已过期 / 校验不通过：统一空 body 的 404，不泄露活动是否存在
        return Response(status_code=404)
    return JSONResponse(content=payload)
