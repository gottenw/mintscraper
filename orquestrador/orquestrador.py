from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shlex
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__
from .merge_xlsx import DEFAULT_XLSX_NAME, merge_csvs

WORKSPACE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_ROOT = WORKSPACE_DIR / "saidas"
DEFAULT_MARKETS = "principais"
DEFAULT_SITE_TIMEOUT = 1800.0


@dataclass(frozen=True)
class SiteSpec:
    name: str
    project_dirname: str
    module: str


SITES: dict[str, SiteSpec] = {
    "finta": SiteSpec("finta", "finta", "finta_scraper"),
    "99play": SiteSpec("99play", "99play", "play99_scraper"),
    "betazo": SiteSpec("betazo", "betazo", "betazo_scraper"),
    "velvetspin": SiteSpec("velvetspin", "velvetspin", "velvetspin_scraper"),
}
SITE_ORDER: tuple[str, ...] = ("finta", "99play", "betazo", "velvetspin")
SITE_MARKET_ATTR: dict[str, str] = {
    "finta": "finta_markets",
    "99play": "play99_markets",
    "betazo": "betazo_markets",
    "velvetspin": "velvetspin_markets",
}

# Presets que um site nao consegue servir com volume. O orquestrador pula o site
# e avisa, em vez de gravar um CSV vazio com status "ok".
SITE_UNSUPPORTED_PRESETS: dict[str, frozenset[str]] = {
    "betazo": frozenset({"escanteios", "corners"}),
}
SITE_UNSUPPORTED_REASON: dict[str, str] = {
    "betazo": (
        "a lista pre-jogo da Betazo expoe escanteios em poucos jogos "
        "(3 de 566), entao o Total - Escanteios praticamente nao existe"
    ),
}


def requested_presets(markets: str | None, all_markets: bool) -> set[str]:
    """Tokens de preset pedidos em --markets (o que cada site resolve como preset)."""
    if all_markets or not markets:
        return set()
    return {token.strip().lower() for token in str(markets).split(",") if token.strip()}


def site_unsupported_reason(site_name: str, markets: str | None, all_markets: bool) -> str | None:
    """Motivo para pular o site, ou None se ele deve rodar."""
    unsupported = SITE_UNSUPPORTED_PRESETS.get(site_name)
    if not unsupported or all_markets:
        return None
    hit = sorted(requested_presets(markets, all_markets) & unsupported)
    if not hit:
        return None
    return f"sem mercado de {hit[0]}: {SITE_UNSUPPORTED_REASON.get(site_name, 'mercado nao suportado')}"


def parse_sites(raw: str) -> list[str]:
    tokens = [token.strip().lower() for token in str(raw or "").split(",") if token.strip()]
    if not tokens or tokens in (["todos"], ["all"], ["*"]):
        return list(SITE_ORDER)
    unknown = [token for token in tokens if token not in SITES]
    if unknown:
        raise ValueError(
            f"site(s) desconhecido(s): {', '.join(unknown)}. Use: {', '.join(SITE_ORDER)}"
        )
    chosen: list[str] = []
    for token in tokens:
        if token not in chosen:
            chosen.append(token)
    return chosen


def parse_site_arg(raw: str) -> tuple[str, list[str]]:
    if ":" not in str(raw or ""):
        raise ValueError(f"--site-arg invalido: {raw!r}. Use SITE:ARGS (ex.: finta:\"--no-browser\")")
    name, rest = str(raw).split(":", 1)
    name = name.strip().lower()
    if name not in SITES:
        raise ValueError(f"site desconhecido em --site-arg: {name!r}. Use: {', '.join(SITE_ORDER)}")
    return name, shlex.split(rest)


