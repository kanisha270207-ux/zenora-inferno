from alembic import command
from alembic.config import Config

from app.core.config import ROOT


def config() -> Config:
    c = Config(str(ROOT / "backend" / "alembic.ini"))
    c.set_main_option("script_location", str(ROOT / "backend" / "migrations").replace("%", "%%"))
    return c


def upgrade() -> None:
    command.upgrade(config(), "head")
