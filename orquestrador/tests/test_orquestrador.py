from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from orquestrador.orquestrador import (  # noqa: E402
    DEFAULT_MARKETS,
    SITE_ORDER,
    SITES,
    SiteSpec,
    build_command,
    count_csv_rows,
    format_table,
    main,
    parse_site_arg,
    parse_site_menu_choice,
    parse_sites,
    requested_presets,
    resolve_market_args,
    run_site,
    run_sites,
    site_unsupported_reason,
    write_summary,
)

FAKE_MAIN = '''
import argparse
p = argparse.ArgumentParser()
p.add_argument("-o", "--output", required=True)
p.add_argument("--json", dest="json_output")
p.add_argument("--markets")
p.add_argument("--all-markets", action="store_true")
p.add_argument("--tz")
p.add_argument("--max-events")
p.add_argument("--concurrency")
p.add_argument("--timeout", type=float)
p.add_argument("--pretty", action="store_true")
p.add_argument("--verbose", action="store_true")
p.add_argument("--no-menu", action="store_true")
a, extra = p.parse_known_args()
with open(a.output, "w", encoding="utf-8", newline="") as fh:
    fh.write("event_date,event_time,home_team,away_team,market,selection,odd\\n")
    fh.write("2026-12-17,17:00,A,B,1X2,A,1.5\\n")
    fh.write("2026-12-17,17:00,A,B,Total,Mais de 2.5,1.9\\n")
if a.json_output:
    open(a.json_output, "w", encoding="utf-8").write("{}")
print("fake ok", a.markets, a.all_markets, extra)
'''

BAD_MAIN = "import sys\nprint('falhou de proposito')\nsys.exit(2)\n"
SLEEP_MAIN = "import time\ntime.sleep(5)\n"


def _make_fake_project(workspace: Path, dirname: str, module: str, main_code: str) -> None:
    pkg = workspace / dirname / module
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "__main__.py").write_text(main_code, encoding="utf-8")


class ParsingAndCommandTests(unittest.TestCase):
    def test_parse_sites(self) -> None:
        self.assertEqual(parse_sites("todos"), list(SITE_ORDER))
        self.assertEqual(parse_sites("all"), list(SITE_ORDER))
        self.assertEqual(parse_sites("betazo, finta, betazo"), ["betazo", "finta"])
        with self.assertRaises(ValueError):
            parse_sites("finta,inexistente")

    def test_parse_site_arg(self) -> None:
        self.assertEqual(parse_site_arg('finta:--no-browser --show-browser'), ("finta", ["--no-browser", "--show-browser"]))
        self.assertEqual(parse_site_arg("betazo:--base-url https://x"), ("betazo", ["--base-url", "https://x"]))
        with self.assertRaises(ValueError):
            parse_site_arg("finta --no-browser")
        with self.assertRaises(ValueError):
            parse_site_arg("outro:--flag")

    def test_parse_site_menu_choice(self) -> None:
        names = list(SITE_ORDER)
        self.assertEqual(parse_site_menu_choice("", names), names)
        self.assertEqual(parse_site_menu_choice("t", names), names)
        self.assertIsNone(parse_site_menu_choice("q", names))
        self.assertEqual(parse_site_menu_choice("3,1", names), ["betazo", "finta"])
        self.assertEqual(parse_site_menu_choice("2-3", names), ["99play", "betazo"])
        self.assertEqual(parse_site_menu_choice("betazo, 4", names), ["betazo", "velvetspin"])
        for bad in ("9", "2-9", "abc", "1,abc"):
            with self.assertRaises(ValueError):
                parse_site_menu_choice(bad, names)

    def test_build_command_interactive(self) -> None:
        site = SITES["betazo"]
        csv_path = Path("/tmp/out/betazo.csv")
        cmd = build_command(site, csv_path=csv_path, interactive=True)
        self.assertIn("-o", cmd)
        self.assertNotIn("--markets", cmd)
        self.assertNotIn("--all-markets", cmd)
        self.assertNotIn("--no-menu", cmd)
        cmd2 = build_command(site, csv_path=csv_path, markets="principais", interactive=False)
        self.assertIn("--markets", cmd2)
        self.assertIn("--no-menu", cmd2)

    def test_resolve_market_args(self) -> None:
        self.assertEqual(resolve_market_args("finta", None, False, {}), (DEFAULT_MARKETS, False))
        self.assertEqual(resolve_market_args("finta", "resultado", False, {}), ("resultado", False))
        self.assertEqual(resolve_market_args("finta", None, True, {}), (None, True))
        self.assertEqual(resolve_market_args("finta", "resultado", True, {"finta": "todos"}), ("todos", False))
        self.assertEqual(resolve_market_args("finta", None, True, {"betazo": "principais"}), (None, True))

    def test_build_command_defaults_and_overrides(self) -> None:
        site = SITES["99play"]
        csv_path = Path("/tmp/out/99play.csv")
        cmd = build_command(site, csv_path=csv_path)
        self.assertEqual(cmd[:2], [sys.executable, "-m"])
        self.assertEqual(cmd[2], "play99_scraper")
        self.assertIn("-o", cmd)
        self.assertEqual(cmd[cmd.index("-o") + 1], str(csv_path))
        self.assertEqual(cmd[cmd.index("--markets") + 1], "principais")
        self.assertIn("--no-menu", cmd)
        self.assertNotIn("--json", cmd)
        self.assertNotIn("--all-markets", cmd)

        json_path = Path("/tmp/out/99play.json")
        cmd = build_command(
            site,
            csv_path=csv_path,
            json_path=json_path,
            all_markets=True,
            tz="UTC",
            max_events=10,
            concurrency=2,
            http_timeout=45.0,
            pretty=True,
            verbose=True,
            extra_args=["--max-rounds", "6"],
        )
        self.assertIn("--json", cmd)
        self.assertEqual(cmd[cmd.index("--json") + 1], str(json_path))
        self.assertIn("--all-markets", cmd)
        self.assertNotIn("--markets", cmd)
        self.assertEqual(cmd[cmd.index("--tz") + 1], "UTC")
        self.assertEqual(cmd[cmd.index("--max-events") + 1], "10")
        self.assertEqual(cmd[cmd.index("--concurrency") + 1], "2")
        self.assertEqual(cmd[cmd.index("--timeout") + 1], "45.0")
        self.assertIn("--pretty", cmd)
        self.assertIn("--verbose", cmd)
        self.assertEqual(cmd[-3:], ["--no-menu", "--max-rounds", "6"])

    def test_site_specs_all_exist(self) -> None:
        for name, site in SITES.items():
            self.assertEqual(site.name, name)
            self.assertTrue((WORKSPACE_ROOT / site.project_dirname / site.module / "__init__.py").exists(), name)