def parse_site_menu_choice(text: str, site_names: list[str]) -> list[str] | None:
    """Interpreta a resposta do menu numerado de sites. None = cancelar."""
    raw = (text or "").strip().lower()
    if raw in ("q", "quit", "sair"):
        return None
    if raw in ("", "t", "todos", "all", "*", "0"):
        return list(site_names)
    tokens = [token for token in re.split(r"[,;\s]+", raw) if token]
    chosen: list[str] = []
    invalid: list[str] = []
    for token in tokens:
        expanded: list[str] | None = None
        if token.isdigit():
            number = int(token)
            if 1 <= number <= len(site_names):
                expanded = [site_names[number - 1]]
        elif "-" in token and not token.startswith("-"):
            parts = token.split("-")
            if len(parts) == 2 and all(part.isdigit() for part in parts):
                start, end = int(parts[0]), int(parts[1])
                if start > end:
                    start, end = end, start
                if 1 <= start and end <= len(site_names):
                    expanded = [site_names[i - 1] for i in range(start, end + 1)]
        elif token in site_names:
            expanded = [token]
        if expanded is None:
            invalid.append(token)
            continue
        for name in expanded:
            if name not in chosen:
                chosen.append(name)
    if invalid:
        raise ValueError(
            f"Opcao invalida: {', '.join(invalid)}. Use numeros de 1 a {len(site_names)}, "
            "nomes, 't' para todos, Enter para todos ou 'q' para sair."
        )
    return chosen or list(site_names)


def prompt_sites(site_names: list[str]) -> list[str] | None:
    lines = [
        "==================== ORQUESTRADOR — SITES ====================",
        "Selecione os sites que quer rodar (numeros separados por virgula; Enter = todos):",
    ]
    for index, name in enumerate(site_names, start=1):
        lines.append(f"  {index:>2}) {name}")
    lines.append("   t) todos")
    lines.append("   q) sair")
    print("\n".join(lines), flush=True)
    while True:
        try:
            raw = input("Sites> ")
        except EOFError:
            print()
            return list(site_names)
        try:
            return parse_site_menu_choice(raw, site_names)
        except ValueError as exc:
            print(str(exc), flush=True)


def resolve_market_args(
    site_name: str,
    global_markets: str | None,
    global_all_markets: bool,
    overrides: dict[str, str | None],
) -> tuple[str | None, bool]:
    override = overrides.get(site_name)
    if override:
        return override, False
    if global_all_markets:
        return None, True
    return (global_markets or DEFAULT_MARKETS), False


def build_command(
    site: SiteSpec,
    *,
    csv_path: Path,
    json_path: Path | None = None,
    markets: str | None = None,
    all_markets: bool = False,
    tz: str | None = None,
    max_events: int | None = None,
    concurrency: int | None = None,
    http_timeout: float | None = None,
    pretty: bool = False,
    verbose: bool = False,
    interactive: bool = False,
    extra_args: tuple[str, ...] | list[str] = (),
) -> list[str]:
    cmd: list[str] = [sys.executable, "-m", site.module, "-o", str(csv_path)]
    if json_path is not None:
        cmd += ["--json", str(json_path)]
    if interactive:
        pass
    elif all_markets:
        cmd += ["--all-markets"]
    else:
        cmd += ["--markets", markets or DEFAULT_MARKETS]
    if tz:
        cmd += ["--tz", tz]
    if max_events is not None:
        cmd += ["--max-events", str(max_events)]
    if concurrency is not None:
        cmd += ["--concurrency", str(concurrency)]
    if http_timeout is not None:
        cmd += ["--timeout", str(http_timeout)]
    if pretty:
        cmd += ["--pretty"]
    if verbose:
        cmd += ["--verbose"]
    if not interactive:
        cmd += ["--no-menu"]
    if extra_args:
        cmd += list(extra_args)
    return cmd


def count_csv_rows(path: Path) -> int:
    try:
        with Path(path).open(encoding="utf-8", newline="") as fh:
            reader = csv.reader(fh)
            next(reader, None)
            return sum(1 for _ in reader)
    except Exception:
        return 0


