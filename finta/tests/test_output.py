from __future__ import annotations

import csv
import tempfile
import unittest
from datetime import timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from finta_scraper.normalize import format_event_datetime, normalize_prematch_match
from finta_scraper.output import CSV_COLUMNS, write_csv

CAPTURED = "2026-12-16T19:00:00.000Z"


def _sample_event() -> dict:
    raw = {
        "id": "g1",
        "home": "Crystal Palace",
        "away": "Sunderland",
        "league": "England. League Cup",
        "starts_at": "2026-12-16T19:30:00Z",
        "closes_at": "2026-12-16T19:27:00Z",
        "sport": "Football",
        "game_lock": None,
        "markets": [
            {
                "market": "1X2",
                "period": 0,
                "line": 0.0,
                "family": "resultado",
                "selections": [
                    {"sel_id": 1, "selection": "home", "odd": 2.1, "locked": False, "line": 0.0},
                    {"sel_id": 2, "selection": "draw", "odd": 3.46, "locked": False, "line": 0.0},
                    {"sel_id": 3, "selection": "away", "odd": 3.25, "locked": True, "line": 0.0},
                ],
            },
            {
                "market": "Total",
                "period": 0,
                "line": 2.5,
                "family": "gols",
                "selections": [
                    {"sel_id": 4, "selection": "over", "odd": 1.79, "locked": False, "line": 2.5},
                    {"sel_id": 5, "selection": "under", "odd": 2.02, "locked": False, "line": 2.5},
                ],
            },
        ],
    }
    return normalize_prematch_match(raw, CAPTURED)


class DateTimeTests(unittest.TestCase):
    def test_format_event_datetime_timezones(self) -> None:
        self.assertEqual(
            format_event_datetime("2026-12-16T19:30:00Z", timezone.utc),
            ("2026-12-16", "19:30"),
        )
        self.assertEqual(
            format_event_datetime("2026-12-16T19:30:00Z", ZoneInfo("America/Sao_Paulo")),
            ("2026-12-16", "16:30"),
        )
        self.assertEqual(
            format_event_datetime("2026-12-17T01:00:00Z", ZoneInfo("America/Sao_Paulo")),
            ("2026-12-16", "22:00"),
        )
        self.assertEqual(format_event_datetime(None, timezone.utc), ("", ""))
        self.assertEqual(format_event_datetime("nao-e-data", timezone.utc), ("", ""))


class CsvOutputTests(unittest.TestCase):
    def test_write_csv_columns_and_rows(self) -> None:
        event = _sample_event()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "odds.csv"
            rows = write_csv([event], CAPTURED, path, tz=ZoneInfo("America/Sao_Paulo"))
            self.assertEqual(rows, 4)
            self.assertTrue(path.exists())
            with path.open(encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh)
                self.assertEqual(reader.fieldnames, CSV_COLUMNS)
                data = list(reader)

        self.assertEqual(len(data), 4)
        first = data[0]
        self.assertEqual(first["event_date"], "2026-12-16")
        self.assertEqual(first["event_time"], "16:30")
        self.assertEqual(first["starts_at"], "2026-12-16T19:30:00Z")
        self.assertEqual(first["home_team"], "Crystal Palace")
        self.assertEqual(first["away_team"], "Sunderland")
        self.assertEqual(first["market"], "1X2")
        self.assertEqual(first["selection"], "home")
        self.assertEqual(first["odd"], "2.1")
        self.assertEqual(first["sel_id"], "1")
        self.assertEqual(first["source"], "prematch")
        self.assertEqual(first["detail"], "full")

        total_rows = [row for row in data if row["market"] == "Total"]
        self.assertEqual([row["selection"] for row in total_rows], ["over", "under"])
        self.assertEqual([row["odd"] for row in total_rows], ["1.79", "2.02"])
        self.assertEqual({row["line"] for row in total_rows}, {"2.5"})
        self.assertNotIn("3", {row["sel_id"] for row in data})

    def test_write_csv_utc(self) -> None:
        event = _sample_event()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "odds.csv"
            write_csv([event], CAPTURED, path, tz=timezone.utc)
            with path.open(encoding="utf-8", newline="") as fh:
                data = list(csv.DictReader(fh))
        self.assertEqual(data[0]["event_date"], "2026-12-16")
        self.assertEqual(data[0]["event_time"], "19:30")

    def test_write_csv_without_start_time(self) -> None:
        event = _sample_event()
        event["starts_at"] = None
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "odds.csv"
            write_csv([event], CAPTURED, path, tz=timezone.utc)
            with path.open(encoding="utf-8", newline="") as fh:
                data = list(csv.DictReader(fh))
        self.assertEqual(data[0]["event_date"], "")
        self.assertEqual(data[0]["event_time"], "")


if __name__ == "__main__":
    unittest.main()
