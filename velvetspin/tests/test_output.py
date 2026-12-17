from __future__ import annotations

import csv
import tempfile
import unittest
from datetime import timezone
from pathlib import Path

from velvetspin_scraper.markets import load_market_catalog
from velvetspin_scraper.normalize import normalize_detail
from velvetspin_scraper.output import CSV_COLUMNS, write_csv

CAPTURED = "2026-12-16T20:00:00.000Z"


def _event() -> dict:
    payload = {
        "data": {
            "event": {
                "id": 1,
                "name": "Lecce vs. Inter",
                "startDate": "2026-12-17T20:00:00Z",
                "championship": "Coppa Italia",
                "category": "Itália",
                "competitors": [{"name": "Lecce"}, {"name": "Inter"}],
                "markets": [
                    {
                        "id": 100,
                        "typeId": 1,
                        "name": "Vencedor do encontro",
                        "odds": [
                            {"id": 1001, "label": "Lecce", "price": 8, "status": 0},
                            {"id": 1002, "label": "Empate", "price": 5.75, "status": 0},
                            {"id": 1003, "label": "Inter", "price": 1.25, "status": 0},
                        ],
                    },
                    {
                        "id": 200,
                        "typeId": 18,
                        "name": "Total de gols",
                        "odds": [
                            {"id": 2001, "label": "Mais de 2,5", "price": 1.9, "status": 0},
                            {"id": 2002, "label": "Menos de 2,5", "price": 2.0, "status": 7},
                        ],
                    },
                ],
            },
            "groups": [
                {"name": "Principal", "marketIds": [100, 200]},
                {"name": "Gols", "marketIds": [200]},
            ],
        }
    }
    return normalize_detail(payload, CAPTURED)


class CsvTests(unittest.TestCase):
    def test_csv_columns_rows_and_timezone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "odds.csv"
            rows = write_csv([_event()], CAPTURED, path, tz=timezone.utc)
            self.assertEqual(rows, 4)
            with path.open(encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh)
                self.assertEqual(reader.fieldnames, CSV_COLUMNS)
                data = list(reader)
        self.assertEqual(len(data), 4)
        first = data[0]
        self.assertEqual(first["event_date"], "2026-12-17")
        self.assertEqual(first["event_time"], "20:00")
        self.assertEqual(first["home_team"], "Lecce")
        self.assertEqual(first["away_team"], "Inter")
        self.assertEqual(first["league"], "Coppa Italia")
        self.assertEqual(first["category"], "Itália")
        self.assertEqual(first["market"], "Vencedor do encontro")
        self.assertEqual(first["group"], "Principal")
        self.assertEqual(first["selection"], "Lecce")
        self.assertEqual(first["odd"], "8.0")
        self.assertEqual(first["type_id"], "1")
        self.assertEqual(first["market_id"], "100")
        self.assertEqual(first["odd_id"], "1001")
        self.assertEqual(first["event_id"], "1")
        self.assertEqual(first["detail"], "full")

        total = [row for row in data if row["market"] == "Total de gols"]
        self.assertEqual(len(total), 1)
        self.assertEqual(total[0]["group"], "Gols")
        self.assertEqual(total[0]["selection"], "Mais de 2,5")
        self.assertNotIn("2002", {row["odd_id"] for row in data})


class CatalogBundledTests(unittest.TestCase):
    def test_bundled_catalog_has_core_types(self) -> None:
        entries = load_market_catalog()
        self.assertGreater(len(entries), 20)
        by_type = {entry.type_id: entry for entry in entries}
        self.assertEqual(by_type[1].label, "Vencedor do encontro")
        self.assertEqual(by_type[18].label, "Total de gols")
        self.assertEqual(by_type[29].label, "Ambas equipes marcam")
        self.assertIn(16, by_type)


if __name__ == "__main__":
    unittest.main()
