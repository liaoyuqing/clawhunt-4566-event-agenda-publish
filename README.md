# EVT-04 议程发布与多端视图（clawhunt-4566-event-agenda-publish）

线下活动管理系统的「议程发布 + 多端视图」切片：把草稿排期发布成**冻结版本**，参与者公开页、手机现场执行表、合作方摘要、当日汇总接口、xlsx/PDF 导出全部读同一份发布快照，因此任何一端的版本号、发布时间、时间与场区永远一致；草稿改动在发布前不影响任何对外页面。

## 1. 技术栈

- 后端：Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16（psycopg 3）
- 前端：React 18 + TypeScript + Vite，界面文字简体中文，手机竖屏（375 宽）优先
- 导出：xlsx 用 openpyxl；PDF 用 Chromium 打印（仓库内自带 Noto Sans SC，验收机无需安装中文字体）
- 测试：pytest + FastAPI TestClient，全部打真实 PostgreSQL 16，不用 SQLite

## 2. 目录

    backend/app/             FastAPI 应用（config/db/models/schemas/auth + services + routers）
    backend/app/services/    快照、校验、发布、导出、入口、合作方、二维码、审计
    backend/alembic/         迁移（初始迁移含全部表，schema = evt4566）
    backend/tests/           AC1–AC8 集成测试（每个用例独立重建演示数据）
    backend/fonts/           Noto Sans SC（PDF 嵌入用，OFL 许可见 NOTICE）
    frontend/src/            React 页面：公开页 / 手机首页 / 执行表 / 入口页 / 合作方摘要 / 后台
    scripts/seed_demo.py     演示数据（三天活动、三天议程、入口、合作方链接）
    scripts/verify_live.py   对运行中的服务跑一遍验收故事线，打印实测值
    scripts/screenshots.py   Playwright 375x812 截图，输出到 docs/screenshots
    docs/screenshots/        375 宽截图（公开页、第二天、第三天、执行表、入口页、首页、合作方）
    docs/checks/             校验输出（pytest、前端构建、浏览器 console）

## 3. 运行

### 3.1 数据库

需要一个 PostgreSQL 16 实例。本单所有对象都放在独立 schema `evt4566`，迁移会自动 `CREATE SCHEMA IF NOT EXISTS evt4566` 并把 `alembic_version` 也放进该 schema，不会污染 public。

### 3.2 后端

    python -m venv .venv                 # 或用共享依赖池
    .venv/Scripts/pip install -r requirements.txt
    copy .env.example .env               # 填 DATABASE_URL / 口令
    alembic upgrade head                 # 建表（schema evt4566）
    python scripts/seed_demo.py          # 三天演示活动 + 发布 v1
    uvicorn app.main:app --app-dir backend --port 8114

`.env` 必填项：`DATABASE_URL`（写法：postgresql+psycopg 驱动 + 用户名/口令/主机/端口/库名，按你的实例填写）、`EXEC_TOKEN`、`STAFF_TOKEN`；可选 `EVT03_VALIDATE_URL`、`EVT09_TOKEN_URL`、`EXEC_PIN`、`STAFF_PIN`。仓库内不含任何真实口令，`.env` 已被 .gitignore 忽略。

### 3.3 前端

    cd frontend
    pnpm install --frozen-lockfile --config.dangerouslyAllowAllBuilds=true   # pnpm 11 默认拦截依赖安装脚本，需放行 esbuild
    pnpm run build                   # 产物 frontend/dist，后端会自动托管（单端口即可验收）

开发期可 `pnpm dev`（默认 5174），接口走同源代理时直接在浏览器打开对应路径。

## 4. 页面与接口

| 路径 | 说明 | 是否需要登录 |
| --- | --- | --- |
| `/p/{event_id}` | 参与者公开页：总议程/按天切换，只含已确认且可公开嘉宾 | 否 |
| `/m/{event_id}` | 手机首页：完整议程、入群入口、执行表三个入口 | 否 |
| `/entry/{event_id}` | 入口页：名称/时间/地址/报名方式/适用人群/到场提示 + 在期入群二维码 | 否 |
| `/exec/{event_id}` | 手机执行表：主持、负责人、设备提醒、准备事项、当前/下一环节，60 秒自动刷新 | 现场口令 |
| `/partner/{token}` | 合作方摘要：只含本方环节 | 定向链接令牌 |
| `/admin` | 后台：发布中心、版本历史、草稿差异、冲突清单、导出、入口登记与手机预览、合作方链接 | 管理口令 |

主要 API（前缀 `/api`）：

