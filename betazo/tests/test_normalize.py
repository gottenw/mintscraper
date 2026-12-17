from __future__ import annotations

import unittest
from datetime import timezone
from zoneinfo import ZoneInfo

from betazo_scraper.normalize import (
    count_closed_odds,
    count_open_odds,
    format_event_datetime,
    iter_open_odds,
    normalize_event,
)

MARKET_TYPES = {
    1: {"id": 1, "name": "Resultado Final", "category": "result", "derivation_category": "result"},
    3: {"id": 3, "name": "Handicap", "category": "handicap", "derivation_category": "asian_handicap"},
    7: {"id": 7, "name": "Total de Gols", "category": "over_under", "derivation_category": "total_goals"},
    383: {"id": 383, "name": "Anytime para marcar", "category": "other", "derivation_category": "other"},
}


def _event() -> dict:
    return {
        "id": "413436646",
        "name": "Lecce - Inter",
        "homeTeam": "Lecce",
        "awayTeam": "Inter",
        "sportId": "7",
        "leagueId": "3906",
        "leagueName": "Italy. Serie A",
        "leagueTier": 1,
        "regionId": 2,
        "startTime": "2026-12-17T20:00:00.000Z",
        "isLive": False,
        "isSuspended": False,
        "status": "scheduled",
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
                            {"id": "1-0-0-0-0", "name": "1", "odds": 2.2, "isActive": True, "kind": "home"},
                            {"id": "2-0-0-0-0", "name": "X", "odds": 3.3, "isActive": True, "kind": "draw"},
                            {"id": "3-0-0-0-0", "name": "2", "odds": 3.4, "isActive": True, "kind": "away"},
                        ],
                    }
                ],
            },
            {
                "id": "1",
                "marketId": 1,
                "name": "1X2",
                "type": "h2h",
                "isActive": True,
                "periodIdentifier": 1,
                "lines": [
                    {
                        "line": None,
                        "selections": [
                            {"id": "1-0-0-0-0", "name": "1", "odds": 2.6, "isActive": True, "kind": "home"},
                            {"id": "2-0-0-0-0", "name": "X", "odds": 2.0, "isActive": True, "kind": "draw"},
                            {"id": "3-0-0-0-0", "name": "2", "odds": 3.7, "isActive": True, "kind": "away"},
                        ],
                    }
                ],
            },
            {
                "id": "3",
                "marketId": 3,
                "name": "Spread",
                "type": "spread",
                "isActive": True,
                "periodIdentifier": 0,
                "lines": [
                    {
                        "line": -0.5,
                        "selections": [
                            {"id": "17--0.5-0-0-0", "name": "AH1(-0.5)", "odds": 2.14, "isActive": True, "kind": "home", "handicap": -0.5, "total": -0.5},
                            {"id": "18--0.5-0-0-0", "name": "AH2(-0.5)", "odds": 3.2, "isActive": True, "kind": "away", "handicap": -0.5, "total": -0.5},
                        ],
                    }
                ],
            },
            {
                "id": "7",
                "marketId": 7,
                "name": "Total",
                "type": "total",
                "isActive": True,
                "periodIdentifier": 0,
                "lines": [
                    {
                        "line": 2.5,
                        "selections": [
                            {"id": "11-2.5-0-0-0", "name": "TO(2.5)", "odds": 1.9, "isActive": True, "kind": "over", "total": 2.5},
                            {"id": "12-2.5-0-0-0", "name": "TU(2.5)", "odds": 0, "isActive": True, "kind": "under", "total": 2.5},
                        ],
                    }
                ],
            },
            {
                "id": "383",
                "marketId": 383,
                "name": "Player to Score",
                "type": "h2h",
                "isActive": True,
                "periodIdentifier": 0,
                "lines": [
                    {
                        "line": None,
                        "selections": [
                            {
                                "id": "946-0-0-3746571-0",
                                "name": "Player to Score",
                                "odds": 8.0,
                                "isActive": True,
                                "kind": "bts_yes",
                                "playerName": "Flores, Leonardo",
                            }
                        ],
                    }
                ],
            },
        ],
    }


PERIODS = {0: "Regular time", 1: "1st Half"}


