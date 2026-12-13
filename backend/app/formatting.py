"""时间与文案格式化：数据库中一律 UTC，展示按活动时区。"""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("时间必须是带时区的 UTC 时间")
    return value.astimezone(ZoneInfo("UTC"))


def iso_utc(value: datetime) -> str:
    return as_utc(value).isoformat().replace("+00:00", "Z")


def local_dt(value: datetime, tz: str) -> datetime:
    return as_utc(value).astimezone(ZoneInfo(tz))


def time_label(start: datetime, end: datetime, tz: str) -> str:
    s = local_dt(start, tz)
    e = local_dt(end, tz)
    if s.date() == e.date():
        return s.strftime("%H:%M") + "–" + e.strftime("%H:%M")
    return s.strftime("%m-%d %H:%M") + "–" + e.strftime("%m-%d %H:%M")


def clock_label(value: datetime, tz: str) -> str:
    return local_dt(value, tz).strftime("%H:%M")


def date_label(day: date) -> str:
    return day.strftime("%m月%d日").lstrip("0").replace("月0", "月")


def full_date_label(day: date) -> str:
    return f"{day.strftime('%Y年%m月%d日').replace('年0', '年').replace('月0', '月')} {WEEKDAY_CN[day.weekday()]}"


def range_label(start: date, end: date) -> str:
    if start == end:
        return full_date_label(start)
    return date_label(start) + "–" + date_label(end)


def local_date_of(value: datetime, tz: str) -> date:
    return local_dt(value, tz).date()


def local_now(tz: str) -> datetime:
    return datetime.now(ZoneInfo(tz))


def datetime_label(value: datetime, tz: str) -> str:
    return local_dt(value, tz).strftime("%Y-%m-%d %H:%M")
