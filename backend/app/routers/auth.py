"""登录：现场执行表口令、后台管理口令（EVT-09 鉴权组件到位前的桩）。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..auth import check_exec_pin, check_staff_pin
from ..config import settings
from ..schemas import ExecLoginIn, StaffLoginIn

router = APIRouter(prefix="/api/auth", tags=["登录"])


@router.post("/exec/login")
def exec_login(body: ExecLoginIn) -> dict:
    if not check_exec_pin(body.pin):
        raise HTTPException(status_code=401, detail="现场口令不正确")
    return {"role": "exec", "token": settings.exec_token}


@router.post("/staff/login")
def staff_login(body: StaffLoginIn) -> dict:
    if not check_staff_pin(body.pin):
        raise HTTPException(status_code=401, detail="管理口令不正确")
    return {"role": "staff", "token": settings.staff_token}
