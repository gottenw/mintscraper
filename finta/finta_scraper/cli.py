from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import __version__
from .client import FintaApiError
from .config import (
    DEFAULT_CONCURRENCY,
    DEFAULT_HOURS,
    DEFAULT_LIVE_WINDOW,
    DEFAULT_OUTPUT,
    DEFAULT_PROFILE_DIR,
    DEFAULT_TIMEOUT,
    FOOTBALL_SPORT_NAME,
    Settings,
)
from .markets import (
    MarketFilter,
    MarketSelectionError,
    format_menu,
    format_numbered_menu,
    format_preset_table,
    load_market_catalog,
    parse_menu_choice,
    parse_numbered_menu_choice,
)
from .output import write_csv, write_json
from .scraper import FintaScraper

log = logging.getLogger("finta_scraper.cli")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="finta-scraper",
        description="Extrai odds de futebol da Finta (pre-jogo por padrao, com filtro de mercados).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT, help="arquivo CSV de saida (padrao: %(default)s)")
    parser.add_argument("--json", dest="json_output", type=Path, default=None, metavar="PATH", help="tambem grava o JSON estruturado neste caminho (opcional)")
    parser.add_argument("--tz", default="local", metavar="TZ", help="fuso das colunas event_date/event_time: 'local' (padrao), 'UTC' ou IANA (ex.: America/Sao_Paulo)")

    market = parser.add_mutually_exclusive_group()
    market.add_argument(
        "-m",
        "--markets",
        action="append",
        default=None,
        metavar="SEL",
        help=(
            "mercados a extrair: ids de preset (ex.: principais,resultado,gols), nomes exatos "
            "ou globs (ex.: \"Extra: *\"). Pode repetir a opcao ou separar por virgula."
        ),
    )
    market.add_argument("--all-markets", action="store_true", help="extrair todos os mercados (equivale a --markets todos)")
    parser.add_argument("--list-markets", action="store_true", help="listar os presets de mercado e sair")
    parser.add_argument("--no-menu", action="store_true", help="nao abrir o menu interativo de mercados")

    parser.add_argument("--hours", type=int, default=DEFAULT_HOURS, help="janela do lobby em horas (padrao: %(default)s; a API aceita <= 400)")
    parser.add_argument("--sport", default=FOOTBALL_SPORT_NAME, help="nome do esporte no lobby (padrao: %(default)s)")
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY, help="requisicoes simultaneas (padrao: %(default)s)")
    parser.add_argument("--live", action="store_true", help="incluir tambem odds ao vivo via SSE (padrao: somente pre-jogo)")
    parser.add_argument("--live-window", type=float, default=DEFAULT_LIVE_WINDOW, help="segundos de escuta do stream ao vivo com --live (padrao: %(default)s)")
    parser.add_argument("--no-prematch", dest="include_prematch", action="store_false", help="nao coletar odds pre-jogo")
    parser.add_argument("--max-events", type=int, default=None, help="limita a quantidade de eventos por fonte (util para testes)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="timeout das requisicoes HTTP em segundos (padrao: %(default)s)")

    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="nao abrir navegador: usa apenas as odds resumidas do lobby (1X2 + mercados compactos)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--headless", dest="headless", action="store_true", help="forcar Chrome headless (Turnstile costuma bloquear)")
    mode.add_argument("--show-browser", dest="show_browser", action="store_true", help="mostrar a janela do Chrome (padrao: abre oculto/fora da tela)")
    parser.set_defaults(headless=None, include_prematch=True, show_browser=False)
    parser.add_argument("--profile-dir", type=Path, default=DEFAULT_PROFILE_DIR, help="perfil persistente do Chrome e cache do X-Passe (padrao: %(default)s)")
    parser.add_argument("--chrome-path", default=None, help="caminho do Chrome/Chromium (padrao: detecta automaticamente)")
    parser.add_argument("--pretty", action="store_true", help="indenta o JSON opcional (--json)")
    parser.add_argument("--verbose", "-v", action="store_true", help="logs detalhados")
    return parser


def resolve_timezone(label: str) -> tuple[tzinfo | None, str]:
    raw = (label or "").strip()
    if raw.lower() in ("", "local", "sistema", "system"):
        return None, "local"
    if raw.upper() in ("UTC", "GMT", "Z"):
        return timezone.utc, "UTC"
    try:
        return ZoneInfo(raw), raw
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"fuso horario desconhecido: {raw!r}") from exc


