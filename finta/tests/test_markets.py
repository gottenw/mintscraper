from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from finta_scraper.markets import (
    PRESETS,
    MarketEntry,
    MarketFilter,
    MarketSelectionError,
    filter_events,
    format_menu,
    format_numbered_menu,
    format_preset_table,
    load_market_catalog,
    parse_menu_choice,
    parse_numbered_menu_choice,
    save_learned_catalog,
)


def _matches(selector: str, market: str, family: str | None = None) -> bool:
    return MarketFilter.from_selectors([selector]).matches(market, family)


class MarketFilterTests(unittest.TestCase):
    def test_principais(self) -> None:
        for name, family in [
            ("1X2", "resultado"),
            ("Double Chance", "resultado"),
            ("Draw no bet", "resultado"),
            ("Spread", "resultado"),
            ("Total", "gols"),
            ("Both to score", "gols"),
        ]:
            self.assertTrue(_matches("principais", name, family), name)
        for name, family in [
            ("Extra: Total [1st Half]", "bzx"),
            ("Total for Team1", "gols"),
            ("Total - Corners", "escanteios"),
            ("Correct score", "derivado"),
            ("Stats: Fouls", "estatisticas"),
        ]:
            self.assertFalse(_matches("principais", name, family), name)

    def test_handicap_preset(self) -> None:
        self.assertTrue(_matches("handicap", "Spread", "resultado"))
        self.assertTrue(_matches("handicap", "Extra: Spread [1st Half]", "bzx"))
        self.assertTrue(_matches("handicap", "Extra: Euro Handicap", "bzx"))
        self.assertTrue(_matches("handicap", "1st half handicap", "derivado"))
        self.assertFalse(_matches("handicap", "1X2", "resultado"))
        self.assertFalse(_matches("handicap", "Spread - Corners", "escanteios"))
        self.assertFalse(_matches("handicap", "Extra: Spread - Fouls", "bzx"))
        self.assertFalse(_matches("handicap", "Extra: Spread - Shots on goal", "bzx"))

    def test_total_and_btts_presets(self) -> None:
        self.assertTrue(_matches("total-gols", "Total", "gols"))
        self.assertTrue(_matches("total-gols", "Extra: 3Way Total", "bzx"))
        self.assertTrue(_matches("total-gols", "2nd half total", "derivado"))
        self.assertFalse(_matches("total-gols", "Both to score", "gols"))
        self.assertFalse(_matches("total-gols", "Total - Corners", "escanteios"))

        self.assertTrue(_matches("ambas-marcam", "Both to score", "gols"))
        self.assertTrue(_matches("ambas-marcam", "Extra: Both to score [1st Half]", "bzx"))
        self.assertTrue(_matches("ambas-marcam", "2nd half both to score", "derivado"))
        self.assertFalse(_matches("ambas-marcam", "Extra: Both halves > 1.5 goals", "bzx"))
        self.assertFalse(_matches("ambas-marcam", "Result & both to score", "derivado"))

    def test_globs_exact_names_and_union(self) -> None:
        self.assertTrue(_matches("Extra: *", "Extra: 1X2 [1st Half]"))
        self.assertFalse(_matches("Extra: *", "Total"))
        self.assertTrue(_matches("*Corners*", "Spread - Corners"))
        self.assertTrue(_matches("both to score", "Both to score"))
        self.assertTrue(_matches("extra: correct score", "Extra: Correct Score"))

        union = MarketFilter.from_selectors(["principais", "placar"])
        self.assertTrue(union.matches("1X2", "resultado"))
        self.assertTrue(union.matches("Extra: Correct Score", "bzx"))
        self.assertFalse(union.matches("Stats: Fouls", "estatisticas"))
        self.assertEqual(union.describe(), ["principais", "placar"])

    def test_invalid_selectors(self) -> None:
        with self.assertRaises(MarketSelectionError):
            MarketFilter.from_selectors([])
        with self.assertRaises(MarketSelectionError):
            MarketFilter.from_selectors([",", "  "])

    def test_unknown_selector_fails_loud_with_catalog(self) -> None:
        catalog = load_market_catalog()
        with self.assertRaises(MarketSelectionError) as ctx:
            MarketFilter.from_selectors(["nao-existe"], catalog=catalog)
        message = str(ctx.exception)
        self.assertIn("nao-existe", message)
        self.assertIn("escanteios", message)
        # sem catalogo o match exato continua valendo (compat)
        self.assertFalse(MarketFilter.from_selectors(["nao-existe"]).matches("Qualquer coisa"))

    def test_every_known_market_is_covered_by_a_preset(self) -> None:
        sample = [
            ("1X2", "resultado"),
            ("Extra: 1X2 [1st Half]", "bzx"),
            ("Anytime Goalscorer", "jogador"),
            ("Stats: Saves - Player", "estatisticas"),
            ("Extra: Spread - Corners", "bzx"),
            ("Extra: Team1 to win to Nil", "bzx"),
            ("Win either half", "derivado"),
            ("Correct score", "derivado"),
            ("Total for Team2 - Corners", "escanteios"),
        ]
        non_all = [p for p in PRESETS if not p.match_all]
        for name, family in sample:
            self.assertTrue(
                any(p.matches(name, family) for p in non_all),
                f"{name} ({family}) sem preset",
            )

    def test_filter_events_drops_events_without_selected_market(self) -> None:
        events = [
            {
                "event_id": "a",
                "markets": [
                    {"market": "Total - Corners", "family": "escanteios"},
                    {"market": "1X2", "family": "resultado"},
                ],
            },
            {
                "event_id": "b",
                "markets": [{"market": "Stats: Fouls", "family": "estatisticas"}],
            },
        ]
        kept, dropped = filter_events(events, MarketFilter.from_selectors(["1X2"]))
        self.assertEqual([e["event_id"] for e in kept], ["a"])
        self.assertEqual([m["market"] for m in kept[0]["markets"]], ["1X2"])
        self.assertEqual(dropped, 1)


