"""Programmatic Alembic upgrade (used on startup when AUTO_MIGRATE=true and by `python -m app.database.migrate`)."""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config

from alembic import command
from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]


def alembic_config(url: str | None = None) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", (url or get_settings().DATABASE_URL).replace("%", "%%"))
    return cfg


def upgrade_head(url: str | None = None, *, keep_app_logging: bool = False) -> None:
    """Upgrade to head. Pass keep_app_logging=True from the app: otherwise alembic.ini's logging
    config replaces the app's handlers and sets the root level to WARNING, hiding every INFO log."""
    cfg = alembic_config(url)
    if keep_app_logging:
        cfg.attributes["skip_logging"] = True
    command.upgrade(cfg, "head")


if __name__ == "__main__":
    upgrade_head()
    print("Database migrated to head")
