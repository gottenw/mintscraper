from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from betazo_scraper.markets import (
    PRESETS,
    CatalogEntry,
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


def _m(name, raw, mid, period, label=None):
    return name, raw, label or (name if period == 0 else f"{name} — {period}"), mid, period


def _matches(selector: str, name, raw, mid, period, label=None, catalog=None) -> bool:
    filt = MarketFilter.from_selectors([selector], catalog=catalog)
    n, r, lb, mi, pe = _m(name, raw, mid, period, label)
    return filt.matches(n, r, lb, mi, pe)


class PresetTests(unittest.TestCase):
    def test_principais_only_regular_time(self) -> None:
        self.assertTrue(_matches("principais", "Resultado Final", "1X2", 1, 0))
        self.assertTrue(_matches("principais", "Total de Gols", "Total", 7, 0))
        self.assertTrue(_matches("principais", "Ambas Marcam", "Both to score", 11, 0))
        self.assertFalse(_matches("principais", "Resultado Final", "1X2", 1, 1))
        self.assertFalse(_matches("principais", "Placar Exato", "Correct Score", 30, 0))
        self.assertFalse(_matches("principais", "Cartões - Total", "Cards. Total", 302, 0))

    def test_resultado_handicap_and_totals(self) -> None:
        self.assertTrue(_matches("resultado", "Resultado Final", "1X2", 1, 2))
        self.assertTrue(_matches("resultado", "Handicap Europeu", "Euro Handicap", 6, 1))
        self.assertTrue(_matches("resultado", "Vencedor", "Moneyline", 5, -100))
        self.assertFalse(_matches("resultado", "Total de Gols", "Total", 7, 0))

        self.assertTrue(_matches("1x2", "Resultado Final", "1X2", 1, 1))
        self.assertTrue(_matches("dupla-chance", "Dupla Chance", "Double Chance", 2, 0))
        self.assertTrue(_matches("empate-anula", "Empate Anula", "Draw no bet", 4, 2))
        self.assertTrue(_matches("handicap", "Handicap", "Spread", 3, 0))
        self.assertTrue(_matches("handicap", "Handicap Europeu", "Euro Handicap", 6, 0))
        self.assertFalse(_matches("handicap", "Total de Gols", "Total", 7, 0))

        self.assertTrue(_matches("total-gols", "Total de Gols", "Total", 7, 1))
        self.assertTrue(_matches("total-gols", "Total para o time mandante", "Total for Team1", 8, 0))
        self.assertTrue(_matches("total-gols", "Total para o time visitante", "Total for Team2", 9, 2))
        self.assertTrue(_matches("total-gols", "3 alternativas - Total", "3Way Total", 314, 0))
        self.assertFalse(_matches("total-gols", "Ambas Marcam", "Both to score", 11, 0))

    def test_other_presets(self) -> None:
        self.assertTrue(_matches("ambas-marcam", "Ambas Marcam", "Both to score", 11, 1))
        self.assertTrue(_matches("par-impar", "Par ou Ímpar", "Odd/Even", 10, 0))
        self.assertTrue(_matches("placar", "Placar Exato", "Correct Score", 30, 0))
        self.assertTrue(_matches("jogadores", "Anytime para marcar", "Player to Score", 383, 0))
        self.assertTrue(_matches("cartoes", "Cartões - Total", "Cards. Total", 302, 0))
        self.assertTrue(_matches("para-classificar", "Vencedor", "Moneyline", 5, -100))
        self.assertFalse(_matches("para-classificar", "Vencedor", "Moneyline", 5, 0))
        self.assertTrue(_matches("tempo-regulamentar", "Anything", "X", 999, 0))
        self.assertFalse(_matches("tempo-regulamentar", "Anything", "X", 999, 1))
        self.assertTrue(_matches("primeiro-tempo", "Anything", "X", 999, 1))
        self.assertTrue(_matches("segundo-tempo", "Anything", "X", 999, 2))
        self.assertTrue(_matches("todos", "Anything", "X", 999, 1))

    def test_type_tokens_and_globs(self) -> None:
        self.assertTrue(_matches("mid:7:1", "Total de Gols", "Total", 7, 1))
        self.assertFalse(_matches("mid:7:1", "Total de Gols", "Total", 7, 0))
        self.assertTrue(_matches("tipo:7", "Total de Gols", "Total", 7, 2))
        self.assertTrue(_matches("mid:5:-100", "Vencedor", "Moneyline", 5, -100))
        self.assertTrue(_matches("*1o tempo*", "Total de Gols", "Total", 7, 1, label="Total de Gols — 1º Tempo"))
        self.assertTrue(_matches("*gols*", "Total de Gols", "Total", 7, 0))
        self.assertFalse(_matches("*gols*", "Ambas Marcam", "Both to score", 11, 0))

    def test_catalog_resolution(self) -> None:
        catalog = [
            CatalogEntry(1, 0, "Resultado Final", "Resultado Final", "1X2", "Resultado (1x2)"),
            CatalogEntry(1, 1, "Resultado Final — 1º Tempo", "Resultado Final", "1X2", "Resultado (1x2)"),
            CatalogEntry(7, 0, "Total de Gols", "Total de Gols", "Total", "Total de Gols"),
        ]
        # rotulo do catalogo resolve para (market_id, periodo)
        self.assertTrue(_matches("Resultado Final", "Resultado Final", "1X2", 1, 0, catalog=catalog))
        self.assertFalse(_matches("Resultado Final", "Resultado Final", "1X2", 1, 1, catalog=catalog))
        self.assertTrue(_matches("Resultado Final — 1º Tempo", "Resultado Final", "1X2", 1, 1, catalog=catalog))
        # nome cru em ingles resolve para o market_id (todos os periodos)
        self.assertTrue(_matches("1X2", "Resultado Final", "1X2", 1, 1, catalog=catalog))
        self.assertTrue(_matches("Total", "Total de Gols", "Total", 7, 0, catalog=catalog))
        # nome sem entrada no catalogo falha alto (nada silenciosamente vazio)
        with self.assertRaises(MarketSelectionError):
            MarketFilter.from_selectors(["inexistente"], catalog=catalog)
        # sem catalogo (testes/scripts) mantem o match exato como antes
        self.assertFalse(_matches("inexistente", "Resultado Final", "1X2", 1, 0))

    def test_unknown_selector_reports_preset_ids(self) -> None:
        with self.assertRaises(MarketSelectionError) as ctx:
            MarketFilter.from_selectors(["escanteiosx"], catalog=load_market_catalog())
        message = str(ctx.exception)
        self.assertIn("escanteiosx", message)
        self.assertIn("escanteios", message)

    def test_invalid_and_filter_events(self) -> None:
        with self.assertRaises(MarketSelectionError):
            MarketFilter.from_selectors([])
        with self.assertRaises(MarketSelectionError):
            MarketFilter.from_selectors([",", " "])

        events = [
            {"event_id": "1", "markets": [
                {"market_id": "1", "market": "Resultado Final", "market_raw": "1X2", "label": "Resultado Final", "period": 0},
                {"market_id": "7", "market": "Total de Gols", "market_raw": "Total", "label": "Total de Gols", "period": 0},
            ]},
            {"event_id": "2", "markets": [
                {"market_id": "30", "market": "Placar Exato", "market_raw": "Correct Score", "label": "Placar Exato", "period": 0},
            ]},
        ]
        kept, dropped = filter_events(events, MarketFilter.from_selectors(["1x2"]))
        self.assertEqual([e["event_id"] for e in kept], ["1"])
        self.assertEqual([m["market_id"] for m in kept[0]["markets"]], ["1"])
        self.assertEqual(dropped, 1)
        kept2, dropped2 = filter_events(events, MarketFilter.from_selectors(["mid:1:0", "mid:30:0"]))
        self.assertEqual([e["event_id"] for e in kept2], ["1", "2"])
        self.assertEqual(dropped2, 0)

    def test_escanteios_preset(self) -> None:
        filt = MarketFilter.from_selectors(["escanteios", "corners"])
        self.assertEqual(len(filt.presets), 1)
        self.assertEqual(filt.presets[0].id, "escanteios")
        # market_id do catalogo de escanteios casa direto
        self.assertTrue(filt.matches("Total - Escanteios", "Corners. Total", "Total - Escanteios", 24, 0))
        self.assertTrue(filt.matches("Handicap - Escanteios", "Corners. Handicap", "Handicap - Escanteios", 22, 1))
        # glob cobre rotulos em portugues que ainda nao estao em market_ids
        self.assertTrue(filt.matches("Escanteios", "Corners", "Escanteios", 999, 0))
        self.assertFalse(filt.matches("Resultado Final", "1X2", "Resultado Final", 1, 0))


class MenuAndCatalogTests(unittest.TestCase):
    def test_bundled_catalog_and_menu(self) -> None:
        entries = load_market_catalog()
        self.assertEqual(len(entries), 36)
        by_key = {(e.market_id, e.period): e for e in entries}
        self.assertEqual(by_key[(1, 0)].label, "Resultado Final")
        self.assertEqual(by_key[(1, 1)].label, "Resultado Final — 1º Tempo")
        self.assertEqual(by_key[(5, -100)].category, "Para se Classificar")
        self.assertEqual(by_key[(383, 0)].market, "Anytime para marcar")

        menu = format_numbered_menu(entries)
        self.assertIn("MERCADOS BETAZO DISPONIVEIS (36)", menu)
        self.assertIn("Resultado Final", menu)
        self.assertIn("-- Total de Gols --", menu)

        decision = parse_numbered_menu_choice("1", entries)
        self.assertEqual(decision.action, "select")
        self.assertEqual(decision.selectors, ("mid:1:0",))
        decision = parse_numbered_menu_choice("5-7", entries)
        self.assertEqual(
            decision.selectors,
            tuple(f"mid:{entries[i].market_id}:{entries[i].period}" for i in range(4, 7)),
        )
        self.assertEqual(parse_numbered_menu_choice("", entries).selectors, ("principais",))
        self.assertEqual(parse_numbered_menu_choice("t", entries).selectors, ("todos",))
        self.assertEqual(parse_numbered_menu_choice("g", entries).action, "groups")
        self.assertEqual(parse_numbered_menu_choice("q", entries).action, "quit")
        for bad in ("9999", "1-9999", "abc", "1,9999"):
            decision = parse_numbered_menu_choice(bad, entries)
            self.assertEqual(decision.action, "invalid", bad)
            self.assertIsNotNone(decision.error)

    def test_preset_menu(self) -> None:
        menu = format_menu()
        table = format_preset_table()
        for preset in PRESETS:
            self.assertIn(preset.label, menu)
            self.assertIn(preset.id, table)
        self.assertEqual(parse_menu_choice(""), (["principais"], None))
        self.assertEqual(parse_menu_choice("0"), (["todos"], None))
        chosen, error = parse_menu_choice("1, 5")
        self.assertIsNone(error)
        self.assertEqual(chosen, ["principais", PRESETS[4].id])
        chosen, error = parse_menu_choice("nao-existe")
        self.assertIsNone(chosen)
        self.assertIsNotNone(error)

    def test_learned_catalog(self) -> None:
        events = [
            {
                "detail": "full",
                "markets": [
                    {"market_id": "1", "period": 0, "market": "Resultado Final", "market_raw": "1X2", "label": "Resultado Final", "market_category": "Resultado (1x2)"},
                    {"market_id": "999", "period": 0, "market": "Mercado Novo", "market_raw": "New Market", "label": "Mercado Novo", "market_category": "Outros"},
                ],
            },
            {
                "detail": "summary",
                "markets": [{"market_id": "888", "period": 0, "market": "Ignorado", "label": "Ignorado"}],
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp)
            added = save_learned_catalog(profile, events)
            self.assertEqual(added, 1)
            self.assertTrue((profile / "market_catalog.json").exists())
            entries = load_market_catalog(profile)
            keys = {(e.market_id, e.period) for e in entries}
            self.assertIn((999, 0), keys)
            self.assertNotIn((888, 0), keys)
            self.assertEqual(len(entries), 37)
            self.assertEqual(save_learned_catalog(profile, events), 0)


class InteractiveMenuTests(unittest.TestCase):
    def test_prompt_markets_shows_presets_first(self) -> None:
        import contextlib
        import io
        from unittest import mock

        from betazo_scraper.cli import prompt_markets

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
