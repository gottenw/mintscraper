from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .markets import MarketFilter

BASE_URL = "https://betazo44.montaraholding.com"
SPORT_ID_FOOTBALL = 7
SPORT_NAME_FOOTBALL = "Futebol"
LANG = "pt"

PAGE_SIZE = 200
DEFAULT_CONCURRENCY = 3
DEFAULT_TIMEOUT = 60.0

PATH_PREMATCH = "/api/odds/prematch"
PATH_MARKET_TYPES = "/api/catalog/market-types"
PATH_PERIODS = "/api/catalog/periods"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PROFILE_DIR = PROJECT_DIR / ".betazo-profile"
DEFAULT_OUTPUT = PROJECT_DIR / "out" / "odds.csv"


@dataclass(slots=True)
class Settings:
    base_url: str = BASE_URL
    sport_id: int = SPORT_ID_FOOTBALL
    sport_name: str = SPORT_NAME_FOOTBALL
    lang: str = LANG
    concurrency: int = DEFAULT_CONCURRENCY
    timeout: float = DEFAULT_TIMEOUT
    page_size: int = PAGE_SIZE
    max_events: int | None = None
    market_filter: "MarketFilter | None" = None
    profile_dir: Path = DEFAULT_PROFILE_DIR
    output: Path = DEFAULT_OUTPUT
    json_output: Path | None = None
    pretty: bool = False
    verbose: bool = False