def settings_from_args(args: argparse.Namespace, market_filter: MarketFilter | None = None) -> Settings:
    return Settings(
        sport=args.sport,
        hours=args.hours,
        concurrency=max(1, args.concurrency),
        live_window=max(1.0, args.live_window),
        include_prematch=args.include_prematch,
        include_live=args.live,
        max_events=args.max_events,
        timeout=args.timeout,
        no_browser=args.no_browser,
        headless=args.headless,
        show_browser=args.show_browser,
        profile_dir=args.profile_dir,
        chrome_path=args.chrome_path,
        market_filter=market_filter,
        output=args.output,
        json_output=args.json_output,
        pretty=args.pretty,
        verbose=args.verbose,
    )


CATALOG_MENU_KEYS = ("d", "c", "cat", "catalogo", "num", "numerado")


def prompt_markets(profile_dir: Path) -> list[str] | None:
    """Menu interativo de mercados: presets primeiro, catalogo numerado pela tecla 'd'."""
    entries = load_market_catalog(profile_dir)
    show_catalog = False
    print(format_menu(), flush=True)
    while True:
        try:
            raw = input("Selecao> " if show_catalog else "Grupos> ")
        except EOFError:
            print()
            return ["principais"]
        token = raw.strip().lower()
        if token in ("q", "sair", "quit"):
            print("Selecao cancelada.", file=sys.stderr)
            return None
        if not show_catalog:
            if token in CATALOG_MENU_KEYS:
                show_catalog = True
                print(format_numbered_menu(entries), flush=True)
                continue
            chosen, error = parse_menu_choice(raw)
            if chosen is not None:
                return chosen
            print(error, flush=True)
            continue
        decision = parse_numbered_menu_choice(raw, entries)
        if decision.action == "quit":
            print("Selecao cancelada.", file=sys.stderr)
            return None
        if decision.action == "select":
            return list(decision.selectors)
        if decision.action == "groups":
            show_catalog = False
            print(format_menu(), flush=True)
            continue
        print(decision.error or "Opcao invalida.", flush=True)


def _resolve_selectors(args: argparse.Namespace) -> list[str] | None:
    if args.markets:
        return list(args.markets)
    if args.all_markets:
        return ["todos"]
    if not args.no_menu and sys.stdin.isatty() and sys.stdout.isatty():
        return prompt_markets(args.profile_dir)
    log.info("Nenhum mercado informado e entrada nao interativa; usando 'todos' (--markets para escolher).")
    return ["todos"]


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
    )
    for noisy in ("httpx", "httpcore", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.list_markets:
        print(format_preset_table())
        return 0

    _configure_logging(args.verbose)
    try:
        selectors = _resolve_selectors(args)
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130
    if selectors is None:
        return 0
    try:
        market_filter = MarketFilter.from_selectors(
            selectors, catalog=load_market_catalog(args.profile_dir)
        )
    except MarketSelectionError as exc:
        log.error("Selecao de mercados invalida: %s", exc)
        return 2
    try:
        tz, tz_label = resolve_timezone(args.tz)
    except ValueError as exc:
        log.error("%s", exc)
        return 2

    settings = settings_from_args(args, market_filter=market_filter)
    scraper = FintaScraper(settings)
    try:
        result = asyncio.run(scraper.run())
    except KeyboardInterrupt:
        log.error("Interrompido.")
        return 130
    except FintaApiError as exc:
        log.error("Falha na API da Finta: %s", exc)
        return 2
    except Exception as exc:
        log.exception("Erro inesperado: %s", exc)
        return 1

    csv_rows = write_csv(
        result["prematch"] + result["live"],
        result["captured_at"],
        settings.output,
        tz=tz,
    )
    if settings.json_output is not None:
        write_json(result, settings.json_output, pretty=settings.pretty)

    summary = result["summary"]
    log.info("Mercados selecionados: %s", ", ".join(market_filter.describe()))
    log.info("CSV: %s (%d linhas de odds abertas, fuso: %s)", settings.output, csv_rows, tz_label)
    if settings.json_output is not None:
        log.info("JSON: %s", settings.json_output)
    log.info(
        "Total: %d odds abertas | prematch %d jogos (%d completos, %d resumo) | live %d jogos | passe=%s",
        summary.get("total_open_odds", 0),
        summary.get("prematch_events", 0),
        summary.get("prematch_events_full_detail", 0),
        summary.get("prematch_events_summary_only", 0),
        summary.get("live_events", 0),
        summary.get("passe"),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