class CsvAndSummaryTests(unittest.TestCase):
    def test_count_csv_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.csv"
            path.write_text('a,b\n1,"x,y"\n2,"z"\n', encoding="utf-8")
            self.assertEqual(count_csv_rows(path), 2)
            self.assertEqual(count_csv_rows(Path(tmp) / "missing.csv"), 0)

    def test_format_table(self) -> None:
        results = [
            {"site": "finta", "status": "ok", "duration_s": 12.34, "rows": 100, "csv": "finta.csv", "error": None},
            {"site": "betazo", "status": "erro", "duration_s": 1.0, "rows": 0, "csv": "betazo.csv", "error": "exit code 2"},
        ]
        table = format_table(results)
        self.assertIn("Site", table)
        self.assertIn("finta", table)
        self.assertIn("12.3s", table)
        self.assertIn("exit code 2", table)

    def test_write_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            results = [
                {"site": "finta", "status": "ok", "rows": 5, "csv": "finta.csv", "error": None},
            ]
            path = write_summary(out, results, started_at="2026-12-17T09:00:00-03:00", duration_s=3.21, mode="sequencial", global_markets="principais")
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["mode"], "sequencial")
            self.assertEqual(payload["markets"], "principais")
            self.assertAlmostEqual(payload["duration_s"], 3.21)
            self.assertIn("finta", payload["sites"])
            results_cancel = [
                {"site": "finta", "status": "ok", "rows": 5, "csv": "finta.csv", "error": None},
                {"site": "betazo", "status": "cancelado", "rows": 0, "csv": "betazo.csv", "error": None},
            ]
            path2 = write_summary(out / "sub", results_cancel, started_at="x", duration_s=1.0, mode="menu interativo (sequencial)", global_markets="menu")
            payload2 = json.loads(path2.read_text(encoding="utf-8"))
            self.assertTrue(payload2["ok"])


