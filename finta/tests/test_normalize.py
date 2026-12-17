from __future__ import annotations

import unittest

from finta_scraper.normalize import (
    count_open_odds,
    iter_open_odds,
    normalize_live_event,
    normalize_lobby_summary,
    normalize_prematch_match,
)

CAPTURED = "2026-12-16T19:00:00.000Z"


class PrematchNormalizeTests(unittest.TestCase):
    def test_markets_and_open_flags(self) -> None:
        raw = {
            "id": "abc",
            "home": "Casa",
            "away": "Fora",
            "league": "Liga",
            "starts_at": "2026-12-16T20:00:00Z",
            "closes_at": "2026-12-16T19:57:00Z",
            "sport": "Football",
            "game_lock": None,
            "markets": [
                {
                    "market": "1X2",
                    "period": 0,
                    "line": 0.0,
                    "family": "resultado",
                    "selections": [
                        {"sel_id": 1, "selection": "home", "odd": 2.1, "locked": False, "line": 0.0, "live_lock": None},
                        {"sel_id": 2, "selection": "draw", "odd": 3.4, "locked": False, "line": 0.0, "live_lock": None},
                        {"sel_id": 3, "selection": "away", "odd": None, "locked": True, "line": 0.0, "live_lock": None},
                    ],
                }
            ],
        }
        event = normalize_prematch_match(raw, CAPTURED)
        self.assertEqual(event["event_id"], "abc")
        self.assertEqual(event["source"], "prematch")
        self.assertEqual(event["detail"], "full")
        sels = event["markets"][0]["selections"]
        self.assertTrue(sels[0]["open"])
        self.assertFalse(sels[2]["open"])
        self.assertEqual(count_open_odds([event]), 2)

        rows = list(iter_open_odds([event], CAPTURED))
        self.assertEqual([r["selection"] for r in rows], ["home", "draw"])
        self.assertEqual(rows[0]["odd"], 2.1)
        self.assertEqual(rows[0]["sel_id"], 1)

    def test_locked_game_closes_everything(self) -> None:
        raw = {
            "id": "abc",
            "home": "Casa",
            "away": "Fora",
            "game_lock": "suspended",
            "markets": [
                {
                    "market": "1X2",
                    "selections": [{"sel_id": 1, "selection": "home", "odd": 2.0, "locked": False}],
                }
            ],
        }
        event = normalize_prematch_match(raw, CAPTURED)
        self.assertFalse(event["markets"][0]["selections"][0]["open"])
        self.assertEqual(count_open_odds([event]), 0)

    def test_lobby_summary_fallback(self) -> None:
        game = {
            "id": "g1",
            "sport": "Football",
            "league": "England. League Cup",
            "home": "Crystal Palace",
            "away": "Sunderland",
            "starts_at": "2026-12-16T19:30:00Z",
            "closes_at": "2026-12-16T19:27:00Z",
            "locked": False,
            "mk": "1X2",
            "x": [[11, "home", 2.1, 0], [12, "draw", 3.46, 0], [13, "away", 3.25, 0]],
            "cx": [
                ["gols", "Total", 2.5, [[21, "over", 1.79, 0], [22, "under", 2.02, 0]]],
                ["btts", "Both to score", 0.0, [[31, "yes", 1.57, 0], [32, "no", 2.16, 0]]],
                ["ah", "Spread", [-0.25, 0.25], [[41, "home", 1.86, 0], [42, "away", 1.95, 0]]],
            ],
        }
        event = normalize_lobby_summary(game, CAPTURED)
        self.assertEqual(event["detail"], "summary")
        names = [m["market"] for m in event["markets"]]
        self.assertEqual(names, ["1X2", "Total", "Both to score", "Spread"])
        spread = event["markets"][3]
        self.assertIsNone(spread["line"])
        self.assertEqual(spread["selections"][0]["selection_line"], -0.25)
        self.assertEqual(spread["selections"][1]["selection_line"], 0.25)
        self.assertEqual(count_open_odds([event]), 9)


class LiveNormalizeTests(unittest.TestCase):
    def test_live_base_plus_extra(self) -> None:
        raw = {
            "id": "lv1",
            "sp": "7",
            "lg": "Spain. Cup",
            "h": "Girona",
            "a": "Alaves",
            "st": 1797444000000,
            "sc": "0:2 (0:2)",
            "mi": 51,
            "pe": 2,
            "lk": None,
            "mk": [
                {
                    "n": "1X2",
                    "p": 0,
                    "ln": [
                        {
                            "l": None,
                            "z": 0,
                            "s": [
                                {"k": "home", "l": None, "o": 30.87, "m": "aaa", "x": "111", "z": 0},
                                {"k": "draw", "l": None, "o": 10.56, "m": "aaa", "x": "222", "z": 0},
                                {"k": "away", "l": None, "o": 1.02, "m": "aaa", "x": "333", "z": 1},
                            ],
                        }
                    ],
                },
                {
                    "n": "Handicap",
                    "ln": [
                        {
                            "l": 1.0,
                            "z": 0,
                            "s": [
                                {"k": "home", "l": 1.0, "o": 1.9, "m": "bbb", "x": "444", "n": 0.5, "z": 0},
                                {"k": "away", "l": -1.0, "o": 1.9, "m": "bbb", "x": "555", "n": -0.5, "z": 0},
                            ],
                        }
                    ],
                },
            ],
        }
        extra = {
            "id": "lv1",
            "lk": None,
            "xm": [
                {
                    "n": "Extra: Total [2nd Half]",
                    "ln": [
                        {
                            "l": 0.5,
                            "z": 0,
                            "s": [
                                {"k": "over", "l": 0.5, "o": 1.7, "m": "ccc", "x": "666", "z": 0},
                                {"k": "under", "l": 0.5, "o": 2.1, "m": "ccc", "x": "777", "z": 0},
                            ],
                        }
                    ],
                }
            ],
        }
        event = normalize_live_event(raw, extra, CAPTURED)
        self.assertEqual(event["source"], "live")
        self.assertEqual(event["detail"], "base+extra")
        self.assertEqual(event["live"]["minute"], 51)
        self.assertEqual(event["live"]["score"], "0:2 (0:2)")
        self.assertEqual(event["starts_at"], "2026-12-16T18:00:00Z")
        self.assertEqual([m["market"] for m in event["markets"]], ["1X2", "Handicap", "Extra: Total [2nd Half]"])
        first = event["markets"][0]["selections"]
        self.assertTrue(first[0]["open"])
        self.assertFalse(first[2]["open"])
        self.assertEqual(first[0]["live_token"], "lv~aaa~111")
        hc = event["markets"][1]["selections"][0]
        self.assertEqual(hc["selection_line"], 1.0)
        self.assertEqual(hc["line_now"], 0.5)
        self.assertEqual(count_open_odds([event]), 6)

    def test_suspended_live_event_closes_markets(self) -> None:
        raw = {
            "id": "lv2",
            "sp": "7",
            "h": "A",
            "a": "B",
            "st": 0,
            "lk": "suspenso",
            "mk": [
                {
                    "n": "1X2",
                    "ln": [
                        {
                            "l": None,
                            "z": 0,
                            "s": [{"k": "home", "l": None, "o": 2.0, "m": "m", "x": "x", "z": 0}],
                        }
                    ],
                }
            ],
        }
        event = normalize_live_event(raw, None, CAPTURED)
        self.assertEqual(event["detail"], "base")
        self.assertTrue(event["live"]["suspended"])
        self.assertEqual(count_open_odds([event]), 0)
        self.assertIsNone(event["starts_at"])


if __name__ == "__main__":
    unittest.main()
