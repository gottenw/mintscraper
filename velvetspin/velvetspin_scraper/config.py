from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .markets import MarketFilter

BASE_URL = "https://velvetspin.fun"
API_PREFIX = "/sports-native-api/api/v2"

FOOTBALL_SPORT_ID = 66
FOOTBALL_SPORT_NAME = "Futebol"

PAGE_SIZE = 40
DEFAULT_CONCURRENCY = 4
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_ROUNDS = 5
DEFAULT_RETRY_DELAY = 10.0
MAX_RETRY_DELAY = 30.0

PATH_EVENTS = "/events"
PATH_EVENT_DETAIL = "/events/"
PATH_MENU_SPORTS = "/menu/sports"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PROFILE_DIR = PROJECT_DIR / ".velvetspin-profile"
DEFAULT_OUTPUT = PROJECT_DIR / "out" / "odds.csv"


@dataclass(slots=True)
class Settings:
    base_url: str = BASE_URL
    sport_id: int = FOOTBALL_SPORT_ID
    sport_name: str = FOOTBALL_SPORT_NAME
    concurrency: int = DEFAULT_CONCURRENCY
    timeout: float = DEFAULT_TIMEOUT
    max_rounds: int = DEFAULT_MAX_ROUNDS
    page_size: int = PAGE_SIZE
    max_events: int | None = None
    market_filter: "MarketFilter | None" = None
    profile_dir: Path = DEFAULT_PROFILE_DIR
    output: Path = DEFAULT_OUTPUT
    json_output: Path | None = None
    pretty: bool = False
    verbose: bool = False


def env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")
