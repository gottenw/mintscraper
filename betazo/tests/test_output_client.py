from __future__ import annotations

import asyncio
import csv
import tempfile
import unittest
from datetime import timezone
from pathlib import Path

from betazo_scraper.client import BetazoClient
from betazo_scraper.normalize import normalize_event
from betazo_scraper.output import CSV_COLUMNS, write_csv

CAPTURED = "2026-12-16T20:00:00.000Z"


def _event() -> dict:
    raw = {
        "id": "1",
        "name": "Lecce - Inter",
        "homeTeam": "Lecce",
        "awayTeam": "Inter",
        "leagueName": "Italy. Serie A",
        "startTime": "2026-12-17T20:00:00.000Z",
        "isLive": False,
        "isSuspended": False,
        "markets": [
            {
                "id": "1",
                "marketId": 1,
                "name": "1X2",
                "type": "h2h",
                "isActive": True,
                "periodIdentifier": 0,
                "lines": [
                    {
                        "line": None,
                        "selections": [
                            {"id": "a", "name": "1", "odds": 2.2, "isActive": True, "kind": "home"},
                            {"id": "b", "name": "X", "odds": 0, "isActive": True, "kind": "draw"},
                        ],
                    }
                ],
            }
        ],
    }
    return normalize_event(
        raw,
        market_types={1: {"id": 1, "name": "Resultado Final", "category": "result"}},
        period_names={0: "Regular time"},
    )


class CsvTests(unittest.TestCase):
    def test_csv_columns_rows_timezone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "odds.csv"
            rows = write_csv([_event()], CAPTURED, path, tz=timezone.utc)
            self.assertEqual(rows, 1)
            with path.open(encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh)
                self.assertEqual(reader.fieldnames, CSV_COLUMNS)
                data = list(reader)
        self.assertEqual(len(data), 1)
        row = data[0]
        self.assertEqual(row["event_date"], "2026-12-17")
        self.assertEqual(row["event_time"], "20:00")
        self.assertEqual(row["starts_at"], "2026-12-17T20:00:00.000Z")
        self.assertEqual(row["home_team"], "Lecce")
        self.assertEqual(row["away_team"], "Inter")
        self.assertEqual(row["league"], "Italy. Serie A")
        self.assertEqual(row["market_category"], "Resultado (1x2)")
        self.assertEqual(row["market"], "Resultado Final")
        self.assertEqual(row["period"], "0")
        self.assertEqual(row["period_name"], "Tempo Regulamentar")
        self.assertEqual(row["selection"], "Lecce")
        self.assertEqual(row["selection_raw"], "1")
        self.assertEqual(row["kind"], "home")
        self.assertEqual(row["odd"], "2.2")
        self.assertEqual(row["market_id"], "1")
        self.assertEqual(row["selection_id"], "a")
        self.assertEqual(row["event_id"], "1")
        self.assertEqual(row["source"], "prematch")
        self.assertEqual(row["detail"], "full")
        self.assertEqual(row["captured_at"], CAPTURED)


class _FakePages(BetazoClient):
    def __init__(self, pages: dict[int, dict]) -> None:
        self.pages = pages
        self.calls: list[int] = []

    async def get_prematch_page(self, *, sport_id: int, limit: int, offset: int) -> dict:
        self.calls.append(offset)
        return self.pages[offset]


class PaginationTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_all_prematch_paginates_and_dedupes(self) -> None:
        pages = {
            0: {"events": [{"id": "1"}, {"id": "2"}], "total": 5, "shown": 2},
            2: {"events": [{"id": "2"}, {"id": "3"}], "total": 5, "shown": 2},
            4: {"events": [{"id": "4"}, {"id": "5"}], "total": 5, "shown": 2},
        }
        client = _FakePages(pages)
        events, pages_fetched, total = await client.get_all_prematch(sport_id=7, page_size=2, concurrency=2)
        self.assertEqual([e["id"] for e in events], ["1", "2", "3", "4", "5"])
        self.assertEqual(pages_fetched, 3)
        self.assertEqual(total, 5)
        self.assertEqual(sorted(client.calls), [0, 2, 4])


if __name__ == "__main__":
    unittest.main()
