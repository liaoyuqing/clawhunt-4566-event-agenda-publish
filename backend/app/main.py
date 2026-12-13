"""FastAPI 应用入口：API + 前端构建产物（单端口交付，便于验收机一条命令跑起来）。"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .routers import admin, auth, exec as exec_router, partner, public
from .services.snapshot import NotFound, PublishConflict
from .services.validate import ValidatorUnavailable

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

app = FastAPI(
    title="EVT-04 线下活动管理系统 · 议程发布与多端视图",
    version="1.0.0",
    description="发布版本冻结快照，公开页/执行表/合作方摘要/导出同源同版本。",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(public.router)
app.include_router(exec_router.router)
app.include_router(partner.router)
app.include_router(auth.router)
app.include_router(admin.router)


@app.exception_handler(NotFound)
async def not_found_handler(request: Request, exc: NotFound) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc), "code": "not_found"})


@app.exception_handler(PublishConflict)
async def conflict_handler(request: Request, exc: PublishConflict) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "detail": str(exc),
            "code": "publish_conflict",
            "conflict_count": len(exc.conflicts),
            "conflicts": exc.conflicts,
        },
    )


@app.exception_handler(ValidatorUnavailable)
async def validator_handler(request: Request, exc: ValidatorUnavailable) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": str(exc), "code": "validator_unavailable"},
    )


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "service": "evt04-agenda",
        "schema": settings.app_schema,
        "timezone": settings.default_timezone,
        "frontend_built": (DIST / "index.html").exists(),
    }


if (DIST / "index.html").exists():
    if (DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> FileResponse:
        candidate = (DIST / full_path).resolve()
        if full_path and candidate.is_file() and DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")
else:

    @app.get("/", include_in_schema=False)
    def no_frontend() -> dict:
        return {
            "detail": "前端尚未构建：在 frontend/ 执行 pnpm install && pnpm build",
            "api": "/docs",
        }
