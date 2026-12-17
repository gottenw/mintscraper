from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any

from .browser import PasseBroker, PasseUnavailable
from .client import FintaApiError, FintaClient
from .config import Settings, default_headless, live_sport_id
from .live import collect_live_snapshot
from .markets import MarketFilter, filter_events, save_learned_catalog
from .normalize import (
    count_markets,
    count_open_odds,
    normalize_live_event,
    normalize_lobby_summary,
    normalize_prematch_match,
    utc_now_iso,
)

log = logging.getLogger("finta_scraper")


def _failure_record(event_id: str, exc: BaseException) -> dict[str, Any]:
    if isinstance(exc, FintaApiError):
        return {
            "event_id": event_id,
            "status": exc.status,
            "reason_code": exc.reason_code,
            "detail": exc.detail,
        }
    return {
        "event_id": event_id,
        "status": None,
        "reason_code": None,
        "detail": str(exc),
    }


def _is_passe_error(exc: BaseException) -> bool:
    return isinstance(exc, PasseUnavailable) or (
        isinstance(exc, FintaApiError) and exc.reason_code == "passe"
    )


class FintaScraper:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.passe_ready = False

    async def run(self) -> dict[str, Any]:
        s = self.settings
        market_filter = s.market_filter or MarketFilter.all()
        log.info(
            "Coleta iniciada: esporte=%s horas=%d prematch=%s live=%s mercados=%s concorrencia=%d",
            s.sport,
            s.hours,
            s.include_prematch,
            s.include_live,
            ",".join(market_filter.describe()),
            s.concurrency,
        )
        async with FintaClient(s.base_url, timeout=s.timeout) as client:
            captured_at = utc_now_iso()
            lobby: dict[str, Any] = {"games": []}
            if s.include_prematch:
                lobby = await client.get_lobby(hours=s.hours)
                log.info(
                    "Lobby recebido: %d eventos (generated_at=%s)",
                    len(lobby.get("games") or []),
                    lobby.get("generated_at"),
                )

            games = self._select_games(lobby)
            live_raw: list[dict[str, Any]] = []
            failures: dict[str, list[dict[str, Any]]] = {
                "prematch": [],
                "live_stream": [],
                "live_extra": [],
            }

            if s.include_live:
                try:
                    live_raw = await collect_live_snapshot(
                        client,
                        window_s=s.live_window,
                        sport_id=live_sport_id(s.sport),
                    )
                except Exception as exc:
                    log.warning("Falha ao ler o stream ao vivo: %s", exc)
                    failures["live_stream"].append(_failure_record("live/stream", exc))
                if s.max_events is not None:
                    live_raw = live_raw[: s.max_events]
                log.info("Eventos de futebol ao vivo: %d", len(live_raw))

            need_passe = bool(games) or bool(live_raw)
            broker: PasseBroker | None = None
            browser_note: str | None = None
            if need_passe and not s.no_browser:
                sample_path = (
                    f"/jogo/{games[0]['id']}"
                    if games
                    else f"/ao-vivo/jogo/{live_raw[0]['id']}"
                )
                headless = s.headless if s.headless is not None else default_headless()
                broker = PasseBroker(
                    sample_path,
                    base_url=s.base_url,
                    profile_dir=s.profile_dir,
                    headless=headless,
                    show_browser=s.show_browser,
                    timeout=60.0,
                    chrome_path=s.chrome_path,
                )
                client.set_passe_provider(broker)
                try:
                    await client.ensure_passe()
                    self.passe_ready = True
                except Exception as exc:
                    self.passe_ready = False
                    browser_note = str(exc)
                    log.warning("X-Passe indisponivel; usando dados resumidos: %s", exc)

            try:
                prematch_events: list[dict[str, Any]] = []
                live_events: list[dict[str, Any]] = []
                if s.include_prematch:
                    prematch_events, failures["prematch"] = await self._fetch_prematch(
                        client, games, captured_at
                    )
                if s.include_live:
                    live_events, failures["live_extra"] = await self._fetch_live(
                        client, live_raw, captured_at
                    )
            finally:
                if broker is not None:
                    await broker.close()

        if prematch_events:
            try:
                learned = save_learned_catalog(s.profile_dir, prematch_events)
                if learned:
                    log.info(
                        "Catalogo de mercados atualizado: %d nome(s) novo(s) aprendido(s) no perfil %s",
                        learned,
                        s.profile_dir,
                    )
            except Exception as exc:
                log.debug("Falha ao atualizar o catalogo de mercados: %s", exc)

        prematch_events, dropped_prematch = filter_events(prematch_events, market_filter)
        live_events, dropped_live = filter_events(live_events, market_filter)
        if games and not prematch_events:
            log.warning(
                "Nenhum jogo do lobby tem os mercados selecionados (%s). "
                "Confira os nomes com --list-markets.",
                ", ".join(market_filter.describe()),
            )
        prematch_open = count_open_odds(prematch_events)
        live_open = count_open_odds(live_events)
        if s.no_browser:
            passe_state = "disabled"
        elif self.passe_ready:
            passe_state = "ok"
        else:
            passe_state = "unavailable"

        result: dict[str, Any] = {
            "generated_at": utc_now_iso(),
            "captured_at": captured_at,
            "sport": s.sport,
            "source": {
                "base_url": s.base_url,
                "lobby_hours": s.hours if s.include_prematch else None,
                "lobby_generated_at": lobby.get("generated_at") if lobby else None,
                "live_window_s": s.live_window if s.include_live else None,
                "max_events": s.max_events,
                "selected_markets": market_filter.describe(),
            },
            "summary": {
                "prematch_events": len(prematch_events),
                "prematch_events_full_detail": sum(
                    1 for e in prematch_events if e.get("detail") == "full"
                ),
                "prematch_events_summary_only": sum(
                    1 for e in prematch_events if e.get("detail") == "summary"
                ),
                "prematch_events_dropped_no_selected_market": dropped_prematch,
                "prematch_markets": count_markets(prematch_events),
                "prematch_open_odds": prematch_open,
                "live_events": len(live_events),
                "live_events_base_plus_extra": sum(
                    1 for e in live_events if e.get("detail") == "base+extra"
                ),
                "live_events_dropped_no_selected_market": dropped_live,
                "live_markets": count_markets(live_events),
                "live_open_odds": live_open,
                "total_open_odds": prematch_open + live_open,
                "passe": passe_state,
                "browser_note": browser_note,
                "failures": {k: v for k, v in failures.items() if v},
            },
            "prematch": prematch_events,
            "live": live_events,
        }

        log.info(
            "Resumo: prematch %d jogos/%d odds abertas; live %d jogos/%d odds abertas; total %d",
            len(prematch_events),
            prematch_open,
            len(live_events),
            live_open,
            prematch_open + live_open,
        )
        return result

    def _select_games(self, lobby: dict[str, Any]) -> list[dict[str, Any]]:
        s = self.settings
        seen: set[str] = set()
        games: list[dict[str, Any]] = []
        for game in lobby.get("games") or []:
            if game.get("sport") != s.sport:
                continue
            event_id = str(game.get("id") or "")
            if not event_id or event_id in seen:
                continue
            seen.add(event_id)
            games.append(game)
        games.sort(key=lambda g: (g.get("starts_at") or "", str(g.get("id"))))
        log.info("Eventos de %s no lobby: %d", s.sport, len(games))
        if s.max_events is not None:
            games = games[: s.max_events]
            log.info("Limite --max-events aplicado: %d eventos", len(games))
        return games

    async def _fetch_prematch(
        self,
        client: FintaClient,
        games: list[dict[str, Any]],
        captured_at: str,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        s = self.settings
        total = len(games)
        if not total:
            return [], []
        sem = asyncio.Semaphore(max(1, s.concurrency))
        failures: list[dict[str, Any]] = []
        progress = {"done": 0, "ok": 0, "summary": 0, "errors": 0}
        started = time.monotonic()
        progress_every = max(1, min(25, total // 8 or 1))

        async def one(game: dict[str, Any]) -> dict[str, Any]:
            event_id = str(game["id"])
            async with sem:
                if self.passe_ready:
                    await asyncio.sleep(random.uniform(0.03, 0.12))
                    try:
                        raw = await client.get_match(event_id)
                        event = normalize_prematch_match(raw, captured_at)
                        progress["ok"] += 1
                    except Exception as exc:
                        failures.append(_failure_record(event_id, exc))
                        progress["errors"] += 1
                        if _is_passe_error(exc):
                            self.passe_ready = False
                            log.warning(
                                "X-Passe recusado durante o prematch; restantes usarao resumo do lobby: %s",
                                exc,
                            )
                        else:
                            log.warning(
                                "Falha no detalhe de %s (%s x %s): %s",
                                event_id,
                                game.get("home"),
                                game.get("away"),
                                exc,
                            )
                        event = normalize_lobby_summary(game, captured_at)
                        progress["summary"] += 1
                else:
                    event = normalize_lobby_summary(game, captured_at)
                    progress["summary"] += 1

                progress["done"] += 1
                if progress["done"] % progress_every == 0 or progress["done"] == total:
                    log.info(
                        "Prematch %d/%d (ok=%d, resumo=%d, erros=%d) em %.1fs",
                        progress["done"],
                        total,
                        progress["ok"],
                        progress["summary"],
                        progress["errors"],
                        time.monotonic() - started,
                    )
                return event

        events = list(await asyncio.gather(*(one(game) for game in games)))
        log.info(
            "Prematch concluido: %d eventos, %d completos, %d resumidos, %d erros, %.1fs",
            total,
            progress["ok"],
            progress["summary"],
            progress["errors"],
            time.monotonic() - started,
        )
        return events, failures

    async def _fetch_live(
        self,
        client: FintaClient,
        live_raw: list[dict[str, Any]],
        captured_at: str,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        s = self.settings
        extras: dict[str, dict[str, Any]] = {}
        failures: list[dict[str, Any]] = []
        if live_raw and self.passe_ready:
            sem = asyncio.Semaphore(max(1, s.concurrency))

            async def one(raw: dict[str, Any]) -> None:
                event_id = str(raw.get("id"))
                async with sem:
                    if not self.passe_ready:
                        return
                    await asyncio.sleep(random.uniform(0.02, 0.08))
                    try:
                        extras[event_id] = await client.get_live_extra(event_id)
                    except Exception as exc:
                        failures.append(_failure_record(event_id, exc))
                        if _is_passe_error(exc):
                            self.passe_ready = False
                            log.warning(
                                "X-Passe recusado no live/extra; mantendo apenas os mercados base: %s",
                                exc,
                            )
                        else:
                            log.debug("Falha no live/extra de %s: %s", event_id, exc)

            await asyncio.gather(*(one(raw) for raw in live_raw))

        events: list[dict[str, Any]] = []
        for raw in live_raw:
            event_id = str(raw.get("id"))
            events.append(normalize_live_event(raw, extras.get(event_id), captured_at, sport=s.sport))
        log.info(
            "Live ao vivo: %d eventos, %d com mercados extras",
            len(events),
            sum(1 for e in events if e.get("detail") == "base+extra"),
        )
        return events, failures
