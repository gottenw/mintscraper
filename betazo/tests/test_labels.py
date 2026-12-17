from __future__ import annotations

import unittest

from betazo_scraper.labels import (
    category_label,
    display_label,
    fmt_line,
    friendly_selection,
    norm_text,
    period_name_pt,
)


class LabelTests(unittest.TestCase):
    def test_norm_text(self) -> None:
        self.assertEqual(norm_text("Resultado Final — 1º Tempo"), "resultado final 1o tempo")
        self.assertEqual(norm_text("Ambas Marcam"), "ambas marcam")
        self.assertEqual(norm_text("Cartões - Total"), "cartoes - total")

    def test_period_and_category(self) -> None:
        self.assertEqual(period_name_pt(0), "Tempo Regulamentar")
        self.assertEqual(period_name_pt(1), "1º Tempo")
        self.assertEqual(period_name_pt(2), "2º Tempo")
        self.assertEqual(period_name_pt(-100), "Para se Classificar")
        self.assertEqual(period_name_pt(99, "Some period"), "Some period")
        self.assertEqual(period_name_pt(99), "Período 99")

        self.assertEqual(category_label(1, {}), "Resultado (1x2)")
        self.assertEqual(category_label(7, {}), "Total de Gols")
        self.assertEqual(category_label(383, {}), "Jogadores (Anytime para marcar)")
        self.assertEqual(category_label(999, {"derivation_category": "correct_score"}), "Placar Exato")
        self.assertEqual(category_label(999, {"category": "unknown"}), "Outros")

    def test_display_label_and_fmt_line(self) -> None:
        self.assertEqual(display_label("Resultado Final", 0, "Tempo Regulamentar"), "Resultado Final")
        self.assertEqual(display_label("Resultado Final", 1, "1º Tempo"), "Resultado Final — 1º Tempo")
        self.assertEqual(fmt_line(2.5), "2.5")
        self.assertEqual(fmt_line(2.0), "2")
        self.assertEqual(fmt_line(-0.25), "-0.25")
        self.assertIsNone(fmt_line(None))

    def test_friendly_selection(self) -> None:
        def fs(mid, raw, kind=None, sel=None, line=None):
            return friendly_selection(
                market_id=mid,
                home="Lecce",
                away="Inter",
                kind=kind,
                raw_name=raw,
                selection=sel or {},
                line_value=line,
            )

        self.assertEqual(fs(1, "1", "home", {"handicap": 0, "total": 0}), "Lecce")
        self.assertEqual(fs(1, "X", "draw"), "Empate")
        self.assertEqual(fs(1, "2", "away"), "Inter")
        self.assertEqual(fs(2, "1X", "dc_1x"), "Lecce ou Empate")
        self.assertEqual(fs(2, "12", "dc_12"), "Lecce ou Inter")
        self.assertEqual(fs(2, "X2", "dc_x2"), "Empate ou Inter")
        self.assertEqual(fs(3, "AH1(-0.5)", "home", line=-0.5), "Lecce (-0.5)")
        self.assertEqual(fs(4, "AH2(0.0)/DNB", "away"), "Inter")
        self.assertEqual(fs(6, "EHX(+1.0)", "draw"), "Empate (+1.0)")
        self.assertEqual(fs(7, "TO(2.5)", "over", {"total": 2.5}, 2.5), "Mais de 2.5")
        self.assertEqual(fs(7, "TU(2.5)", "under", {"total": 2.5}, 2.5), "Menos de 2.5")
        self.assertEqual(fs(11, "Both to score", "bts_yes"), "Sim")
        self.assertEqual(fs(11, "One scoreless", "bts_no"), "Não")
        self.assertEqual(fs(10, "Odd", None), "Ímpar")
        self.assertEqual(fs(10, "Even", None), "Par")
        self.assertEqual(fs(30, "Score (1:0)", None), "1:0")
        self.assertEqual(fs(314, "Exact(5) - 3-way", None), "Exatamente 5 gols")
        self.assertEqual(fs(314, "Over(3.0) - 3-way", "over", {"total": 3.0}, 3.0), "Mais de 3 gols")
        self.assertEqual(fs(383, "Player to Score", "bts_yes", {"playerName": "Flores, Leonardo"}), "Flores, Leonardo (marca)")
        self.assertEqual(fs(383, "Seleção", "bts_no", {"playerName": "Pons, Luciano"}), "Pons, Luciano (não marca)")
        self.assertEqual(fs(302, "TO(1.5) - Cards", "over", {"total": 1.5}, 1.5), "Mais de 1.5 cartões")


if __name__ == "__main__":
    unittest.main()