class MenuTests(unittest.TestCase):
    def test_parse_menu_choice(self) -> None:
        self.assertEqual(parse_menu_choice(""), (["principais"], None))
        self.assertEqual(parse_menu_choice("t"), (["todos"], None))
        self.assertEqual(parse_menu_choice("0"), (["todos"], None))
        self.assertEqual(parse_menu_choice("1"), (["principais"], None))
        chosen, error = parse_menu_choice("1, 5")
        self.assertIsNone(error)
        self.assertEqual(chosen, ["principais", PRESETS[4].id])
        chosen, error = parse_menu_choice("resultado, ambas-marcam")
        self.assertIsNone(error)
        self.assertEqual(chosen, ["resultado", "ambas-marcam"])
        chosen, error = parse_menu_choice("1, 99")
        self.assertIsNone(chosen)
        self.assertIsNotNone(error)
        chosen, error = parse_menu_choice("nao-existe")
        self.assertIsNone(chosen)
        self.assertIsNotNone(error)

    def test_menu_and_table_render(self) -> None:
        menu = format_menu()
        table = format_preset_table()
        for preset in PRESETS:
            self.assertIn(preset.label, menu)
            self.assertIn(preset.id, table)

if __name__ == "__main__":
    unittest.main()


class NumberedMenuTests(unittest.TestCase):
    def test_bundled_catalog_loaded(self) -> None:
        entries = load_market_catalog()
        self.assertGreaterEqual(len(entries), 150)
        names = {entry.name for entry in entries}
        self.assertIn("1X2", names)
        self.assertIn("Extra: Correct Score", names)
        first = entries[0]
        self.assertEqual((first.name, first.family), ("1X2", "resultado"))

    def test_numbered_menu_rendering_and_parsing(self) -> None:
        entries = [MarketEntry("1X2", "resultado"), MarketEntry("Total", "gols"), MarketEntry("Total - Corners", "escanteios")]
        menu = format_numbered_menu(entries)
        self.assertIn("1) 1X2", menu)
        self.assertIn("3) Total - Corners", menu)
        self.assertIn("-- Resultado e handicap --", menu)
        self.assertIn("-- Gols --", menu)

        decision = parse_numbered_menu_choice("1,3", entries)
        self.assertEqual((decision.action, decision.selectors), ("select", ("1X2", "Total - Corners")))
        decision = parse_numbered_menu_choice("1-2", entries)
        self.assertEqual((decision.action, decision.selectors), ("select", ("1X2", "Total")))
        decision = parse_numbered_menu_choice("3-2", entries)
        self.assertEqual((decision.action, decision.selectors), ("select", ("Total", "Total - Corners")))
        decision = parse_numbered_menu_choice("1, resultado", entries)
        self.assertEqual((decision.action, decision.selectors), ("select", ("1X2", "resultado")))
        self.assertEqual(parse_numbered_menu_choice("", entries).selectors, ("principais",))

    def test_numbered_menu_special_actions(self) -> None:
        entries = [MarketEntry("1X2", "resultado")]
        self.assertEqual(parse_numbered_menu_choice("", entries).action, "select")
        self.assertEqual(parse_numbered_menu_choice("t", entries).selectors, ("todos",))
        self.assertEqual(parse_numbered_menu_choice("0", entries).selectors, ("todos",))
        self.assertEqual(parse_numbered_menu_choice("g", entries).action, "groups")
        self.assertEqual(parse_numbered_menu_choice("q", entries).action, "quit")
        for bad in ("2", "1-2", "999", "1,999", "abc", "-1"):
            decision = parse_numbered_menu_choice(bad, entries)
            self.assertEqual(decision.action, "invalid", bad)
            self.assertIsNotNone(decision.error, bad)

    def test_learned_catalog_merge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp)
            events = [
                {
                    "markets": [
                        {"market": "1X2", "family": "resultado"},
                        {"market": "Market Nova", "family": "gols"},
                    ]
                }
            ]
            added = save_learned_catalog(profile, events)
            self.assertEqual(added, 1)
            learned_file = profile / "market_catalog.json"
            self.assertTrue(learned_file.exists())
            entries = load_market_catalog(profile)
            names = {entry.name for entry in entries}
            self.assertIn("Market Nova", names)
            self.assertIn("1X2", names)
            new_entry = next(entry for entry in entries if entry.name == "Market Nova")
            self.assertEqual(new_entry.family, "gols")
            # rodar de novo nao duplica nem conta como novo
            self.assertEqual(save_learned_catalog(profile, events), 0)
            entries2 = load_market_catalog(profile)
            self.assertEqual(len(entries), len(entries2))




class InteractiveMenuTests(unittest.TestCase):
    def test_prompt_markets_shows_presets_first(self) -> None:
        import contextlib
        import io
        from unittest import mock

        from finta_scraper.cli import prompt_markets

        entries = load_market_catalog()
        first_catalog_choice = list(parse_numbered_menu_choice("1", entries).selectors)

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            with mock.patch("builtins.input", side_effect=["escanteios"]):
                self.assertEqual(prompt_markets(None), ["escanteios"])
        output = buffer.getvalue()
        self.assertIn("Principais", output)
        self.assertNotIn("MERCADOS", output)

        with contextlib.redirect_stdout(io.StringIO()):
            with mock.patch("builtins.input", side_effect=["d", "1"]):
                self.assertEqual(prompt_markets(None), first_catalog_choice)
            with mock.patch("builtins.input", side_effect=["d", "g", "1"]):
                self.assertEqual(prompt_markets(None), ["principais"])
            with mock.patch("builtins.input", side_effect=["q"]):
                self.assertIsNone(prompt_markets(None))

if __name__ == "__main__":
    unittest.main()