class RunSiteTests(unittest.TestCase):
    def test_run_site_ok_and_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = base / "ws"
            out_dir = base / "saida"
            _make_fake_project(workspace, "fake", "fake_scraper", FAKE_MAIN)
            site = SiteSpec("fake", "fake", "fake_scraper")
            result = run_site(
                site,
                workspace_dir=workspace,
                out_dir=out_dir,
                markets="principais",
                all_markets=False,
                extra_args=["--custom-flag", "x"],
            )
            self.assertEqual(result["status"], "ok", result)
            self.assertEqual(result["exit_code"], 0)
            self.assertEqual(result["rows"], 2)
            self.assertTrue((out_dir / "fake.csv").exists())
            self.assertTrue((out_dir / "logs" / "fake.log").exists())
            self.assertIn("fake ok principais False ['--custom-flag', 'x']", (out_dir / "logs" / "fake.log").read_text(encoding="utf-8"))
            self.assertEqual(result["markets"], "principais")

    def test_run_site_error_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = base / "ws"
            out_dir = base / "saida"
            _make_fake_project(workspace, "bad", "bad_scraper", BAD_MAIN)
            site = SiteSpec("bad", "bad", "bad_scraper")
            result = run_site(site, workspace_dir=workspace, out_dir=out_dir, markets=None, all_markets=True)
            self.assertEqual(result["status"], "erro")
            self.assertEqual(result["exit_code"], 2)
            self.assertIn("exit code 2", result["error"])
            self.assertEqual(result["markets"], "todos")

    def test_run_site_missing_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_site(
                SiteSpec("naoexiste", "naoexiste", "naoexiste_scraper"),
                workspace_dir=Path(tmp),
                out_dir=Path(tmp) / "out",
                markets="principais",
                all_markets=False,
            )
            self.assertEqual(result["status"], "erro")
            self.assertIn("pasta do projeto nao encontrada", result["error"])

    def test_run_site_interactive_cancelled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = base / "ws"
            _make_fake_project(workspace, "cancel", "cancel_scraper", "print('menu cancelado')\n")
            result = run_site(
                SiteSpec("cancel", "cancel", "cancel_scraper"),
                workspace_dir=workspace,
                out_dir=base / "out",
                markets=None,
                all_markets=False,
                interactive=True,
            )
            self.assertEqual(result["status"], "cancelado")
            self.assertEqual(result["exit_code"], 0)
            self.assertIsNone(result["log"])
            self.assertEqual(result["markets"], "menu")
            self.assertTrue(result["interactive"])

    def test_run_site_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = base / "ws"
            _make_fake_project(workspace, "slow", "slow_scraper", SLEEP_MAIN)
            result = run_site(
                SiteSpec("slow", "slow", "slow_scraper"),
                workspace_dir=workspace,
                out_dir=base / "out",
                markets="principais",
                all_markets=False,
                process_timeout=0.3,
            )
            self.assertEqual(result["status"], "timeout")
            self.assertIn("excedeu", result["error"])


