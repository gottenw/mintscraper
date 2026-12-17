from __future__ import annotations

import csv
import json
from datetime import tzinfo
from pathlib import Path
from typing import Any

from .normalize import iter_open_odds

CSV_COLUMNS = [
    "event_date",
    "event_time",
    "starts_at",
    "home_team",
    "away_team",
    "league",
    "market_category",
    "market",
    "period",
    "period_name",
    "selection",
    "selection_raw",
    "kind",
    "line",
    "odd",
    "market_id",
    "selection_id",
    "event_id",
    "source",
    "detail",
    "captured_at",
]


def write_json(result: dict[str, Any], path: Path, *, pretty: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1 if pretty else None)
        fh.write("\n")


def write_csv(
    events: list[dict[str, Any]],
    captured_at: str,
    path: Path,
    tz: tzinfo | None = None,
) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in iter_open_odds(events, captured_at, tz=tz):
            writer.writerow(row)
            rows += 1
    return rows
