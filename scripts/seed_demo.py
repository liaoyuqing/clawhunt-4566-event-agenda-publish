"""生成一套可直接验收的三天活动演示数据（可重复执行，先清后建）。

用法：
    python scripts/seed_demo.py            # 重建演示数据并发布 v1
    python scripts/seed_demo.py --keep     # 只补数据，不清空

数据刻意包含验收需要的边界：
- 第二天下午有一个环节（主会场 13:30-15:00），第三天下午空着一段（15:45-17:00 分会场A），
  用于验收「把第二天下午环节移到第三天下午并换场区」；
- 嘉宾里既有「已确认且可公开」，也有「未确认」和「不公开」的，公开页与执行表显示口径不同；
- 入口页有三个入口：一个在期、一个已过期、一个停用，用于验收隐藏规则。
"""
from __future__ import annotations

import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))
sys.path.insert(0, str(BASE_DIR / "backend"))

from sqlalchemy import delete, select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    Area,
    AuditLog,
    Cooperation,
    Entry,
    Event,
    PartnerLink,
    Person,
    PublishVersion,
    Session as SessionRow,
    SessionPerson,
)
from app.services.publish import publish  # noqa: E402

EVENT_CODE = "EVT-2026-1218"
TZ = timezone(timedelta(hours=8))


def at(day: date, hh: int, mm: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=TZ).astimezone(timezone.utc)


