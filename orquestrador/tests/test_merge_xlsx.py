from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from orquestrador.merge_xlsx import (  # noqa: E402
    coerce,
    main,
    merge_csvs,
    safe_sheet_name,
)


class CoerceTests(unittest.TestCase):
    def test_numbers_and_dates(self) -> None:
        self.assertEqual(coerce("42"), 42)
        self.assertEqual(coerce("-7"), -7)
        self.assertEqual(coerce("1.53"), 1.53)
        self.assertEqual(coerce("2026-12-17"), date(2026, 12, 17))
        self.assertIsNone(coerce(""))
        self.assertIsNone(coerce(None))

    def test_keeps_text(self) -> None:
        for value in (
            "Mais de 8,5",
            "0150",
            "+5",
            "2026-12-17T14:00:00Z",
            "50--1.5-0-0-0",
            "2cgkz3fsmosz",
            "inf",
            "nan",
            "1e5x",
        ):
            self.assertEqual(coerce(value), value, value)


class SheetNameTests(unittest.TestCase):
    def test_sanitizes_and_truncates(self) -> None:
        used: set[str] = set()
        self.assertEqual(safe_sheet_name("finta", used), "finta")
        self.assertEqual(safe_sheet_name("a[b]:c/d", used), "a_b__c_d")
        self.assertEqual(len(safe_sheet_name("x" * 80, used)), 31)

    def test_deduplicates_case_insensitively(self) -> None:
        used: set[str] = set()
        self.assertEqual(safe_sheet_name("resumo", used), "resumo")
        self.assertEqual(safe_sheet_name("Resumo", used), "Resumo (2)")
        self.assertEqual(safe_sheet_name("resumo", used), "resumo (3)")

    def test_reserved_and_empty(self) -> None:
        used: set[str] = set()
        self.assertEqual(safe_sheet_name("History", used), "hist")
        self.assertEqual(safe_sheet_name("  ", used), "planilha")


class MergeCsvsTests(unittest.TestCase):
    def _write(self, root: Path, name: str, content: str) -> Path:
        path = root / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_merges_all_csvs_into_one_workbook(self) -> None:
        from openpyxl import load_workbook

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            finta = self._write(
                root,
                "finta.csv",
                "event_date,home_team,odd\n2026-12-17,Time A,1.5\n2026-12-18,Time B,2.25\n",
            )
            betazo = self._write(
                root,
                "betazo.csv",
                "event_date,market,line\n2026-12-17,Total - Escanteios,7.5\n",
            )
            before = {p.name: p.read_bytes() for p in (finta, betazo)}

            out = merge_csvs(root)
            self.assertEqual(out, root / "odds.xlsx")
            self.assertTrue(out.exists())

            # os CSVs continuam intactos
            for path in (finta, betazo):
                self.assertEqual(path.read_bytes(), before[path.name])

            workbook = load_workbook(out, read_only=True)
            self.assertEqual(workbook.sheetnames, ["resumo", "tudo", "betazo", "finta"])

            tudo = list(workbook["tudo"].iter_rows(values_only=True))
            self.assertEqual(tudo[0], ("site", "event_date", "market", "line", "home_team", "odd"))
            self.assertEqual(tudo[1], ("betazo", datetime(2026, 12, 17), "Total - Escanteios", 7.5, None, None))
            self.assertEqual(tudo[2], ("finta", datetime(2026, 12, 17), None, None, "Time A", 1.5))
            self.assertEqual(tudo[3], ("finta", datetime(2026, 12, 18), None, None, "Time B", 2.25))

            resumo = list(workbook["resumo"].iter_rows(values_only=True))
            self.assertEqual(resumo[0], ("aba", "arquivo", "linhas", "colunas", "tamanho_kb"))
            self.assertEqual(resumo[1][0:3], ("betazo", "betazo.csv", 1))
            self.assertEqual(resumo[2][0:3], ("finta", "finta.csv", 2))
            self.assertEqual(resumo[3][0:3], ("tudo", "betazo.csv + finta.csv", 3))

            self.assertEqual(workbook["finta"].max_row, 3)
            self.assertEqual(workbook["betazo"].max_row, 2)
            workbook.close()

    def test_empty_csv_keeps_header_only_sheet(self) -> None:
        from openpyxl import load_workbook

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "a.csv", "x,y\n")
            self._write(root, "b.csv", "")
            out = merge_csvs(root)
            workbook = load_workbook(out, read_only=True)
            self.assertEqual(list(workbook["a"].iter_rows(values_only=True)), [("x", "y")])
            self.assertEqual(list(workbook["b"].iter_rows(values_only=True)), [])
            workbook.close()

    def test_custom_output_path_and_missing_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "in"
            root.mkdir()
            self._write(root, "a.csv", "x\n1\n")
            out = Path(tmp) / "nested" / "planilha.xlsx"
            self.assertEqual(merge_csvs(root, out), out)
            self.assertTrue(out.exists())

            with self.assertRaises(FileNotFoundError):
                merge_csvs(Path(tmp) / "nao-existe")
            empty = Path(tmp) / "vazio"
            empty.mkdir()
            with self.assertRaises(FileNotFoundError):
                merge_csvs(empty)

    def test_cli_main(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "a.csv", "x\n1\n")
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main([str(root)])
            self.assertEqual(code, 0)
            self.assertIn("odds.xlsx", buffer.getvalue())

            error = io.StringIO()
            with contextlib.redirect_stderr(error):
                code = main([str(Path(tmp) / "nao-existe")])
            self.assertEqual(code, 2)
            self.assertIn("pasta nao encontrada", error.getvalue())


if __name__ == "__main__":
    unittest.main()