def run_site(
    site: SiteSpec,
    *,
    workspace_dir: Path,
    out_dir: Path,
    markets: str | None,
    all_markets: bool,
    json_path: Path | None = None,
    tz: str | None = None,
    max_events: int | None = None,
    concurrency: int | None = None,
    http_timeout: float | None = None,
    pretty: bool = False,
    verbose: bool = False,
    interactive: bool = False,
    extra_args: tuple[str, ...] | list[str] = (),
    process_timeout: float = DEFAULT_SITE_TIMEOUT,
) -> dict[str, Any]:
    workspace_dir = Path(workspace_dir)
    out_dir = Path(out_dir)
    project_dir = workspace_dir / site.project_dirname
    csv_path = out_dir / f"{site.name}.csv"
    log_dir = out_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{site.name}.log"

    cmd = build_command(
        site,
        csv_path=csv_path,
        json_path=json_path,
        markets=markets,
        all_markets=all_markets,
        tz=tz,
        max_events=max_events,
        concurrency=concurrency,
        http_timeout=http_timeout,
        pretty=pretty,
        verbose=verbose,
        interactive=interactive,
        extra_args=extra_args,
    )
    result: dict[str, Any] = {
        "site": site.name,
        "status": "erro",
        "exit_code": None,
        "duration_s": 0.0,
        "rows": 0,
        "csv": csv_path.name,
        "json": json_path.name if json_path is not None else None,
        "log": None if interactive else str(Path("logs") / log_path.name),
        "markets": "menu" if interactive else ("todos" if all_markets else (markets or DEFAULT_MARKETS)),
        "interactive": bool(interactive),
        "command": cmd,
        "error": None,
    }

    skip_reason = None if interactive else site_unsupported_reason(site.name, markets, all_markets)
    if skip_reason:
        result["status"] = "pulado"
        result["error"] = skip_reason
        result["log"] = None
        return result

    if not project_dir.exists():
        result["error"] = f"pasta do projeto nao encontrada: {project_dir}"
        return result

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("PYTHONIOENCODING", "utf-8")
    started = time.monotonic()
    try:
        if interactive:
            proc = subprocess.run(
                cmd,
                cwd=str(project_dir),
                timeout=process_timeout,
                env=env,
            )
        else:
            with log_path.open("w", encoding="utf-8") as log_fh:
                proc = subprocess.run(
                    cmd,
                    cwd=str(project_dir),
                    stdin=subprocess.DEVNULL,
                    stdout=log_fh,
                    stderr=subprocess.STDOUT,
                    timeout=process_timeout,
                    env=env,
                )
        result["exit_code"] = proc.returncode
        if proc.returncode == 0:
            if csv_path.exists():
                result["rows"] = count_csv_rows(csv_path)
                result["status"] = "ok"
                if result["rows"] == 0:
                    result["alerta"] = "0 linhas de odds (nenhum jogo com o mercado pedido)"
            elif interactive:
                result["status"] = "cancelado"
            else:
                result["error"] = "o scraper terminou sem gerar o CSV"
        else:
            result["error"] = f"exit code {proc.returncode}"
    except subprocess.TimeoutExpired:
        result["status"] = "timeout"
        result["error"] = f"excedeu {process_timeout:.0f}s"
    except Exception as exc:
        result["error"] = f"falha ao executar: {exc}"
    result["duration_s"] = round(time.monotonic() - started, 2)

    if verbose and result["status"] != "ok":
        try:
            lines = [
                line.rstrip()
                for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines()
                if line.strip()
            ]
            result["log_tail"] = lines[-8:]
        except Exception:
            pass
    return result