- `GET /public/events`、`GET /public/events/{id}`、`GET /public/events/{id}/agenda?date=`、`GET /public/events/{id}/summary?date=`、`GET /public/events/{id}/entry`
- `GET /exec/events/{id}/agenda?date=&focus=`（`X-Exec-Token`）
- `GET /partner/{token}`（无效/撤回/过期统一 404 空 body）
- `GET /admin/events/{id}/draft`、`POST /admin/events/{id}/agenda/validate`、`POST /admin/events/{id}/agenda/publish`、`GET /admin/events/{id}/versions`、`GET /admin/events/{id}/audit`
- `PATCH /admin/sessions/{session_id}`（移动日期/时段/场区）
- `GET|POST /admin/events/{id}/entries`、`PATCH /admin/entries/{id}`、`POST /admin/entries/{id}/disable`、`POST /admin/entries/{id}/replace`、`GET /admin/events/{id}/entry-preview`
- `GET|POST /admin/events/{id}/partner-links`、`POST /admin/partner-links/{id}/revoke`
- `GET /admin/events/{id}/export?format=xlsx|pdf&version=latest|{n}`

## 5. 发布语义（为什么各端不会打架）

1. 草稿改动只写 `session` / `entry` 等业务表，不动 `publish_version`；
2. 发布 = 一个事务：校验 → 生成快照（场区、时间文案、嘉宾名单都在此刻算定）→ 写 `publish_version` 行 → 移动 `event.published_version_id` → 写审计；
3. 冲突时抛 409，事务不落版本行，指针不动，各端继续停在上一版；
4. 公开页 / 执行表 / 汇总 / 导出 / 合作方摘要都只读快照，不读草稿、不缓存文件。

## 6. 与其他 EVT 工单的对接点

| 工单 | 对接方式 | 本仓实现 |
| --- | --- | --- |
| EVT-01 日程汇总 | `GET /api/public/events/{id}/summary?date=&for=day` 返回当日环节、当前/下一环节 id、场区数 | `services/snapshot.py::summary_day` |
| EVT-03 议程校验 | 设置 `EVT03_VALIDATE_URL` 时 POST `{event_id, event:{start_date,end_date,timezone}, sessions:[...]}`，返回 `{conflicts:[...]}` | `services/validate.py::remote_conflicts`，服务不可用时 fail-closed |
| EVT-05 现场核验 | 执行表返回 `deep_link`（`/exec/{id}?date=&focus=`）可直接定位环节；`focus` 参数高亮并滚动 | `services/snapshot.py::exec_agenda` + `frontend/src/pages/ExecPage.tsx` |
| EVT-09 鉴权/定向链接 | 设置 `EVT09_TOKEN_URL` 时先 POST `{token}` 校验 `{valid:true}`；未配置则退回本地 `partner_link` 表 | `services/partner.py::remote_check` |
| 素材/二维码 | 入口存 `qr_asset_id + qr_asset_version`，图片走 `GET /api/public/assets/qr/{asset_id}.png?v={version}`，替换即换图 | `services/qr.py`（演示用确定性图案，生产替换为素材服务地址） |

### 接口桩（没有外部依赖也能完整验收）

- 校验服务：未配置 `EVT03_VALIDATE_URL` 时只用内置规则（场区重叠、日期越界、日期与当地时间不一致、缺负责人、时长非法、重复时段）；
- 定向链接：未配置 `EVT09_TOKEN_URL` 时只用本地 token 表，撤回/过期/不存在都给 404 空 body；
- 登录：`POST /api/auth/{exec,staff}/login` 用 `EXEC_PIN` / `STAFF_PIN` 换 `EXEC_TOKEN` / `STAFF_TOKEN`，真实权限由 EVT-09 接管；
- 二维码图片：`services/qr.py` 生成确定性占位图案（同素材同版本图案稳定），接入素材服务后替换该函数即可。

## 7. 测试与验证

后端集成测试（真实 PostgreSQL 16，schema evt4566，每个用例先重建演示数据，用例之间互不依赖）：

    pytest backend/tests -q

对运行中的服务跑完整验收故事线（会移动环节、发布 v2、制造并修复冲突、替换入口、导出文件）：

    set EVT_BASE=http://<你的主机>:8114
    set STAFF_TOKEN=<管理令牌>
    set EXEC_TOKEN=<现场令牌>
    python scripts/verify_live.py

375 宽截图：

    python scripts/screenshots.py

截图与校验输出在 `docs/screenshots/`、`docs/checks/`。

## 8. 已知边界

- 二维码是占位图案（见上），真实活动需接素材服务；
- 登录桩用固定令牌，生产由 EVT-09 替换；
- 导出 PDF 依赖本机 Chromium（Playwright 自带），只用于后台导出，不影响公开页；
- 快照是不可变数据：要改已发布内容必须再发布一版，这是本单刻意选择的口径（审计可追溯）。