class NormalizeTests(unittest.TestCase):
    def test_normalize_event(self) -> None:
        event = normalize_event(_event(), market_types=MARKET_TYPES, period_names=PERIODS)
        self.assertEqual(event["event_id"], "413436646")
        self.assertEqual(event["home"], "Lecce")
        self.assertEqual(event["away"], "Inter")
        self.assertEqual(event["league"], "Italy. Serie A")
        self.assertEqual(event["starts_at"], "2026-12-17T20:00:00.000Z")
        self.assertEqual(event["detail"], "full")

        markets = event["markets"]
        self.assertEqual([m["label"] for m in markets], [
            "Resultado Final",
            "Resultado Final — 1º Tempo",
            "Handicap",
            "Total de Gols",
            "Anytime para marcar",
        ])
        self.assertEqual(markets[0]["market"], "Resultado Final")
        self.assertEqual(markets[0]["market_raw"], "1X2")
        self.assertEqual(markets[0]["market_category"], "Resultado (1x2)")
        self.assertEqual(markets[0]["period"], 0)
        self.assertEqual(markets[0]["period_name"], "Tempo Regulamentar")
        self.assertEqual(markets[1]["period"], 1)
        self.assertEqual(markets[1]["period_name"], "1º Tempo")
        self.assertEqual(markets[2]["market_category"], "Handicap")
        self.assertEqual(markets[3]["market"], "Total de Gols")
        self.assertEqual(markets[4]["market_category"], "Jogadores (Anytime para marcar)")

        first = markets[0]["selections"]
        self.assertEqual([s["selection"] for s in first], ["Lecce", "Empate", "Inter"])
        self.assertEqual([s["selection_raw"] for s in first], ["1", "X", "2"])
        self.assertEqual([s["open"] for s in first], [True, True, True])
        self.assertEqual([s["kind"] for s in first], ["home", "draw", "away"])

        spread = markets[2]["selections"]
        self.assertEqual([s["selection"] for s in spread], ["Lecce (-0.5)", "Inter (-0.5)"])
        self.assertEqual([s["line"] for s in spread], [-0.5, -0.5])

        total = markets[3]["selections"]
        self.assertEqual([s["selection"] for s in total], ["Mais de 2.5", "Menos de 2.5"])
        self.assertEqual([s["open"] for s in total], [True, False])
        self.assertIsNone(total[1]["odd"])

        player = markets[4]["selections"][0]
        self.assertEqual(player["selection"], "Flores, Leonardo (marca)")
        self.assertEqual(player["selection_id"], "946-0-0-3746571-0")

        self.assertEqual(count_open_odds([event]), 10)
        self.assertEqual(count_closed_odds([event]), 1)

    def test_suspended_event_closes_all(self) -> None:
        raw = _event()
        raw["isSuspended"] = True
        event = normalize_event(raw, market_types=MARKET_TYPES, period_names=PERIODS)
        self.assertEqual(count_open_odds([event]), 0)
        self.assertEqual(count_closed_odds([event]), 11)

    def test_inactive_market_or_selection(self) -> None:
        raw = _event()
        raw["markets"][0]["isActive"] = False
        raw["markets"][2]["lines"][0]["selections"][0]["isActive"] = False
        event = normalize_event(raw, market_types=MARKET_TYPES, period_names=PERIODS)
        self.assertEqual(count_open_odds([event]), 6)
        self.assertFalse(event["markets"][0]["selections"][0]["open"])
        self.assertFalse(event["markets"][2]["selections"][0]["open"])

    def test_format_datetime(self) -> None:
        self.assertEqual(
            format_event_datetime("2026-12-17T20:00:00.000Z", ZoneInfo("America/Sao_Paulo")),
            ("2026-12-17", "17:00"),
        )
        self.assertEqual(format_event_datetime("2026-12-17T20:00:00.000Z", timezone.utc), ("2026-12-17", "20:00"))
        self.assertEqual(format_event_datetime("2026-12-18T01:00:00Z", ZoneInfo("America/Sao_Paulo")), ("2026-12-17", "22:00"))
        self.assertEqual(format_event_datetime(None, timezone.utc), ("", ""))
        self.assertEqual(format_event_datetime("xxx", timezone.utc), ("", ""))

    def test_iter_open_odds_rows(self) -> None:
        event = normalize_event(_event(), market_types=MARKET_TYPES, period_names=PERIODS)
        rows = list(iter_open_odds([event], "2026-12-16T20:00:00.000Z", tz=ZoneInfo("America/Sao_Paulo")))
        self.assertEqual(len(rows), 10)
        first = rows[0]
        self.assertEqual(first["event_date"], "2026-12-17")
        self.assertEqual(first["event_time"], "17:00")
        self.assertEqual(first["starts_at"], "2026-12-17T20:00:00.000Z")
        self.assertEqual(first["home_team"], "Lecce")
        self.assertEqual(first["away_team"], "Inter")
        self.assertEqual(first["league"], "Italy. Serie A")
        self.assertEqual(first["market_category"], "Resultado (1x2)")
        self.assertEqual(first["market"], "Resultado Final")
        self.assertEqual(first["period"], 0)
        self.assertEqual(first["period_name"], "Tempo Regulamentar")
        self.assertEqual(first["selection"], "Lecce")
        self.assertEqual(first["selection_raw"], "1")
        self.assertEqual(first["kind"], "home")
        self.assertEqual(first["odd"], 2.2)
        self.assertEqual(first["market_id"], "1")
        self.assertEqual(first["selection_id"], "1-0-0-0-0")
        self.assertEqual(first["event_id"], "413436646")
        self.assertEqual(first["source"], "prematch")


if __name__ == "__main__":
    unittest.main()
