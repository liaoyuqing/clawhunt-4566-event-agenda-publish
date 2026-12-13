"""逐条验收：AC1–AC8。全部打在真实 PostgreSQL 16（schema evt4566）上。"""
from __future__ import annotations

import io
import json

import pytest
from fastapi.testclient import TestClient

from app.config import settings


def agenda(client: TestClient, event_id: str, date: str | None = None, exec_view: bool = False) -> dict:
    headers = {"X-Exec-Token": settings.exec_token} if exec_view else {}
    prefix = "/api/exec" if exec_view else "/api/public"
    url = prefix + "/events/" + event_id + "/agenda"
    if date:
        url += "?date=" + date
    resp = client.get(url, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def find(sessions: list[dict], title: str) -> list[dict]:
    return [s for s in sessions if s["title"] == title]


# ---------------------------------------------------------------- AC1 / AC2
def test_ac1_ac2_move_then_publish_switches_all_views(client: TestClient, seeded: dict, staff: dict) -> None:
    """AC1 发布前：草稿移动，公开页仍是旧安排。
    AC2 发布后：四处视图同版本、原时段空、新时段唯一、第一天不变。
    """
    event_id = seeded["event_id"]
    eid = seeded["moved_id"]

    before_all = agenda(client, event_id)
    v1 = before_all["version"]
    assert v1["label"] == "v1"
    assert before_all["session_count"] == 12

    day1_before = agenda(client, event_id, seeded["start"])
    day2_before = agenda(client, event_id, seeded["middle"])
    moved_before = find(day2_before["sessions"], "产品分论坛：新版本能力")
    assert moved_before, "第二天下午的环节应在第二天"
    assert moved_before[0]["area"]["name"] == "主会场"
    assert moved_before[0]["time_label"] == "13:30–15:00"

    # 草稿：移到第三天 15:45–17:00，换到分会场A
    resp = client.patch(
        "/api/admin/sessions/" + eid,
        headers=staff,
        json={
            "day": seeded["last"],
            "area_id": seeded["area_a"],
            "start_at": seeded["last"] + "T07:45:00Z",
            "end_at": seeded["last"] + "T09:00:00Z",
        },
    )
    assert resp.status_code == 200, resp.text

    draft = client.get("/api/admin/events/" + event_id + "/draft", headers=staff).json()
    assert draft["dirty"] is True
    assert any(c["kind"] == "edited" for c in draft["changes"])
    assert draft["published_version"]["label"] == "v1"

    # 发布前公开页仍是旧安排
    still_old = agenda(client, event_id, seeded["middle"])
    assert find(still_old["sessions"], "产品分论坛：新版本能力"), "发布前公开页不应变化"
    assert still_old["version"]["label"] == "v1"
    assert find(agenda(client, event_id, seeded["last"])["sessions"], "产品分论坛：新版本能力") == []

    # 发布
    resp = client.post("/api/admin/events/" + event_id + "/agenda/publish", headers=staff, json={"actor": "活动负责人", "note": "验收：移动第二天下午环节"})
    assert resp.status_code == 200, resp.text
    published = resp.json()
    assert published["ok"] is True
    assert published["version"]["label"] == "v2"

    # 总议程：新时段只出现一次
    allv2 = agenda(client, event_id)
    assert allv2["version"]["label"] == "v2"
    moved_hits = find(allv2["sessions"], "产品分论坛：新版本能力")
    assert len(moved_hits) == 1
    assert moved_hits[0]["date"] == seeded["last"]
    assert moved_hits[0]["time_label"] == "15:45–17:00"
    assert moved_hits[0]["area"]["name"] == "分会场A"

    # 第二天：原时段清空
    day2 = agenda(client, event_id, seeded["middle"])
    assert find(day2["sessions"], "产品分论坛：新版本能力") == []
    assert all(s["time_label"] != "13:30–15:00" for s in day2["sessions"])

    # 第三天：新时段出现
    day3 = agenda(client, event_id, seeded["last"])
    hits3 = find(day3["sessions"], "产品分论坛：新版本能力")
    assert len(hits3) == 1 and hits3[0]["time_label"] == "15:45–17:00"

    # 手机执行表：同一版本号、同一更新时间、同一时间与场区
    exec_day3 = agenda(client, event_id, seeded["last"], exec_view=True)
    assert exec_day3["version"] == day3["version"] == allv2["version"]
    assert exec_day3["version"]["published_at"] == exec_day3["version"]["published_at"]
    exec_hits = find(exec_day3["sessions"], "产品分论坛：新版本能力")
    assert len(exec_hits) == 1
    assert exec_hits[0]["time_label"] == "15:45–17:00"
    assert exec_hits[0]["area"]["name"] == "分会场A"

    # 第一天不变
    day1_after = agenda(client, event_id, seeded["start"])
    assert [(s["id"], s["time_label"]) for s in day1_after["sessions"]] == [
        (s["id"], s["time_label"]) for s in day1_before["sessions"]
    ]


# ---------------------------------------------------------------- AC3
def test_ac3_conflict_blocks_publish(client: TestClient, seeded: dict, staff: dict) -> None:
    """AC3：冲突时发布被拒，返回 409 + 冲突清单；页面据此展示。"""
    event_id = seeded["event_id"]
    day1 = seeded["start"]
    sessions = agenda(client, event_id, day1)["sessions"]
    victim = find(sessions, "客户案例分享：海拓集团")[0]
    original_start = victim["start_at"]
    original_end = victim["end_at"]

    # 草稿：把 15:15 的案例分享挪到 09:00，与开幕致辞同场区重叠
    resp = client.patch(
        "/api/admin/sessions/" + victim["id"],
        headers=staff,
        json={"day": day1, "start_at": day1 + "T01:00:00Z", "end_at": day1 + "T02:00:00Z"},
    )
    assert resp.status_code == 200, resp.text

    check = client.post("/api/admin/events/" + event_id + "/agenda/validate", headers=staff)
    assert check.status_code == 200
    body = check.json()
    assert body["ok"] is False
    assert any(c["type"] in {"area_overlap", "duplicate_slot"} for c in body["conflicts"])

    resp = client.post("/api/admin/events/" + event_id + "/agenda/publish", headers=staff, json={"actor": "活动负责人"})
    assert resp.status_code == 409, resp.text
    conflict = resp.json()
    assert conflict["code"] == "publish_conflict"
    assert conflict["conflict_count"] >= 1
    assert conflict["conflicts"], "必须返回冲突清单"
    assert any("重叠" in c["message"] for c in conflict["conflicts"])
    # 版本没有被推进
    assert agenda(client, event_id)["version"]["label"] == "v1"

    # 还原草稿，供后续用例读取 v2
    resp = client.patch(
        "/api/admin/sessions/" + victim["id"],
        headers=staff,
        json={"day": day1, "start_at": original_start, "end_at": original_end},
    )
    assert resp.status_code == 200, resp.text


# ---------------------------------------------------------------- AC4
def test_ac4_public_and_exec_have_different_fields(client: TestClient, seeded: dict, exec_headers: dict) -> None:
    """AC4：公开页只出现已确认且可公开嘉宾，无主持/负责人/设备；执行表有这些。"""
    event_id = seeded["event_id"]
    public = agenda(client, event_id)
    blob = json.dumps(public, ensure_ascii=False)
    assert "何嘉" not in blob, "未公开嘉宾不得出现在公开页"
    assert "周颖" not in blob, "未确认嘉宾不得出现在公开页"
    assert "林可" not in blob, "主持人不进公开页"
    assert "张涛" not in blob, "负责人的名字不进公开页"
    sample = public["sessions"][0]
    for forbidden in ("host_text", "owner_name", "equipment_notes", "prep_notes", "status"):
        assert forbidden not in sample
    keynotes = find(public["sessions"], "主题演讲：年度产品路线图")
    assert keynotes and keynotes[0]["guests"][0]["name"] == "陈默"

    exec_day1 = agenda(client, event_id, seeded["start"], exec_view=True)
    sample = exec_day1["sessions"][0]
    assert sample["host_text"] and "林可" in sample["host_text"]
    assert sample["owner_name"] and "张涛" in sample["owner_name"]
    assert sample["equipment_notes"]
    assert any(s["status"] == "tentative" for s in agenda(client, event_id, seeded["middle"], exec_view=True)["sessions"])

    # 闭门会只在执行表里出现
    mid_public = agenda(client, event_id, seeded["middle"])
    assert find(mid_public["sessions"], "星野渠道闭门会") == []
    mid_exec = agenda(client, event_id, seeded["middle"], exec_view=True)
    closed = find(mid_exec["sessions"], "星野渠道闭门会")
    assert closed and closed[0]["owner_name"]


# ---------------------------------------------------------------- AC5
def test_ac5_partner_summary_is_scoped_and_token_gated(client: TestClient, seeded: dict, staff: dict) -> None:
    """AC5：合作方摘要只含本方环节；令牌无效/撤回时不返回内容。"""
    event_id = seeded["event_id"]
    resp = client.post(
        "/api/admin/events/" + event_id + "/partner-links",
        headers=staff,
        json={"cooperation_id": seeded["coop_a"], "audience": "云启科技", "ttl_hours": 24},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["token"]

    resp = client.get("/api/partner/" + token)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["cooperation"]["name"] == "云启科技"
    titles = [s["title"] for s in body["sessions"]]
    assert titles, "甲的合作环节不能为空"
    assert "合作伙伴专场：云启科技" in titles
    assert "生态伙伴签约仪式" in titles
    assert "星野渠道闭门会" not in titles
    assert "主题演讲：年度产品路线图" not in titles
    assert all(s["cooperation_id"] == seeded["coop_a"] for s in body["sessions"])
    assert body["version"]["label"] == "v1"

    # 无效令牌：404 且不返回内容
    bad = client.get("/api/partner/not-a-real-token")
    assert bad.status_code == 404
    assert bad.content == b""

    # 撤回后立即失效
    links = client.get("/api/admin/events/" + event_id + "/partner-links", headers=staff).json()["items"]
    link_id = [i["id"] for i in links if i["token"] == token][0]
    revoke = client.post("/api/admin/partner-links/" + link_id + "/revoke", headers=staff)
    assert revoke.status_code == 200
    after = client.get("/api/partner/" + token)
    assert after.status_code == 404 and after.content == b""


# ---------------------------------------------------------------- AC6
def test_ac6_exports_carry_version_and_content(client: TestClient, seeded: dict, staff: dict) -> None:
    """AC6：xlsx/PDF 标明版本号；v1 与 v2 内容不同。"""
    from openpyxl import load_workbook

    event_id = seeded["event_id"]
    # 自己造一个 v2：把第二天下午的圆桌挪到第三天 15:45 并发布
    day2 = agenda(client, event_id, seeded["middle"])["sessions"]
    target = find(day2, "圆桌：交付与服务的确定性")[0]
    resp = client.patch(
        "/api/admin/sessions/" + target["id"],
        headers=staff,
        json={
            "day": seeded["last"],
            "area_id": seeded["area_a"],
            "start_at": seeded["last"] + "T07:45:00Z",
            "end_at": seeded["last"] + "T09:00:00Z",
        },
    )
    assert resp.status_code == 200, resp.text
    resp = client.post("/api/admin/events/" + event_id + "/agenda/publish", headers=staff, json={"actor": "活动负责人"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["version"]["label"] == "v2"

    x2 = client.get("/api/admin/events/" + event_id + "/export?format=xlsx&version=latest", headers=staff)
    assert x2.status_code == 200
    assert x2.headers["content-type"].startswith("application/vnd.openxmlformats")
    wb = load_workbook(io.BytesIO(x2.content))
    ws = wb.active
    assert "v2" in str(ws["A1"].value), ws["A1"].value
    rows2 = " ".join(str(c.value) for row in ws.iter_rows() for c in row if c.value)
    assert "12月18日 15:45–17:00 分会场A 圆桌：交付与服务的确定性" in rows2
    assert "12月17日 15:15–16:30 分会场A 圆桌" not in rows2

    x1 = client.get("/api/admin/events/" + event_id + "/export?format=xlsx&version=1", headers=staff)
    wb1 = load_workbook(io.BytesIO(x1.content))
    ws1 = wb1.active
    assert "v1" in str(ws1["A1"].value)
    rows1 = " ".join(str(c.value) for row in ws1.iter_rows() for c in row if c.value)
    assert "12月17日 15:15–16:30 分会场A 圆桌：交付与服务的确定性" in rows1
    assert "12月18日 15:45–17:00 分会场A 圆桌" not in rows1

    # Chromium 打印在 pytest 主线程直接跑（TestClient 的工作线程不适合起浏览器）
    import uuid as _uuid

    from app.db import SessionLocal
    from app.models import Event as EventModel
    from app.services.export import render_pdf
    from app.services.snapshot import current_version

    with SessionLocal() as db:
        event_row = db.get(EventModel, _uuid.UUID(event_id))
        version_row = current_version(db, event_row)
        pdf_bytes = render_pdf(version_row.snapshot, event_row.timezone)
    assert pdf_bytes[:4] == b"%PDF"
    assert len(pdf_bytes) > 20000
    import fitz

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    text = "\n".join(page.get_text() for page in doc)
    assert "v2" in text
    assert "15:45–17:00" in text
    assert "圆桌：交付与服务的确定性" in text
    doc.close()


# ---------------------------------------------------------------- AC7
def test_ac7_entry_page_rules_and_preview(client: TestClient, seeded: dict, staff: dict) -> None:
    """AC7：六项信息落位；过期/停用不展示；替换后展示新群名与二维码；后台可预览。"""
    event_id = seeded["event_id"]
    page = client.get("/api/public/events/" + event_id + "/entry")
    assert page.status_code == 200
    body = page.json()
    ev = body["event"]
    for field in ("name", "time_label", "address", "registration_method", "audience", "arrival_tips"):
        assert ev[field], field
    labels = [e["label"] for e in body["entries"]]
    assert "2026 秋季产品大会 · 参会者群" in labels
    assert "2025 秋季大会 · 往届群" not in labels, "过期入口不展示"
    assert "媒体接待群（已停用）" not in labels, "停用入口不展示"
    assert all(e["active"] for e in body["entries"])

    entry = [e for e in body["entries"] if e["label"].startswith("2026")][0]
    old_qr = entry["qr"]["url"]
    assert old_qr and "qr-main-group" in old_qr

    resp = client.post(
        "/api/admin/entries/" + entry["id"] + "/replace",
        headers=staff,
        json={"label": "2026 秋季产品大会 · 2 群（新）", "qr_asset_id": "qr-main-group-v2", "qr_asset_version": "3", "open_method": "qr_code", "actor": "运营"},
    )
    assert resp.status_code == 200, resp.text
    replaced = resp.json()["entry"]
    assert replaced["label"] == "2026 秋季产品大会 · 2 群（新）"
    assert replaced["qr"]["asset_id"] == "qr-main-group-v2" and replaced["qr"]["version"] == "3"

    page2 = client.get("/api/public/events/" + event_id + "/entry").json()
    labels2 = [e["label"] for e in page2["entries"]]
    assert "2026 秋季产品大会 · 2 群（新）" in labels2
    assert "2026 秋季产品大会 · 参会者群" not in labels2

    qr = client.get(replaced["qr"]["url"])
    assert qr.status_code == 200
    assert qr.content[:8] == b"\x89PNG\r\n\x1a\n"

    # 后台预览：未上线/已停用也能看，且标记 preview
    media = [e for e in client.get("/api/admin/events/" + event_id + "/entries", headers=staff).json()["entries"] if e["label"].startswith("媒体")]
    assert media and media[0]["active"] is False
    preview = client.get(
        "/api/admin/events/" + event_id + "/entry-preview?entry_id=" + media[0]["id"], headers=staff
    )
    assert preview.status_code == 200
    pv = preview.json()
    assert pv["preview"] is True
    assert [e["label"] for e in pv["entries"]] == ["媒体接待群（已停用）"]

    # 停用当前入口后公开页不再出现
    resp = client.post("/api/admin/entries/" + replaced["id"] + "/disable", headers=staff)
    assert resp.status_code == 200
    labels3 = [e["label"] for e in client.get("/api/public/events/" + event_id + "/entry").json()["entries"]]
    assert labels3 == []


# ---------------------------------------------------------------- 鉴权反向
def test_auth_guard(client: TestClient, seeded: dict) -> None:
    """执行表与后台都是「需登录」；公开面与入口页不需要。"""
    event_id = seeded["event_id"]
    assert client.get("/api/exec/events/" + event_id + "/agenda").status_code == 401
    assert client.get("/api/admin/events/" + event_id + "/draft").status_code == 401
    assert client.get("/api/public/events/" + event_id + "/agenda").status_code == 200
    assert client.get("/api/public/events/" + event_id + "/entry").status_code == 200
    login = client.post("/api/auth/exec/login", json={"pin": settings.exec_pin})
    assert login.status_code == 200 and login.json()["token"] == settings.exec_token
    bad = client.post("/api/auth/exec/login", json={"pin": "000000"})
    assert bad.status_code == 401


# ---------------------------------------------------------------- AC8
def test_ac8_mobile_frontend_built(client: TestClient) -> None:
    """AC8：375 宽页面来自已构建前端；截图见 docs/screenshots。"""
    from pathlib import Path

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist" / "index.html"
    if not dist.exists():
        pytest.skip("前端未构建，先执行 pnpm build")
    html = dist.read_text(encoding="utf-8")
    assert "viewport" in html
    shots = Path(__file__).resolve().parents[2] / "docs" / "screenshots"
    assert (shots / "mobile-public-375.png").exists(), "缺少 375 宽公开页截图"
    assert (shots / "mobile-exec-375.png").exists()
    assert (shots / "mobile-entry-375.png").exists()