class RunSitesTests(unittest.TestCase):
    def test_run_sites_parallel_overrides_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = base / "ws"
            out_dir = base / "saida"
            _make_fake_project(workspace, "a", "a_scraper", FAKE_MAIN)
            _make_fake_project(workspace, "b", "b_scraper", FAKE_MAIN)
            specs = [SiteSpec("a", "a", "a_scraper"), SiteSpec("b", "b", "b_scraper")]
            results = run_sites(
                specs,
                workspace_dir=workspace,
                out_dir=out_dir,
                global_markets="principais",
                market_overrides={"b": "todos"},
                keep_json=True,
            )
            self.assertEqual([r["site"] for r in results], ["a", "b"])
            self.assertEqual([r["status"] for r in results], ["ok", "ok"])
            self.assertEqual(results[0]["markets"], "principais")
            self.assertEqual(results[1]["markets"], "todos")
            self.assertEqual(results[0]["json"], "a.json")
            self.assertTrue((out_dir / "a.csv").exists())
            self.assertTrue((out_dir / "a.json").exists())
            self.assertTrue((out_dir / "b.csv").exists())

    def test_run_sites_interactive_with_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = base / "ws"
            _make_fake_project(workspace, "a", "a_scraper", "print('menu cancelado')\n")
            _make_fake_project(workspace, "b", "b_scraper", FAKE_MAIN)
            specs = [SiteSpec("a", "a", "a_scraper"), SiteSpec("b", "b", "b_scraper")]
            results = run_sites(
                specs,
                workspace_dir=workspace,
                out_dir=base / "saida",
                global_markets=None,
                market_overrides={"b": "principais"},
                interactive=True,
            )
            self.assertEqual(results[0]["status"], "cancelado")
            self.assertTrue(results[0]["interactive"])
            self.assertEqual(results[1]["status"], "ok")
            self.assertFalse(results[1]["interactive"])
            self.assertEqual(results[1]["markets"], "principais")

    def test_run_sites_sequential(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = base / "ws"
            _make_fake_project(workspace, "a", "a_scraper", FAKE_MAIN)
            results = run_sites(
                [SiteSpec("a", "a", "a_scraper")],
                workspace_dir=workspace,
                out_dir=base / "saida",
                global_markets=None,
                global_all_markets=True,
                sequential=True,
            )
            self.assertEqual(results[0]["status"], "ok")
            self.assertEqual(results[0]["markets"], "todos")


class UnsupportedSiteTests(unittest.TestCase):
    def test_requested_presets(self) -> None:
        self.assertEqual(requested_presets("principais", False), {"principais"})
        self.assertEqual(requested_presets("principais, escanteios", False), {"principais", "escanteios"})
        self.assertEqual(requested_presets("escanteios", True), set())
        self.assertEqual(requested_presets(None, False), set())

    def test_site_unsupported_reason(self) -> None:
        self.assertIsNone(site_unsupported_reason("finta", "escanteios", False))
        self.assertIsNone(site_unsupported_reason("99play", "escanteios", False))
        self.assertIsNone(site_unsupported_reason("betazo", "principais", False))
        self.assertIsNone(site_unsupported_reason("betazo", None, False))
        self.assertIsNone(site_unsupported_reason("betazo", "escanteios", True))
        # seletor de mercado direto (mid:) continua permitido
        self.assertIsNone(site_unsupported_reason("betazo", "mid:24:0", False))
        for markets in ("escanteios", "corners", "principais,escanteios"):
            reason = site_unsupported_reason("betazo", markets, False)
            self.assertIsNotNone(reason, markets)
            self.assertIn("escanteios", reason)

    def test_run_site_marks_betazo_as_pulado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"
            result = run_site(
                SITES["betazo"],
                workspace_dir=Path(tmp),
                out_dir=out_dir,
                markets="escanteios",
                all_markets=False,
            )
            self.assertEqual(result["status"], "pulado")
            self.assertIsNone(result["exit_code"])
            self.assertIsNone(result["log"])
            self.assertIn("escanteios", result["error"])
            self.assertIn("--markets", result["command"])
            self.assertFalse((out_dir / "betazo.csv").exists())

    def test_run_site_does_not_skip_other_selections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_site(
                SITES["betazo"],
                workspace_dir=Path(tmp),
                out_dir=Path(tmp) / "out",
                markets="principais",
                all_markets=False,
            )
            self.assertEqual(result["status"], "erro")
            self.assertIn("pasta do projeto nao encontrada", result["error"])

            result_all = run_site(
                SITES["betazo"],
                workspace_dir=Path(tmp),
                out_dir=Path(tmp) / "out",
                markets=None,
                all_markets=True,
            )
            self.assertEqual(result_all["status"], "erro")

    def test_run_sites_pulado_is_not_a_failure(self) -> None:
        results = [
            {"site": "finta", "status": "ok", "rows": 5, "csv": "finta.csv", "error": None},
            {"site": "betazo", "status": "pulado", "rows": 0, "csv": "betazo.csv", "error": "sem mercado de escanteios"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = write_summary(
                Path(tmp), results, started_at="x", duration_s=1.0, mode="sequencial", global_markets="escanteios"
            )
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(payload["ok"])

    def test_format_table_shows_skip_reason(self) -> None:
        table = format_table(
            [
                {"site": "betazo", "status": "pulado", "duration_s": 0.0, "rows": 0, "csv": "betazo.csv", "error": "sem mercado de escanteios"},
            ]
        )
        self.assertIn("pulado", table)
        self.assertIn("sem mercado de escanteios", table)

    def test_dry_run_reports_skipped_site(self) -> None:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["--dry-run", "--markets", "escanteios", "-o", "/tmp/orq-dry-run"])
        output = buffer.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("[finta] (cd", output)
        self.assertIn("[99play] (cd", output)
        self.assertIn("[velvetspin] (cd", output)
        self.assertIn("[betazo] (pulado:", output)
        self.assertNotIn("[betazo] (cd", output)


if __name__ == "__main__":
    unittest.main()
