"""导出：xlsx 与 PDF 都实时读已发布版本的快照，并在文件内标明版本号与发布时间。

PDF 用 Chromium 打印页面并内嵌仓库 fonts/ 下的 Noto Sans SC 子集字形，
中文在缺少中文字体的机器上也不会显示成方框。
"""
from __future__ import annotations

import html
import io
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..config import settings
from ..formatting import date_label, datetime_label, range_label
from .snapshot import version_meta, visible_sessions

HEADERS = ["日期", "时间", "场区", "环节", "主题", "嘉宾"]


def _rows(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for s in visible_sessions(snapshot)]


def _guest_text(sess: dict[str, Any]) -> str:
    names = [g.get("name") or "" for g in sess.get("guests", []) if g.get("is_confirmed") and g.get("is_public")]
    return "、".join([n for n in names if n])


def filename(snapshot: dict[str, Any], ext: str) -> str:
    code = (snapshot["event"].get("code") or "event").lower()
    return "agenda-" + code + "-v" + str(snapshot["version_no"]) + "." + ext


def render_xlsx(snapshot: dict[str, Any], tz: str) -> bytes:
    event = snapshot["event"]
    meta = version_meta(snapshot, tz)
    wb = Workbook()
    ws = wb.active
    ws.title = "已发布议程"
    ws["A1"] = "版本号：" + meta["label"]
    ws["A1"].font = Font(name="Microsoft YaHei", size=14, bold=True, color="1F2937")
    ws["A2"] = "发布时间：" + meta["published_at_local"] + "（" + tz + "）"
    ws["A3"] = "活动：" + (event.get("name") or "")
    ws["A4"] = "时间 / 地点：" + range_label(
        datetime.fromisoformat(event["start_date"]).date(), datetime.fromisoformat(event["end_date"]).date()
    ) + " · " + (event.get("venue_name") or "") + " · " + (event.get("address") or "")
    for row in (2, 3, 4):
        ws.cell(row=row, column=1).font = Font(name="Microsoft YaHei", size=10, color="4B5563")

    header_fill = PatternFill("solid", fgColor="1D4ED8")
    thin = Side(style="thin", color="D1D5DB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for index, title in enumerate(HEADERS, start=1):
        cell = ws.cell(row=6, column=index, value=title)
        cell.font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    row_index = 7
    for sess in _rows(snapshot):
        values = [
            date_label(datetime.fromisoformat(sess["day"]).date()),
            sess["time_label"],
            sess["area"]["name"],
            sess["title"],
            sess.get("topic") or "",
            _guest_text(sess),
        ]
        for column, value in enumerate(values, start=1):
            cell = ws.cell(row=row_index, column=column, value=value)
            cell.font = Font(name="Microsoft YaHei", size=10)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = border
        row_index += 1
    widths = [12, 14, 14, 26, 40, 20]
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width
    ws.freeze_panes = "A7"
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _pdf_html(snapshot: dict[str, Any], tz: str) -> str:
    event = snapshot["event"]
    meta = version_meta(snapshot, tz)
    day_blocks: list[str] = []
    current_day = None
    for sess in _rows(snapshot):
        if sess["day"] != current_day:
            current_day = sess["day"]
            day = datetime.fromisoformat(sess["day"]).date()
            day_blocks.append(
                '<tr class="day"><td colspan="5">' + html.escape(date_label(day)) + " · " + html.escape(
                    ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][day.weekday()]
                ) + "</td></tr>"
            )
        day_blocks.append(
            "<tr><td class=time>"
            + html.escape(sess["time_label"])
            + "</td><td>"
            + html.escape(sess["area"]["name"])
            + "</td><td class=title>"
            + html.escape(sess["title"])
            + ("<div class=topic>" + html.escape(sess["topic"]) + "</div>" if sess.get("topic") else "")
            + "</td><td>"
            + html.escape(html.unescape(_guest_text(sess)))
            + "</td></tr>"
        )
    start = datetime.fromisoformat(event["start_date"]).date()
    end = datetime.fromisoformat(event["end_date"]).date()
    return (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><style>"
        "@font-face{font-family:'NotoSC';src:url('NotoSansSC-Regular.ttf') format('truetype');}"
        "html,body{margin:0;padding:0;}"
        "body{font-family:'NotoSC','Microsoft YaHei',sans-serif;color:#111827;font-size:10.5pt;}"
        ".doc{padding:0 2mm;}"
        ".kicker{font-size:9pt;letter-spacing:2px;color:#2563eb;text-transform:uppercase;}"
        "h1{font-size:20pt;margin:4px 0 6px;}"
        ".meta{color:#4b5563;font-size:9.5pt;margin:2px 0;}"
        ".badge{display:inline-block;margin-top:6px;padding:3px 10px;border:1px solid #2563eb;color:#1d4ed8;"
        "border-radius:999px;font-size:9pt;}"
        "table{width:100%;border-collapse:collapse;margin-top:14px;}"
        "th{background:#1d4ed8;color:#fff;font-weight:600;font-size:9pt;padding:6px 8px;text-align:left;}"
        "td{border-bottom:1px solid #e5e7eb;padding:6px 8px;vertical-align:top;font-size:9.5pt;}"
        "tr.day td{background:#eff6ff;color:#1e3a8a;font-weight:600;}"
        "td.time{white-space:nowrap;color:#1f2937;}"
        "td.title{font-weight:600;}"
        ".topic{font-weight:400;color:#6b7280;font-size:9pt;margin-top:2px;}"
        ".foot{margin-top:14px;color:#9ca3af;font-size:8.5pt;}"
        "</style></head><body><div class=doc>"
        "<div class=kicker>AGENDA · 已发布版本</div>"
        "<h1>" + html.escape(event.get("name") or "") + "</h1>"
        '<div class="meta">' + html.escape(range_label(start, end)) + " · " + html.escape(event.get("venue_name") or "") + " · " + html.escape(event.get("address") or "") + "</div>"
        '<div class=badge>版本号 ' + html.escape(meta["label"]) + " · 发布时间 " + html.escape(meta["published_at_local"]) + "（" + html.escape(tz) + "）</div>"
        "<table><thead><tr><th style=\"width:16%\">时间</th><th style=\"width:16%\">场区</th><th style=\"width:44%\">环节</th><th style=\"width:24%\">嘉宾</th></tr></thead><tbody>"
        + "".join(day_blocks)
        + "</tbody></table>"
        "<div class=foot>本文件由线下活动管理系统按已发布版本 " + html.escape(meta["label"]) + " 导出；对外发送请使用该版本导出件。</div>"
        "</div></body></html>"
    )


def render_pdf(snapshot: dict[str, Any], tz: str) -> bytes:
    from playwright.sync_api import sync_playwright

    html_text = _pdf_html(snapshot, tz)
    font_source = Path(settings.font_path)
    if not font_source.exists():
        raise RuntimeError("缺少中文字体文件：" + str(font_source))
    with tempfile.TemporaryDirectory(prefix="agenda-pdf-") as tmp:
        shutil.copy(str(font_source), os.path.join(tmp, "NotoSansSC-Regular.ttf"))
        page_path = os.path.join(tmp, "agenda.html")
        with open(page_path, "w", encoding="utf-8") as handle:
            handle.write(html_text)
        pdf_path = os.path.join(tmp, "agenda.pdf")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=["--allow-file-access-from-files"])
            try:
                page = browser.new_page()
                page.goto(Path(page_path).as_uri())
                page.wait_for_timeout(300)
                page.pdf(
                    path=pdf_path,
                    format="A4",
                    print_background=True,
                    margin={"top": "16mm", "bottom": "16mm", "left": "14mm", "right": "14mm"},
                )
            finally:
                browser.close()
        with open(pdf_path, "rb") as handle:
            return handle.read()