def run_sites(
    site_specs: list[SiteSpec],
    *,
    workspace_dir: Path,
    out_dir: Path,
    global_markets: str | None = None,
    global_all_markets: bool = False,
    market_overrides: dict[str, str | None] | None = None,
    site_extras: dict[str, list[str]] | None = None,
    keep_json: bool = False,
    tz: str | None = None,
    max_events: int | None = None,
    concurrency: int | None = None,
    http_timeout: float | None = None,
    pretty: bool = False,
    verbose: bool = False,
    process_timeout: float = DEFAULT_SITE_TIMEOUT,
    sequential: bool = False,
    jobs: int | None = None,
    interactive: bool = False,
) -> list[dict[str, Any]]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "logs").mkdir(parents=True, exist_ok=True)
    market_overrides = market_overrides or {}
    site_extras = site_extras or {}

    def task(site: SiteSpec) -> dict[str, Any]:
        override = market_overrides.get(site.name)
        site_interactive = bool(interactive and not override)
        if site_interactive:
            markets, all_markets = None, False
            print(f"\n=== [{site.name}] escolha os mercados no menu numerado ===", flush=True)
        else:
            markets, all_markets = resolve_market_args(
                site.name, global_markets, global_all_markets, market_overrides
            )
            print(f"[{site.name}] iniciando...", flush=True)
        json_path = (out_dir / f"{site.name}.json") if keep_json else None
        result = run_site(
            site,
            workspace_dir=workspace_dir,
            out_dir=out_dir,
            markets=markets,
            all_markets=all_markets,
            json_path=json_path,
            tz=tz,
            max_events=max_events,
            concurrency=concurrency,
            http_timeout=http_timeout,
            pretty=pretty,
            verbose=verbose,
            interactive=site_interactive,
            extra_args=site_extras.get(site.name, ()),
            process_timeout=process_timeout,
        )
        if result["status"] == "ok":
            line = f"[{site.name}] ok em {result['duration_s']:.1f}s | {result['rows']} linhas"
            if result.get("alerta"):
                line += f" | ALERTA: {result['alerta']}"
            print(line, flush=True)
        elif result["status"] == "pulado":
            print(f"[{site.name}] pulado | {result.get('error')}", flush=True)
        elif result["status"] == "cancelado":
            print(f"[{site.name}] cancelado em {result['duration_s']:.1f}s", flush=True)
        else:
            print(
                f"[{site.name}] {result['status']} em {result['duration_s']:.1f}s | {result.get('error') or ''}",
                flush=True,
            )
        return result

    if sequential or interactive or len(site_specs) <= 1:
        return [task(site) for site in site_specs]

    workers = max(1, min(jobs or len(site_specs), len(site_specs)))
    results_by_name: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="site") as executor:
        futures = {executor.submit(task, site): site for site in site_specs}
        for future in as_completed(futures):
            result = future.result()
            results_by_name[result["site"]] = result
    return [results_by_name[site.name] for site in site_specs]


