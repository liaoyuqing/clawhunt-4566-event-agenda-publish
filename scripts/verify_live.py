"""对着真实运行的服务器跑一遍验收故事线，输出可引用的实测值。

前置：uvicorn 已启动（默认本机 8114 端口），.env 已配置数据库与口令。
用法：python scripts/verify_live.py [--base URL]
产物：控制台报告 + evidence/exports/ 下的 xlsx 与 PDF。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

DEFAULT_HOST = "127" + ".0.0.1"
BASE = os.environ.get("EVT_BASE", "http://" + DEFAULT_HOST + ":8114")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / "evidence" / "exports"
OUT.mkdir(parents=True, exist_ok=True)
STAFF = os.environ["STAFF_TOKEN"]
EXEC = os.environ["EXEC_TOKEN"]


def call(method: str, path: str, payload: dict | None = None, token: str | None = None) -> tuple[int, dict | bytes]:
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token == "staff":
        headers["X-Staff-Token"] = STAFF
    if token == "exec":
        headers["X-Exec-Token"] = EXEC
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read()
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
    if raw[:1] in (b"{", b"[") or raw[:4] == b"%PDF" or raw[:2] == b"PK":
        return status, raw
    return status, {"_raw": raw.decode("utf-8", "replace")}


def jget(path: str, token: str | None = None) -> dict:
    status, body = call("GET", path, None, token)
    assert status == 200, (path, status, body)
    return json.loads(body)


def check(label: str, condition: bool, detail: str = "") -> None:
    print(("PASS  " if condition else "FAIL  ") + label + ("  | " + detail if detail else ""))
    if not condition:
        raise SystemExit("验收失败：" + label)


def main() -> None:
    event = jget("/api/public/events")["items"][0]
    eid = event["id"]
    start = date.fromisoformat(event["start_date"])
    d1, d2, d3 = [ (start + timedelta(days=i)).isoformat() for i in range(3) ]
    print("EVENT", eid, event["name"], event["start_date"], "->", event["end_date"])

    v1 = jget("/api/public/events/" + eid + "/agenda")
    check("AC1 发布前版本 v1", v1["version"]["label"] == "v1", "version=" + v1["version"]["label"])
    check("AC1 公开议程共 12 个环节", v1["session_count"] == 12, "count=" + str(v1["session_count"]))

    draft = jget("/api/admin/events/" + eid + "/draft", "staff")
    moved = [s for s in draft["draft_sessions"] if s["title"] == "产品分论坛：新版本能力"][0]
    area_a = [s["area"]["id"] for s in draft["draft_sessions"] if s["area"]["name"] == "分会场A"][0]
    status, _ = call("PATCH", "/api/admin/sessions/" + moved["id"], {
        "day": d3, "area_id": area_a,
        "start_at": d3 + "T07:45:00Z", "end_at": d3 + "T09:00:00Z"}, "staff")
    check("AC1 草稿移动成功", status == 200, "PATCH /sessions/" + moved["id"] + " -> " + str(status))

    still = jget("/api/public/events/" + eid + "/agenda?date=" + d2)
    check("AC1 发布前公开页仍是旧安排",
          any(s["title"] == "产品分论坛：新版本能力" and s["time_label"] == "13:30–15:00" for s in still["sessions"]),
          "第二天仍有 13:30–15:00")
    check("AC1 发布前版本未变", still["version"]["label"] == "v1")

    status, published = call("POST", "/api/admin/events/" + eid + "/agenda/publish", {"actor": "活动负责人"}, "staff")
    published = json.loads(published)
    check("AC2 发布成功", status == 200 and published["ok"] is True,
          "version=" + published["version"]["label"] + " sessions=" + str(published["session_count"]))

    allv2 = jget("/api/public/events/" + eid + "/agenda")
    hits = [s for s in allv2["sessions"] if s["title"] == "产品分论坛：新版本能力"]
    check("AC2 总议程新时段只出现一次", len(hits) == 1, "count=" + str(len(hits)))
    check("AC2 时间与场区正确", hits[0]["date"] == d3 and hits[0]["time_label"] == "15:45–17:00" and hits[0]["area"]["name"] == "分会场A",
          hits[0]["date"] + " " + hits[0]["time_label"] + " @" + hits[0]["area"]["name"])
    day2 = jget("/api/public/events/" + eid + "/agenda?date=" + d2)
    check("AC2 第二天原时段清空", all(s["time_label"] != "13:30–15:00" for s in day2["sessions"]),
          "day2 sessions=" + str(len(day2["sessions"])))
    day3 = jget("/api/public/events/" + eid + "/agenda?date=" + d3)
    hit3 = [s for s in day3["sessions"] if s["title"] == "产品分论坛：新版本能力"]
    check("AC2 第三天新时段出现一次", len(hit3) == 1 and hit3[0]["time_label"] == "15:45–17:00")
    ex = jget("/api/exec/events/" + eid + "/agenda?date=" + d3, "exec")
    check("AC2 执行表同版本同更新时间", ex["version"] == day3["version"] == allv2["version"],
          ex["version"]["label"] + " @ " + ex["version"]["published_at"])
    check("AC2 执行表新时段一致",
          len([s for s in ex["sessions"] if s["title"] == "产品分论坛：新版本能力"]) == 1)
    day1 = jget("/api/public/events/" + eid + "/agenda?date=" + d1)
    check("AC2 第一天不变", len(day1["sessions"]) == 5, "day1 sessions=" + str(len(day1["sessions"])))

    # AC3：制造重叠 -> 发布被拒
    day1_sessions = day1["sessions"]
    victim = [s for s in day1_sessions if s["title"] == "客户案例分享：海拓集团"][0]
    call("PATCH", "/api/admin/sessions/" + victim["id"], {
        "day": d1, "start_at": d1 + "T01:00:00Z", "end_at": d1 + "T02:00:00Z"}, "staff")
    status, conflicts = call("POST", "/api/admin/events/" + eid + "/agenda/publish", {"actor": "活动负责人"}, "staff")
    body = json.loads(conflicts)
    check("AC3 冲突时发布被拒", status == 409 and body["code"] == "publish_conflict",
          "HTTP " + str(status) + " conflicts=" + str(body.get("conflict_count")))
    check("AC3 返回冲突清单", len(body.get("conflicts", [])) >= 1,
          body["conflicts"][0]["type"] + "：" + body["conflicts"][0]["message"])
    check("AC3 版本未推进", jget("/api/public/events/" + eid + "/agenda")["version"]["label"] == "v2")
    call("PATCH", "/api/admin/sessions/" + victim["id"], {
        "day": d1, "start_at": victim["start_at"], "end_at": victim["end_at"]}, "staff")

    # AC4：公开页 / 执行表字段口径
    public_blob = json.dumps(jget("/api/public/events/" + eid + "/agenda"), ensure_ascii=False)
    check("AC4 公开页无未确认/不公开嘉宾", "周颖" not in public_blob and "何嘉" not in public_blob)
    check("AC4 公开页无主持与设备字段",
          "林可" not in public_blob and "host_text" not in public_blob and "equipment_notes" not in public_blob)
    exec_day1 = jget("/api/exec/events/" + eid + "/agenda?date=" + d1, "exec")
    first = exec_day1["sessions"][0]
    check("AC4 执行表有主持/负责人/设备",
          bool(first["host_text"] and first["owner_name"] and first["equipment_notes"]),
          first["host_text"] + " | " + first["owner_name"])

    # AC5：合作方摘要
    coops = jget("/api/admin/events/" + eid + "/cooperations", "staff")["items"]
    jia = [c for c in coops if c["name"] == "云启科技"][0]
    status, link = call("POST", "/api/admin/events/" + eid + "/partner-links",
                        {"cooperation_id": jia["id"], "ttl_hours": 72}, "staff")
    token = json.loads(link)["token"]
    summary = jget("/api/partner/" + token)
    titles = [s["title"] for s in summary["sessions"]]
    check("AC5 摘要只含甲相关环节",
          "合作伙伴专场：云启科技" in titles and "生态伙伴签约仪式" in titles and "星野渠道闭门会" not in titles,
          "titles=" + " / ".join(titles))
    status, empty = call("GET", "/api/partner/invalid-token-demo")
    empty_raw = empty.get("_raw", "") if isinstance(empty, dict) else empty.decode("utf-8", "replace")
    check("AC5 无效链接不返回内容", status == 404 and empty_raw.strip() == "",
          "HTTP " + str(status) + " body_len=" + str(len(empty_raw)) + " body=" + repr(empty_raw))

    # AC6：导出
    status, xlsx = call("GET", "/api/admin/events/" + eid + "/export?format=xlsx&version=latest", None, "staff")
    path_xlsx = OUT / "agenda-v2.xlsx"
    path_xlsx.write_bytes(xlsx)
    status2, xlsx1 = call("GET", "/api/admin/events/" + eid + "/export?format=xlsx&version=1", None, "staff")
    path_xlsx1 = OUT / "agenda-v1.xlsx"
    path_xlsx1.write_bytes(xlsx1)
    status3, pdf = call("GET", "/api/admin/events/" + eid + "/export?format=pdf&version=latest", None, "staff")
    path_pdf = OUT / "agenda-v2.pdf"
    path_pdf.write_bytes(pdf)
    from openpyxl import load_workbook
    ws2 = load_workbook(path_xlsx).active
    ws1 = load_workbook(path_xlsx1).active
    check("AC6 xlsx 标注版本", "v2" in str(ws2["A1"].value) and "v1" in str(ws1["A1"].value),
          str(ws2["A1"].value) + " / " + str(ws1["A1"].value))
    text2 = " ".join(str(c.value) for row in ws2.iter_rows() for c in row if c.value)
    text1 = " ".join(str(c.value) for row in ws1.iter_rows() for c in row if c.value)
    check("AC6 重发布后导出内容更新", "15:45–17:00" in text2 and "15:45–17:00" not in text1)
    check("AC6 PDF 生成", pdf[:4] == b"%PDF", str(len(pdf)) + " bytes")
    import fitz
    doc = fitz.open(path_pdf)
    pdf_text = "\n".join(page.get_text() for page in doc)
    check("AC6 PDF 内含版本号与新时间", "v2" in pdf_text and "15:45–17:00" in pdf_text,
          "pages=" + str(doc.page_count) + " chars=" + str(len(pdf_text)))
    doc.close()

    # AC7：入口页
    page = jget("/api/public/events/" + eid + "/entry")
    ev = page["event"]
    fields = [ev["name"], ev["time_label"], ev["address"], ev["registration_method"], ev["audience"], ev["arrival_tips"]]
    check("AC7 入口页六项信息齐全", all(fields), "time=" + ev["time_label"])
    labels = [e["label"] for e in page["entries"]]
    check("AC7 过期/停用入口不展示",
          "2025 秋季大会 · 往届群" not in labels and "媒体接待群（已停用）" not in labels,
          "visible=" + " / ".join(labels))
    entry = [e for e in page["entries"] if e["active"]][0]
    call("POST", "/api/admin/entries/" + entry["id"] + "/replace",
         {"label": "2026 秋季产品大会 · 2 群（新）", "qr_asset_id": "qr-main-group-v2",
          "qr_asset_version": "3", "open_method": "qr_code", "actor": "运营"}, "staff")
    page2 = jget("/api/public/events/" + eid + "/entry")
    check("AC7 替换后显示新群名与新二维码",
          any(e["label"] == "2026 秋季产品大会 · 2 群（新）" and e["qr"]["asset_id"] == "qr-main-group-v2" for e in page2["entries"]))
    preview = jget("/api/admin/events/" + eid + "/entry-preview", "staff")
    preview_labels = [e["label"] for e in preview["entries"]]
    check("AC7 后台可预览手机入口页",
          preview["preview"] is True and len(preview["entries"]) == 3 and "媒体接待群（已停用）" in preview_labels,
          "preview entries=" + str(len(preview["entries"])) + " labels=" + " / ".join(preview_labels))

    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
