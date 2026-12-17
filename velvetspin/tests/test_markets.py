from __future__ import annotations

import tempfile
import unittest
from collections import Counter
from pathlib import Path

from velvetspin_scraper.markets import (
    PRESETS,
    CatalogEntry,
    MarketFilter,
    MarketSelectionError,
    canonical_market_name,
    derive_label,
    filter_events,
    format_menu,
    format_numbered_menu,
    format_preset_table,
    load_market_catalog,
    parse_menu_choice,
    parse_numbered_menu_choice,
    save_learned_catalog,
)


def _matches(selector: str, name: str, type_id: int | None = None, groups=(), catalog=None) -> bool:
    filt = MarketFilter.from_selectors([selector], catalog=catalog)
    return filt.matches(name, type_id, list(groups))


class PresetTests(unittest.TestCase):
    def test_principais(self) -> None:
        for name, type_id, groups in [
            ("Vencedor do encontro", 1, ["Principal"]),
            ("Total de gols", 18, ["Principal", "Gols"]),
            ("Ambas equipes marcam", 29, ["Principal"]),
            ("Handicap", 16, ["Principal", "Mercados Asiáticos"]),
        ]:
            self.assertTrue(_matches("principais", name, type_id, groups), name)
        self.assertFalse(_matches("principais", "Escanteios 1x2", 162, ["Escanteios"]))
        self.assertFalse(_matches("principais", "Casa - Total de Gols", 19, ["Team Specials", "Principal"]))

    def test_total_gols_and_btts(self) -> None:
        self.assertTrue(_matches("total-gols", "Total de gols", 18, ["Principal", "Gols"]))
        self.assertTrue(_matches("total-gols", "Casa - Total de Gols", 19, ["Team Specials"]))
        self.assertTrue(_matches("total-gols", "1º tempo - total de gols", 68, ["1° tempo"]))
        self.assertTrue(_matches("total-gols", "Gols exatos", 21, ["Gols"]))
        self.assertFalse(_matches("total-gols", "Ambas equipes marcam", 29, ["Principal"]))
        self.assertFalse(_matches("total-gols", "Escanteios 1x2", 162, ["Escanteios"]))

        self.assertTrue(_matches("ambas-marcam", "Ambas equipes marcam", 29, ["Principal"]))
        self.assertTrue(_matches("ambas-marcam", "1º tempo - ambas equipes marcam", 75, ["1° tempo"]))
        self.assertFalse(
            _matches("ambas-marcam", "1º tempo - 1x2 e ambas equipes marcam", 78, ["1° tempo"])
        )
        self.assertFalse(_matches("ambas-marcam", "Chance dupla e ambas equipes marcam", 546, ["Combo"]))

    def test_corners_cards_and_halves(self) -> None:
        self.assertTrue(_matches("escanteios", "Total de escanteios", 166, ["Principal", "Escanteios"]))
        self.assertTrue(_matches("escanteios", "1º tempo - total de escanteios", 177, ["1° tempo"]))
        self.assertFalse(_matches("escanteios", "Total de gols", 18, ["Principal", "Gols"]))

        self.assertTrue(_matches("cartoes", "Cartões 1x2", 136, ["Cartões", "Estatísticas"]))
        self.assertTrue(_matches("cartoes", "2º tempo - Cartões", 151, ["2° tempo", "Cartões"]))
        self.assertTrue(_matches("cartoes", "Jogador - Receber Cartão", 31125, ["Especiais de Jogadores"]) is False)

        self.assertTrue(_matches("primeiro-tempo", "1º tempo - 1x2", 60, ["Insights", "Criar Aposta"]))
        self.assertTrue(_matches("primeiro-tempo", "1x2 (partida) & 1º tempo - ambos os times marcam", 31065, ["Combo"]))
        self.assertFalse(_matches("primeiro-tempo", "2º tempo - 1x2", 83, ["2° tempo"]))
        self.assertTrue(_matches("segundo-tempo", "2º tempo - 1x2", 83, ["2° tempo"]))

    def test_group_presets(self) -> None:
        self.assertTrue(_matches("combo", "1x2 e total", 37, ["Combo"]))
        self.assertTrue(_matches("jogadores", "Jogador para Marcar Gol", 21001, ["Principal", "Criar Aposta", "Especiais de Jogadores"]))
        self.assertTrue(_matches("estatisticas", "Total de Faltas", 15740, ["Estatísticas"]))
        self.assertTrue(_matches("grupo-principal", "Vencedor do encontro", 1, ["Principal"]))
        self.assertFalse(_matches("grupo-principal", "Total de gols", 18, ["Gols"]))

    def test_globs_and_type_tokens(self) -> None:
        self.assertTrue(_matches("tipo:18", "qualquer nome", 18, []))
        self.assertTrue(_matches("type 19", "outra coisa", 19, []))
        self.assertTrue(_matches("*escanteio*", "Primeiro escanteio", 163, []))
        self.assertTrue(_matches("Total de gols", "Total de gols", 18, []))
        self.assertFalse(_matches("Total de gols", "Casa - Total de Gols", 19, []))

    def test_catalog_label_resolves_to_type_id(self) -> None:
        catalog = [
            CatalogEntry(1, "Vencedor do encontro", "Principal"),
            CatalogEntry(19, "Casa - Total de Gols", "Gols"),
        ]
        self.assertTrue(_matches("Vencedor do encontro", "1X2", 1, [], catalog=catalog))
        self.assertTrue(_matches("Casa - Total de Gols", "Lecce - Total de Gols", 19, [], catalog=catalog))
        self.assertTrue(_matches("casa - total de gols", "Lecce - Total de Gols", 19, [], catalog=catalog))

    def test_invalid_selectors(self) -> None:
        with self.assertRaises(MarketSelectionError):
            MarketFilter.from_selectors([])
        with self.assertRaises(MarketSelectionError):
            MarketFilter.from_selectors([",", " "])

    def test_unknown_selector_fails_loud_with_catalog(self) -> None:
        catalog = load_market_catalog()
        with self.assertRaises(MarketSelectionError) as ctx:
            MarketFilter.from_selectors(["nao-existe"], catalog=catalog)
        message = str(ctx.exception)
        self.assertIn("nao-existe", message)
        self.assertIn("escanteios", message)
        # sem catalogo o match exato continua valendo (compat)
        self.assertFalse(MarketFilter.from_selectors(["nao-existe"]).matches("Qualquer coisa"))

    def test_filter_events(self) -> None:
        events = [
            {
                "event_id": "1",
                "markets": [
                    {"market": "Vencedor do encontro", "type_id": 1, "groups": ["Principal"]},
                    {"market": "Total de escanteios", "type_id": 166, "groups": ["Escanteios", "Principal"]},
                ],
            },
            {
                "event_id": "2",
                "markets": [{"market": "Total de escanteios", "type_id": 166, "groups": ["Escanteios"]}],
            },
        ]
        kept, dropped = filter_events(events, MarketFilter.from_selectors(["1x2"]))
        self.assertEqual([e["event_id"] for e in kept], ["1"])
        self.assertEqual([m["market"] for m in kept[0]["markets"]], ["Vencedor do encontro"])
        self.assertEqual(dropped, 1)
        kept2, dropped2 = filter_events(events, MarketFilter.from_selectors(["escanteios"]))
        self.assertEqual([e["event_id"] for e in kept2], ["1", "2"])
        self.assertEqual(dropped2, 0)


