from __future__ import annotations

import unittest
from datetime import timezone
from zoneinfo import ZoneInfo

from velvetspin_scraper.normalize import (
    count_closed_odds,
    count_open_odds,
    format_event_datetime,
    iter_open_odds,
    normalize_detail,
    normalize_list_event,
)

CAPTURED = "2026-12-16T20:00:00.000Z"


def _detail_payload() -> dict:
    return {
        "data": {
            "event": {
                "id": 18421449,
                "name": "Ajax vs. Getafe",
                "startDate": "2026-12-17T20:00:00Z",
                "sportId": 66,
                "sportType": 1,
                "championshipId": 31608,
                "championship": "Conference League",
                "categoryId": 1133,
                "category": "Europa",
                "competitors": [{"id": 1, "name": "Ajax"}, {"id": 2, "name": "Getafe"}],
                "markets": [
                    {
                        "id": 1882647788,
                        "typeId": 1,
                        "name": "Vencedor do encontro",
                        "odds": [
                            {"id": 11, "label": "Ajax", "typeId": 1, "price": 1.375, "status": 0, "offers": []},
                            {"id": 12, "label": "Empate", "typeId": 2, "price": 1.0, "status": 0, "offers": []},
                            {"id": 13, "label": "Getafe", "typeId": 3, "price": 6.3334, "status": 7, "offers": []},
                            {"id": 0, "label": "Inválida", "typeId": 2, "price": 2.0, "status": 0, "offers": []},
                        ],
                    },
                    {
                        "id": 1882647640,
                        "typeId": 18,
                        "name": "Total de gols",
                        "odds": [
                            {"id": 21, "label": "Mais de 2,5", "typeId": 1, "price": 1.48, "status": 0, "offers": []},
                            {"id": 22, "label": "Menos de 2,5", "typeId": 2, "price": 2.65, "status": 0, "offers": []},
                        ],
                    },
                    {
                        "id": 999,
                        "typeId": 500,
                        "name": "Mercado fora dos grupos",
                        "odds": [
                            {"id": 31, "label": "Sim", "typeId": 1, "price": 1.9, "status": 0, "offers": []},
                        ],
                    },
                ],
                "live": False,
            },
            "groups": [
                {"id": 1, "name": "Principal", "marketIds": [1882647788, 1882647640]},
                {"id": 2, "name": "Criar Aposta", "marketIds": [1882647788]},
                {"id": 3, "name": "Insights", "marketIds": [1882647640]},
                {"id": 4, "name": "Gols", "marketIds": [1882647640]},
            ],
        }
    }


class DetailNormalizeTests(unittest.TestCase):
    def test_detail_markets_groups_and_open_flags(self) -> None:
        event = normalize_detail(_detail_payload(), CAPTURED)
        self.assertEqual(event["event_id"], "18421449")
        self.assertEqual(event["source"], "prematch")
        self.assertEqual(event["detail"], "full")
        self.assertEqual(event["home"], "Ajax")
        self.assertEqual(event["away"], "Getafe")
        self.assertEqual(event["league"], "Conference League")
        self.assertEqual(event["category"], "Europa")
        self.assertEqual(event["starts_at"], "2026-12-17T20:00:00Z")
        self.assertEqual([m["market_id"] for m in event["markets"]], [1882647788, 1882647640, 999])

        first, total, orphan = event["markets"]
        self.assertEqual(first["market"], "Vencedor do encontro")
        self.assertEqual(first["group"], "Principal")
        self.assertEqual(first["groups"], ["Principal", "Criar Aposta"])
        self.assertEqual(total["group"], "Gols")
        self.assertEqual(total["groups"], ["Principal", "Insights", "Gols"])
        self.assertIsNone(orphan["group"])
        self.assertEqual(orphan["groups"], [])

        sels = first["selections"]
        self.assertEqual([s["open"] for s in sels], [True, False, False, False])
        self.assertEqual(sels[0]["odd"], 1.375)
        self.assertEqual(sels[1]["odd"], 1.0)
        self.assertEqual(sels[2]["odd"], 6.3334)
        self.assertEqual(count_open_odds([event]), 4)
        self.assertEqual(count_closed_odds([event]), 3)

    def test_list_fallback_event(self) -> None:
        game = {
            "id": 18487371,
            "name": "Sporting CP vs. Atletico CP",
            "startDate": "2026-12-16T20:45:00Z",
            "championship": "Taça de Portugal",
            "category": "Portugal",
            "competitors": [{"id": 1, "name": "Sporting CP"}, {"id": 2, "name": "Atletico CP"}],
            "markets": [
                {
                    "id": 5,
                    "typeId": 1,
                    "name": "Vencedor do encontro",
                    "odds": [
                        {"id": 1, "label": "Sporting CP", "typeId": 1, "price": 1.077, "status": 0},
                        {"id": 2, "label": "Empate", "typeId": 2, "price": 8, "status": 0},
                        {"id": 3, "label": "Atletico CP", "typeId": 3, "price": 21, "status": 0},
                    ],
                }
            ],
        }
        event = normalize_list_event(game, CAPTURED)
        self.assertEqual(event["detail"], "summary")
        self.assertEqual(event["markets"][0]["group"], None)
        self.assertEqual(event["markets"][0]["groups"], [])
        self.assertEqual(count_open_odds([event]), 3)


class TimeAndRowsTests(unittest.TestCase):
    def test_format_event_datetime(self) -> None:
        self.assertEqual(
            format_event_datetime("2026-12-17T20:00:00Z", ZoneInfo("America/Sao_Paulo")),
            ("2026-12-17", "17:00"),
        )
        self.assertEqual(format_event_datetime("2026-12-17T20:00:00Z", timezone.utc), ("2026-12-17", "20:00"))
        self.assertEqual(format_event_datetime("2026-12-18T01:00:00Z", ZoneInfo("America/Sao_Paulo")), ("2026-12-17", "22:00"))
        self.assertEqual(format_event_datetime(None, timezone.utc), ("", ""))
        self.assertEqual(format_event_datetime("invalido", timezone.utc), ("", ""))

    def test_iter_open_odds_rows(self) -> None:
        event = normalize_detail(_detail_payload(), CAPTURED)
        rows = list(iter_open_odds([event], CAPTURED, tz=ZoneInfo("America/Sao_Paulo")))
        self.assertEqual(len(rows), 4)
        first = rows[0]
        self.assertEqual(first["event_date"], "2026-12-17")
        self.assertEqual(first["event_time"], "17:00")
        self.assertEqual(first["starts_at"], "2026-12-17T20:00:00Z")
        self.assertEqual(first["home_team"], "Ajax")
        self.assertEqual(first["away_team"], "Getafe")
        self.assertEqual(first["league"], "Conference League")
        self.assertEqual(first["category"], "Europa")
        self.assertEqual(first["market"], "Vencedor do encontro")
        self.assertEqual(first["group"], "Principal")
        self.assertEqual(first["selection"], "Ajax")
        self.assertEqual(first["odd"], 1.375)
        self.assertEqual(first["type_id"], 1)
        self.assertEqual(first["market_id"], 1882647788)
        self.assertEqual(first["odd_id"], 11)
        self.assertEqual(first["event_id"], "18421449")
        self.assertEqual(first["source"], "prematch")
        self.assertEqual(first["detail"], "full")


if __name__ == "__main__":
    unittest.main()
