"""运行配置：全部来自环境变量或 .env，仓库内不保存任何真实口令。"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(REPO_ROOT / "backend" / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = ""
    app_schema: str = "evt4566"
    exec_token: str = ""
    staff_token: str = ""
    exec_pin: str = "246810"
    staff_pin: str = "135790"
    evt03_validate_url: str = ""
    evt09_token_url: str = ""
    font_path: str = str(REPO_ROOT / "backend" / "fonts" / "NotoSansSC-Regular.ttf")
    default_timezone: str = "Asia/Shanghai"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