class NumberedMenuTests(unittest.TestCase):
    def test_bundled_catalog_rendering_and_parsing(self) -> None:
        entries = load_market_catalog()
        self.assertGreater(len(entries), 50)
        menu = format_numbered_menu(entries)
        self.assertIn("MERCADOS VELVETSPIN DISPONIVEIS", menu)
        self.assertIn("Vencedor do encontro", menu)
        self.assertIn("-- Principal --", menu)

        decision = parse_numbered_menu_choice("1", entries)
        self.assertEqual(decision.action, "select")
        self.assertEqual(decision.selectors, (f"tipo:{entries[0].type_id}",))

        decision = parse_numbered_menu_choice("1-3", entries)
        self.assertEqual(
            decision.selectors,
            tuple(f"tipo:{entries[i].type_id}" for i in range(3)),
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


class CatalogLearningTests(unittest.TestCase):
    def test_canonical_market_name(self) -> None:
        self.assertEqual(canonical_market_name("Lecce - Total de Gols", "Lecce", "Inter"), "Casa - Total de Gols")
        self.assertEqual(canonical_market_name("1º tempo - Inter total", "Lecce", "Inter"), "1º tempo - Fora total")
        self.assertEqual(canonical_market_name("Total de gols", "Lecce", "Inter"), "Total de gols")
        self.assertEqual(
            canonical_market_name("1º tempo - FC Kairat Almaty total", "Twente", "FC Kairat Almaty"),
            "1º tempo - Fora total",
        )

    def test_derive_label(self) -> None:
        self.assertEqual(derive_label(Counter({"Total de gols": 5})), "Total de gols")
        self.assertEqual(
            derive_label(Counter({"Chance dupla e total 1,5": 1, "Chance dupla e total 2,5": 2})),
            "Chance dupla e total …",
        )
        self.assertEqual(
            derive_label(Counter({"Casa - Total de Gols": 1, "Fora - Total de Gols": 1})),
            "Casa - Total de Gols",
        )

    def test_save_and_load_learned_catalog(self) -> None:
        events = [
            {
                "detail": "full",
                "home": "Lecce",
                "away": "Inter",
                "markets": [
                    {"type_id": 1, "market": "Vencedor do encontro", "group": "Principal"},
                    {"type_id": 18, "market": "Total de gols", "group": "Gols"},
                    {"type_id": 19, "market": "Lecce - Total de Gols", "group": "Gols"},
                    {"type_id": 70001, "market": "Mercado Novo", "group": "Extra"},
                ],
            },
            {
                "detail": "full",
                "home": "Ajax",
                "away": "Getafe",
                "markets": [
                    {"type_id": 19, "market": "Ajax - Total de Gols", "group": "Gols"},
                ],
            },
            {
                "detail": "summary",
                "home": "A",
                "away": "B",
                "markets": [{"type_id": 88888, "market": "Nao deve entrar", "group": None}],
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp)
            added = save_learned_catalog(profile, events)
            self.assertEqual(added, 1)
            learned_file = profile / "market_catalog.json"
            self.assertTrue(learned_file.exists())
            entries = load_market_catalog(profile)
            by_type = {entry.type_id: entry for entry in entries}
            self.assertEqual(by_type[19].label, "Casa - Total de Gols")
            self.assertEqual(by_type[70001].label, "Mercado Novo")
            self.assertNotIn(88888, by_type)
            self.assertIn(1, by_type)
            self.assertEqual(save_learned_catalog(profile, events), 0)


class InteractiveMenuTests(unittest.TestCase):
    def test_prompt_markets_shows_presets_first(self) -> None:
        import contextlib
        import io
        from unittest import mock

        from velvetspin_scraper.cli import prompt_markets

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
