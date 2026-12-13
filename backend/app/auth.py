"""鉴权接口桩：现场执行表与后台管理。

真实权限由 EVT-09 的鉴权组件提供；本单先用环境变量口令（PIN）换发访问令牌，
契约与 EVT-09 一致：未带令牌或令牌不符 -> 401，前端据此跳登录页。
执行表是「需登录」页面；公开页与入口页不经过这里。
"""
from __future__ import annotations

import hmac

from fastapi import Header, HTTPException

from .config import settings


def _compare(given: str | None, expected: str) -> bool:
    if not given or not expected:
        return False
    return hmac.compare_digest(given, expected)


def require_exec(x_exec_token: str | None = Header(default=None, alias="X-Exec-Token")) -> str:
    if not _compare(x_exec_token, settings.exec_token):
        raise HTTPException(status_code=401, detail="未登录或现场口令无效")
    return "现场组长"


def require_staff(x_staff_token: str | None = Header(default=None, alias="X-Staff-Token")) -> str:
    if not _compare(x_staff_token, settings.staff_token):
        raise HTTPException(status_code=401, detail="未登录或管理口令无效")
    return "活动负责人"


def check_exec_pin(pin: str) -> bool:
    return _compare(pin, settings.exec_pin)


def check_staff_pin(pin: str) -> bool:
    return _compare(pin, settings.staff_pin)
