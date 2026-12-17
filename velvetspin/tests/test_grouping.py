from __future__ import annotations

import unittest

from velvetspin_scraper.grouping import display_group, menu_group_label, norm_text


class GroupingTests(unittest.TestCase):
    def test_norm_text_handles_ordinals_and_accents(self) -> None:
        self.assertEqual(norm_text("1º tempo"), "1o tempo")
        self.assertEqual(norm_text("1° tempo"), "1o tempo")
        self.assertEqual(norm_text("Cartões"), "cartoes")
        self.assertEqual(norm_text("Flash⚡"), "flash")
        self.assertEqual(norm_text("Mercados Asiáticos"), "mercados asiaticos")
        self.assertEqual(norm_text("  Total   de Gols "), "total de gols")

    def test_display_group_prefers_specific_group(self) -> None:
        self.assertEqual(display_group(["Principal", "Gols", "Insights", "Criar Aposta"]), "Gols")
        self.assertEqual(
            display_group(["Principal", "Criar Aposta", "Especiais de Jogadores"]),
            "Especiais de Jogadores",
        )
        self.assertEqual(display_group(["Principal", "Cartões", "Estatísticas"]), "Cartões")
        self.assertIsNone(display_group([]))

    def test_menu_group_label(self) -> None:
        self.assertEqual(menu_group_label("1° tempo"), "1º tempo")
        self.assertEqual(menu_group_label("Flash⚡"), "Flash⚡")
        self.assertEqual(menu_group_label(None), "Outros")


if __name__ == "__main__":
    unittest.main()