def make_output_dir(output_root: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = output_root / stamp
    suffix = 1
    while candidate.exists():
        candidate = output_root / f"{stamp}-{suffix}"
        suffix += 1
    return candidate


def write_summary(
    out_dir: Path,
    results: list[dict[str, Any]],
    *,
    started_at: str,
    duration_s: float,
    mode: str,
    global_markets: str | None,
) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "resumo.json"
    payload = {
        "started_at": started_at,
        "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "duration_s": round(duration_s, 2),
        "mode": mode,
        "markets": global_markets or DEFAULT_MARKETS,
        "output_dir": str(out_dir),
        "ok": all(r["status"] in ("ok", "cancelado", "pulado") for r in results),
        "sites": {r["site"]: r for r in results},
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def format_table(results: list[dict[str, Any]]) -> str:
    rows = [("Site", "Status", "Tempo", "Linhas", "Arquivo")]
    for r in results:
        rows.append(
            (
                r["site"],
                r["status"],
                f"{r['duration_s']:.1f}s",
                str(r["rows"]) if r["status"] == "ok" else "-",
                r["csv"] if r["status"] == "ok" else (r.get("error") or "-"),
            )
        )
    widths = [max(len(row[i]) for row in rows) for i in range(5)]
    lines = []
    for index, row in enumerate(rows):
        line = "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row))
        lines.append(line.rstrip())
        if index == 0:
            lines.append("  ".join("-" * widths[i] for i in range(5)))
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orquestrador",
        description="Roda todos os scrapers (finta, 99play, betazo, velvetspin) de uma vez.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--sites",
        default=None,
        help="sites separados por virgula: finta,99play,betazo,velvetspin (padrao: todos; com --menu abre o menu numerado de sites)",
    )
    parser.add_argument(
        "--menu",
        "--interactive",
        dest="menu",
        action="store_true",
        help="abre o menu numerado de mercados de cada site, um de cada vez (sequencial, precisa de terminal)",
    )
    market = parser.add_mutually_exclusive_group()
    market.add_argument(
        "-m",
        "--markets",
        default=None,
        help="preset(s) aplicados a todos os sites (padrao: principais). Use presets comuns: principais, resultado, todos, ...",
    )
    market.add_argument("--all-markets", action="store_true", help="extrair todos os mercados em todos os sites")
    parser.add_argument("--finta-markets", default=None, metavar="SEL", help="mercados so para a Finta (sobrepoe --markets)")
    parser.add_argument(
        "--99play-markets",
        "--play99-markets",
        dest="play99_markets",
        default=None,
        metavar="SEL",
        help="mercados so para o 99play (sobrepoe --markets)",
    )
    parser.add_argument("--betazo-markets", default=None, metavar="SEL", help="mercados so para a Betazo (sobrepoe --markets)")
    parser.add_argument("--velvetspin-markets", default=None, metavar="SEL", help="mercados so para a VelvetSpin (sobrepoe --markets)")
    parser.add_argument(
        "--site-arg",
        action="append",
        default=[],
        metavar="SITE:ARGS",
        help='argumentos extras repassados a um site (ex.: --site-arg finta:"--no-browser")',
    )
    parser.add_argument("-o", "--output-dir", type=Path, default=None, help="pasta de saida (padrao: saidas/<data-hora>)")
    parser.add_argument("--tz", default=None, help="fuso horario repassado aos scrapers (ex.: UTC, America/Sao_Paulo)")
    parser.add_argument("--max-events", type=int, default=None, help="limita eventos por site (teste rapido)")
    parser.add_argument("--concurrency", type=int, default=None, help="concorrencia repassada aos scrapers")
    parser.add_argument("--http-timeout", type=float, default=None, help="timeout HTTP (--timeout) repassado aos scrapers")
    parser.add_argument("--keep-json", action="store_true", help="grava tambem o JSON estruturado de cada site")
    parser.add_argument("--no-xlsx", action="store_true", help="nao gera a planilha <saida>/odds.xlsx ao fim")
    parser.add_argument("--pretty", action="store_true", help="indenta os JSONs (com --keep-json)")
    parser.add_argument("--site-timeout", type=float, default=DEFAULT_SITE_TIMEOUT, help="tempo maximo por site em segundos (padrao: %(default)s)")
    parser.add_argument("--sequential", action="store_true", help="roda um site por vez (padrao: paralelo)")
    parser.add_argument("--jobs", type=int, default=None, help="quantos sites rodar em paralelo (padrao: todos)")
    parser.add_argument("--dry-run", action="store_true", help="mostra os comandos e sai sem executar")
    parser.add_argument("--verbose", "-v", action="store_true", help="repassa --verbose aos scrapers e mostra o fim do log em falhas")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.menu and (args.markets or args.all_markets):
        print("Erro: --menu nao pode ser combinado com --markets/--all-markets; use --<site>-markets para pular o menu de um site.", file=sys.stderr)
        return 2
    if args.menu and not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Erro: --menu precisa de um terminal interativo (TTY).", file=sys.stderr)
        return 2
    try:
        extras: dict[str, list[str]] = {}
        for raw in args.site_arg or []:
            name, extra = parse_site_arg(raw)
            extras.setdefault(name, []).extend(extra)
        if args.menu and args.sites is None:
            chosen_sites = prompt_sites(list(SITE_ORDER))
            if chosen_sites is None:
                print("Selecao cancelada.", file=sys.stderr)
                return 0
            site_names = chosen_sites
        else:
            site_names = parse_sites(args.sites or "todos")
        site_specs = [SITES[name] for name in site_names]
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130
    except ValueError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2

    overrides = {
        "finta": args.finta_markets,
        "99play": args.play99_markets,
        "betazo": args.betazo_markets,
        "velvetspin": args.velvetspin_markets,
    }
    if args.output_dir is not None:
        out_dir = Path(args.output_dir).expanduser()
        if not out_dir.is_absolute():
            out_dir = (Path.cwd() / out_dir).resolve()
    else:
        out_dir = (make_output_dir(DEFAULT_OUTPUT_ROOT)).resolve()

    global_markets = "menu" if args.menu else ("todos" if args.all_markets else (args.markets or DEFAULT_MARKETS))

    if args.dry_run:
        print(f"Saida: {out_dir} ({'sequencial' if args.sequential else 'paralelo'})")
        for site in site_specs:
            override = overrides.get(site.name)
            site_interactive = bool(args.menu and not override)
            if site_interactive:
                markets, all_markets = None, False
            else:
                markets, all_markets = resolve_market_args(site.name, args.markets, args.all_markets, overrides)
            json_path = (out_dir / f"{site.name}.json") if args.keep_json else None
            cmd = build_command(
                site,
                csv_path=out_dir / f"{site.name}.csv",
                json_path=json_path,
                markets=markets,
                all_markets=all_markets,
                tz=args.tz,
                max_events=args.max_events,
                concurrency=args.concurrency,
                http_timeout=args.http_timeout,
                pretty=args.pretty,
                verbose=args.verbose,
                interactive=site_interactive,
                extra_args=extras.get(site.name, ()),
            )
            suffix = "  # menu numerado interativo" if site_interactive else ""
            if not site_interactive:
                reason = site_unsupported_reason(site.name, markets, all_markets)
                if reason:
                    print(f"[{site.name}] (pulado: {reason})")
                    continue
            print(f"[{site.name}] (cd {WORKSPACE_DIR / site.project_dirname} && {shlex.join(cmd)}){suffix}")
        if not args.no_xlsx:
            print(f"Planilha: {out_dir / DEFAULT_XLSX_NAME}")
        return 0

    if args.menu:
        mode = "menu interativo (sequencial)"
    elif args.sequential or len(site_specs) == 1:
        mode = "sequencial"
    else:
        mode = f"paralelo ({min(args.jobs or len(site_specs), len(site_specs))})"
    print(
        f"Orquestrador: {len(site_specs)} site(s) | modo {mode} | mercados={global_markets} | saida={out_dir}",
        flush=True,
    )
    started_dt = datetime.now().astimezone()
    started = time.monotonic()
    try:
        results = run_sites(
            site_specs,
            workspace_dir=WORKSPACE_DIR,
            out_dir=out_dir,
            global_markets=args.markets,
            global_all_markets=args.all_markets,
            market_overrides=overrides,
            site_extras=extras,
            keep_json=args.keep_json,
            tz=args.tz,
            max_events=args.max_events,
            concurrency=args.concurrency,
            http_timeout=args.http_timeout,
            pretty=args.pretty,
            verbose=args.verbose,
            process_timeout=args.site_timeout,
            sequential=args.sequential,
            jobs=args.jobs,
            interactive=args.menu,
        )
    except KeyboardInterrupt:
        print("\nInterrompido.", file=sys.stderr)
        return 130

    duration = time.monotonic() - started
    summary_path = write_summary(
        out_dir,
        results,
        started_at=started_dt.isoformat(timespec="seconds"),
        duration_s=duration,
        mode=mode,
        global_markets=global_markets,
    )

    print()
    print(format_table(results))
    for result in results:
        if args.verbose and result.get("log_tail"):
            print(f"\n--- ultimas linhas do log de {result['site']} ---")
            for line in result["log_tail"]:
                print(f"  {line}")
    ok_count = sum(1 for r in results if r["status"] == "ok")
    cancelled = sum(1 for r in results if r["status"] == "cancelado")
    skipped = sum(1 for r in results if r["status"] == "pulado")
    failures = [r for r in results if r["status"] not in ("ok", "cancelado", "pulado")]
    alerts = [r for r in results if r.get("alerta")]
    print()
    extra = ""
    if cancelled:
        extra += f" | {cancelled} cancelado(s)"
    if skipped:
        extra += f" | {skipped} pulado(s)"
    print(f"Concluido: {ok_count}/{len(results)} site(s) ok em {duration:.1f}s{extra}")
    for result in alerts:
        print(f"ALERTA: {result['site']} — {result['alerta']} ({result['csv']})")
    print(f"Saida: {out_dir}")
    print(f"Resumo: {summary_path}")
    if not args.no_xlsx:
        try:
            xlsx_path = merge_csvs(out_dir)
            size_kb = round(xlsx_path.stat().st_size / 1024, 1)
            print(f"Planilha: {xlsx_path} ({size_kb} kB)")
        except Exception as exc:
            print(f"Aviso: planilha nao gerada: {exc}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
