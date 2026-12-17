from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .markets import MarketFilter

BASE_URL = "https://finta.win"
API_PREFIX = "/rs"

FOOTBALL_SPORT_NAME = "Football"
FOOTBALL_SPORT_ID = "7"
LIVE_SPORT_IDS = {
    "Football": "7",
    "Futsal": "4",
}


def live_sport_id(sport_name: str) -> str:
    return LIVE_SPORT_IDS.get(sport_name, FOOTBALL_SPORT_ID)


DEFAULT_HOURS = 360
DEFAULT_CONCURRENCY = 4
DEFAULT_LIVE_WINDOW = 8.0
DEFAULT_TIMEOUT = 20.0

PASSE_REFRESH_MARGIN_S = 60.0

PATH_LOBBY = "/finta/public/lobby"
PATH_MATCH = "/finta/public/match/"
PATH_PASSE = "/finta/public/passe"
PATH_LIVE_STREAM = "/finta/public/live/stream"
PATH_LIVE_EXTRA = "/finta/public/live/extra/"

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PROFILE_DIR = PROJECT_DIR / ".finta-profile"
DEFAULT_OUTPUT = PROJECT_DIR / "out" / "odds.csv"


@dataclass(slots=True)
class Settings:
    base_url: str = BASE_URL
    sport: str = FOOTBALL_SPORT_NAME
    hours: int = DEFAULT_HOURS
    concurrency: int = DEFAULT_CONCURRENCY
    live_window: float = DEFAULT_LIVE_WINDOW
    include_prematch: bool = True
    include_live: bool = False
    max_events: int | None = None
    timeout: float = DEFAULT_TIMEOUT
    no_browser: bool = False
    headless: bool | None = None
    show_browser: bool = False
    profile_dir: Path = DEFAULT_PROFILE_DIR
    chrome_path: str | None = None
    market_filter: "MarketFilter | None" = None
    output: Path = DEFAULT_OUTPUT
    json_output: Path | None = None
    pretty: bool = False
    verbose: bool = False


def default_headless() -> bool:
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        return False
    return True