def main() -> None:
    keep = "--keep" in sys.argv
    today = datetime.now(TZ).date()
    start = today + timedelta(days=3)
    days = [start + timedelta(days=i) for i in range(3)]

    with SessionLocal() as db:
        existing = db.scalars(select(Event).where(Event.code == EVENT_CODE)).first()
        if existing is not None and not keep:
            _wipe(db, existing)
            db.flush()

        event = Event(
            code=EVENT_CODE,
            name="2026 秋季产品大会",
            theme="连接 · 落地 · 增长",
            timezone="Asia/Shanghai",
            start_date=days[0],
            end_date=days[2],
            venue_name="云启国际会议中心",
            address="上海市浦东新区海阳西路 88 号 3 号馆",
            registration_method="扫描入口页二维码加入参会者群，或在签到处出示报名手机号后四位领取胸牌。",
            audience="产品、研发、渠道与运营负责人；合作方每家限 3 人。",
            arrival_tips="建议提前 30 分钟到场，凭报名手机号后四位在 1 楼签到处换胸牌；自驾请停 B2 层 P3 区，地铁 2 号线海阳西路站 2 号口步行 6 分钟。",
            status="active",
            created_by="运营",
        )
        db.add(event)
        db.flush()

        main_hall = Area(event_id=event.id, name="主会场", code="MAIN", floor="3F", sort_order=1)
        hall_a = Area(event_id=event.id, name="分会场A", code="A", floor="3F", sort_order=2)
        hall_b = Area(event_id=event.id, name="分会场B", code="B", floor="4F", sort_order=3)
        db.add_all([main_hall, hall_a, hall_b])
        db.flush()

        coop_a = Cooperation(event_id=event.id, name="云启科技", level="战略", contact_name="甲方对接人 何嘉")
        coop_b = Cooperation(event_id=event.id, name="星野渠道", level="金牌", contact_name="乙方对接人 罗一")
        db.add_all([coop_a, coop_b])
        db.flush()

        guests = {
            "chen": Person(event_id=event.id, name="陈默", title="首席产品官", org="云启科技", category="guest", is_confirmed=True, is_public=True, sort_order=1),
            "zhou": Person(event_id=event.id, name="周颖", title="行业研究总监", org="远见咨询", category="guest", is_confirmed=False, is_public=True, sort_order=2),
            "he": Person(event_id=event.id, name="何嘉", title="生态合作负责人", org="云启科技", category="guest", is_confirmed=True, is_public=False, sort_order=3),
            "su": Person(event_id=event.id, name="苏晓", title="客户成功总监", org="海拓集团", category="guest", is_confirmed=True, is_public=True, sort_order=4),
        }
        host = Person(event_id=event.id, name="林可", title="品牌主持", org="云启科技", category="host", is_confirmed=True, is_public=True)
        owner1 = Person(event_id=event.id, name="张涛", title="会务负责人", org="云启科技", category="owner", is_confirmed=True, is_public=True)
        owner2 = Person(event_id=event.id, name="李岚", title="现场执行", org="云启科技", category="owner", is_confirmed=True, is_public=True)
        db.add_all([*guests.values(), host, owner1, owner2])
        db.flush()
        # 之后环节与嘉宾关系都用客户端生成的 UUID，避免每条一次往返

        def sess(
            day: date,
            start_h: int,
            start_m: int,
            end_h: int,
            end_m: int,
            area: Area,
            title: str,
            *,
            topic: str | None = None,
            kind: str = "talk",
            coop: Cooperation | None = None,
            host_text: str | None = "主持人 林可",
            owner: str | None = "张涛",
            equipment: str | None = None,
            prep: str | None = None,
            guest_keys: tuple[str, ...] = (),
            status: str = "confirmed",
            is_public: bool = True,
            sort: int = 0,
        ) -> SessionRow:
            row = SessionRow(
                id=uuid.uuid4(),
                event_id=event.id,
                day=day,
                start_at=at(day, start_h, start_m),
                end_at=at(day, end_h, end_m),
                area_id=area.id,
                title=title,
                topic=topic,
                kind=kind,
                cooperation_id=coop.id if coop else None,
                host_text=host_text,
                owner_name=owner,
                equipment_notes=equipment,
                prep_notes=prep,
                status=status,
                is_public=is_public,
                sort_order=sort,
                created_by="运营",
            )
            db.add(row)
            for idx, key in enumerate(guest_keys):
                db.add(
                    SessionPerson(
                        session_id=row.id, person_id=guests[key].id, role="guest", sort_order=idx
                    )
                )
            return row

        # 第一天：完整不动
        sess(days[0], 9, 0, 9, 30, main_hall, "签到与开幕致辞", kind="opening",
             host_text="主持人 林可", owner="张涛", equipment="主舞台无线麦 2 支、提词器、开场视频",
             prep="8:40 前完成开场视频彩排", sort=1)
        sess(days[0], 9, 30, 10, 30, main_hall, "主题演讲：年度产品路线图", kind="keynote",
             topic="从单点工具到一体化工作台", equipment="主舞台无线麦、翻页笔", prep="9:20 前投屏联调",
             guest_keys=("chen",), sort=2)
        sess(days[0], 10, 45, 12, 0, main_hall, "圆桌：渠道生态的下一站", kind="panel",
             topic="渠道政策、返点与联合方案", equipment="圆桌席位 4 个、手持麦 2 支",
             prep="确认嘉宾座次", guest_keys=("chen", "su"), sort=3)
        sess(days[0], 13, 30, 15, 0, hall_a, "工作坊：一线落地实践", kind="workshop",
             topic="30 人小班，自带电脑", equipment="投影、白板、30 张桌牌", prep="打印分组表",
             guest_keys=("su",), sort=4)
        sess(days[0], 15, 15, 16, 30, main_hall, "客户案例分享：海拓集团", kind="case",
             topic="三个月把审批时长压到 1/3", equipment="主舞台无线麦",
             guest_keys=("su",), sort=5)
        # 第二天：下午 13:30-15:00 的这个环节就是验收里要被移走的对象
        sess(days[1], 9, 0, 10, 15, main_hall, "行业趋势报告", kind="keynote",
             topic="2027 企业协同市场观察", equipment="主舞台无线麦、翻页笔", prep="投屏联调",
             guest_keys=("zhou",), sort=1)
        sess(days[1], 10, 30, 12, 0, hall_b, "合作伙伴专场：云启科技", kind="partner",
             topic="联合方案与联合交付", coop=coop_a, equipment="分会场B 投影、签约台",
             prep="摆放合作方易拉宝", guest_keys=("chen",), sort=2)
        moved = sess(days[1], 13, 30, 15, 0, main_hall, "产品分论坛：新版本能力", kind="forum",
             topic="新版工作台、自动化与开放接口", equipment="主舞台无线麦、演示机 1 台",
             prep="准备 15 分钟演示环境", guest_keys=("chen",), sort=3)
        sess(days[1], 15, 15, 16, 30, hall_a, "圆桌：交付与服务的确定性", kind="panel",
             topic="SLA、交付周期与客户成功", equipment="圆桌席位 4 个", guest_keys=("su",), sort=4)
        sess(days[1], 16, 45, 17, 30, hall_b, "星野渠道闭门会", kind="partner",
             topic="仅限渠道伙伴", coop=coop_b, equipment="闭门会签到表",
             guest_keys=("he",), status="tentative", is_public=False, sort=5)
        # 第三天：下午 15:45-17:00 刻意空着，供验收移入
        sess(days[2], 9, 0, 10, 30, main_hall, "技术专场：开放平台与集成", kind="tech",
             topic="API、Webhook 与私有化部署", equipment="主舞台无线麦、演示机 2 台",
             prep="私有化环境提前开通", guest_keys=("chen",), sort=1)
        sess(days[2], 10, 45, 12, 0, hall_b, "生态伙伴签约仪式", kind="signing",
             topic="云启科技 × 星野渠道", coop=coop_a, equipment="签约台、签约本、摄影位",
             prep="10:30 前完成签约台布置", guest_keys=("he",), sort=2)
        sess(days[2], 13, 30, 15, 30, main_hall, "闭幕演讲与抽奖", kind="closing",
             topic="下一届预告", equipment="主舞台无线麦、抽奖系统", prep="奖品清点",
             guest_keys=("chen", "su"), sort=3)

        entries = [
            Entry(event_id=event.id, channel_type="wechat_group", label="2026 秋季产品大会 · 参会者群",
                  open_method="qr_code", qr_asset_id="qr-main-group", qr_asset_version="1",
                  expired_at=days[2] + timedelta(days=30), sort_order=1, created_by="运营"),
            Entry(event_id=event.id, channel_type="wechat_group", label="2025 秋季大会 · 往届群",
                  open_method="qr_code", qr_asset_id="qr-2025-group", qr_asset_version="1",
                  expired_at=days[0] - timedelta(days=5), sort_order=2, created_by="运营"),
            Entry(event_id=event.id, channel_type="wechat_group", label="媒体接待群（已停用）",
                  open_method="qr_code", qr_asset_id="qr-media", qr_asset_version="2",
                  expired_at=None, enabled=False, sort_order=3, created_by="运营"),
        ]
        db.add_all(entries)
        db.flush()

        version = publish(db, event, "活动负责人", "演示数据初始发布")
        token = "partner-jia-" + uuid.uuid4().hex[:12]
        db.add(
            PartnerLink(
                event_id=event.id,
                token=token,
                version_id=version.id,
                cooperation_id=coop_a.id,
                audience="云启科技",
                expires_at=datetime.now(timezone.utc) + timedelta(days=14),
                created_by="运营",
            )
        )
        db.add(entry_audit := AuditLog(event_id=event.id, actor="运营", action="seed.demo", target_type="event", target_id=str(event.id), payload={"version_no": version.version_no}))
        db.commit()

        print("event_id      :", event.id)
        print("event_code    :", event.code)
        print("dates         :", days[0], "->", days[2])
        print("moved_session :", moved.id, moved.title)
        print("version       :", version.version_no, version.published_at.isoformat())
        print("partner_token :", token)
        print("PUBLISHED_EVENT_ID=" + str(event.id))


def _wipe(db, event: Event) -> None:
    coop_ids = [c.id for c in db.scalars(select(Cooperation).where(Cooperation.event_id == event.id)).all()]
    db.execute(delete(PartnerLink).where(PartnerLink.event_id == event.id))
    db.execute(delete(AuditLog).where(AuditLog.event_id == event.id))
    db.execute(delete(Entry).where(Entry.event_id == event.id))
    db.execute(delete(PublishVersion).where(PublishVersion.event_id == event.id))
    session_ids = [s.id for s in db.scalars(select(SessionRow).where(SessionRow.event_id == event.id)).all()]
    if session_ids:
        db.execute(delete(SessionPerson).where(SessionPerson.session_id.in_(session_ids)))
    db.execute(delete(SessionRow).where(SessionRow.event_id == event.id))
    db.execute(delete(Person).where(Person.event_id == event.id))
    db.execute(delete(Area).where(Area.event_id == event.id))
    for cid in coop_ids:
        db.execute(delete(Cooperation).where(Cooperation.id == cid))
    event.published_version_id = None
    db.flush()
    db.delete(event)
    db.flush()


if __name__ == "__main__":
    main()
