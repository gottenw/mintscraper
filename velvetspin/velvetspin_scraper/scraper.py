from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any

from .client import ApiError, Play99Client
from .config import (
    API_PREFIX,
    DEFAULT_RETRY_DELAY,
    MAX_RETRY_DELAY,
    Settings,
)
from .markets import MarketFilter, filter_events, save_learned_catalog
from .normalize import (
    count_closed_odds,
    count_markets,
    count_open_odds,
    normalize_detail,
    normalize_list_event,
    utc_now_iso,
)

log = logging.getLogger("velvetspin_scraper")


def _failure_record(event_id: Any, exc: ApiError, attempts: int, *, fallback: bool) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "status": exc.status,
        "code": exc.code,
        "detail": exc.detail,
        "retry_after": exc.retry_after,
        "attempts": attempts,
        "fallback": fallback,
    }


class Play99Scraper:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def run(self) -> dict[str, Any]:
        s = self.settings
        market_filter = s.market_filter or MarketFilter.all()
        log.info(
            "Coleta iniciada: esporte=%s (id=%d) mercados=%s concorrencia=%d",
            s.sport_name,
            s.sport_id,
            ",".join(market_filter.describe()),
            s.concurrency,
        )
        async with Play99Client(s.base_url, timeout=s.timeout) as client:
            captured_at = utc_now_iso()
            raw_events, pages = await client.get_all_events(
                sport_id=s.sport_id,
                page_size=s.page_size,
            )
            log.info("Lista de eventos: %d recebidos em %d pagina(s)", len(raw_events), pages)

            games: list[dict[str, Any]] = []
            seen: set[Any] = set()
            live_ignored = 0
            for game in raw_events:
                try:
                    game_sport = int(game.get("sportId"))
                except (TypeError, ValueError):
                    game_sport = -1
                if game_sport != s.sport_id:
                    continue
                event_id = game.get("id")
                if event_id is None or event_id in seen:
                    continue
                seen.add(event_id)
                if game.get("live"):
                    live_ignored += 1
                    continue
                games.append(game)
            games.sort(key=lambda g: (str(g.get("startDate") or ""), int(g.get("id") or 0)))
            log.info("Pre-match: %d eventos (live ignorados na lista: %d)", len(games), live_ignored)
            if s.max_events is not None:
                games = games[: s.max_events]
                log.info("Limite --max-events aplicado: %d eventos", len(games))

            details, failures = await self._fetch_details(client, games)

        prematch_events: list[dict[str, Any]] = []
        skipped_live = 0
        skipped_missing = 0
        for game in games:
            event_id = game.get("id")
            raw = details.get(event_id)
            if raw is not None:
                data = raw.get("data") or {}
                raw_event = data.get("event") or {}
                if raw_event.get("live"):
                    skipped_live += 1
                    continue
                prematch_events.append(normalize_detail(raw, captured_at))
                continue
            failure = failures.get(event_id)
            if failure and failure.get("fallback"):
                prematch_events.append(normalize_list_event(game, captured_at))
            else:
                skipped_missing += 1

        if prematch_events:
            try:
                learned = save_learned_catalog(s.profile_dir, prematch_events)
                if learned:
                    log.info(
                        "Catalogo de mercados atualizado: %d tipo(s) novo(s) aprendido(s) no perfil %s",
                        learned,
                        s.profile_dir,
                    )
            except Exception as exc:
                log.debug("Falha ao atualizar o catalogo de mercados: %s", exc)

        prematch_events, dropped = filter_events(prematch_events, market_filter)
        if games and not prematch_events:
            log.warning(
                "Nenhum jogo tem os mercados selecionados (%s). Confira os nomes com --list-markets.",
                ", ".join(market_filter.describe()),
            )

        open_odds = count_open_odds(prematch_events)
        result: dict[str, Any] = {
            "generated_at": utc_now_iso(),
            "captured_at": captured_at,
            "sport": s.sport_name,
            "source": {
                "base_url": s.base_url,
                "api_prefix": API_PREFIX,
                "sport_id": s.sport_id,
                "pages": pages,
                "list_events_total": len(raw_events),
                "selected_markets": market_filter.describe(),
                "max_events": s.max_events,
            },
            "summary": {
                "prematch_events_listed": len(games),
                "prematch_events": len(prematch_events),
                "prematch_events_full_detail": sum(1 for e in prematch_events if e.get("detail") == "full"),
                "prematch_events_summary_only": sum(1 for e in prematch_events if e.get("detail") == "summary"),
                "prematch_events_dropped_no_selected_market": dropped,
                "prematch_events_skipped_live": skipped_live,
                "prematch_events_skipped_missing": skipped_missing,
                "prematch_markets": count_markets(prematch_events),
                "prematch_open_odds": open_odds,
                "prematch_closed_odds": count_closed_odds(prematch_events),
                "total_open_odds": open_odds,
                "failures": list(failures.values()),
            },
            "prematch": prematch_events,
        }
        log.info(
            "Resumo: %d jogos (%d completos, %d resumo, %d sem mercado, %d live, %d indisponiveis) | %d odds abertas",
            len(prematch_events),
            result["summary"]["prematch_events_full_detail"],
            result["summary"]["prematch_events_summary_only"],
            dropped,
            skipped_live,
            skipped_missing,
            open_odds,
        )
        return result

    async def _fetch_details(
        self,
        client: Play99Client,
        games: list[dict[str, Any]],
    ) -> tuple[dict[Any, dict[str, Any]], dict[Any, dict[str, Any]]]:
        s = self.settings
        pending: dict[Any, dict[str, Any]] = {game.get("id"): game for game in games}
        results: dict[Any, dict[str, Any]] = {}
        failures: dict[Any, dict[str, Any]] = {}
        attempts: dict[Any, int] = {}
        total = len(pending)
        if not total:
            return results, failures

        started = time.monotonic()
        max_rounds = max(1, s.max_rounds)
        for round_no in range(1, max_rounds + 1):
            if not pending:
                break
            sem = asyncio.Semaphore(max(1, s.concurrency))
            retry_afters: list[float] = []

            async def one(game: dict[str, Any]) -> tuple[str, dict[str, Any] | None, ApiError | None]:
                async with sem:
                    await asyncio.sleep(random.uniform(0.02, 0.08))
                    try:
                        raw = await client.get_event_detail(game.get("id"))
                        return ("ok", raw, None)
                    except ApiError as exc:
                        return ("err", None, exc)
                    except Exception as exc:  # rede/timeout inesperado
                        return ("err", None, ApiError(0, str(exc), f"/events/{game.get('id')}"))

            outcomes = await asyncio.gather(*(one(game) for game in pending.values()))
            next_pending: dict[Any, dict[str, Any]] = {}
            for game, (kind, raw, exc) in zip(pending.values(), outcomes):
                event_id = game.get("id")
                attempts[event_id] = attempts.get(event_id, 0) + 1
                if kind == "ok" and raw is not None:
                    results[event_id] = raw
                    failures.pop(event_id, None)
                    continue
                assert exc is not None
                if exc.retryable and round_no < max_rounds:
                    next_pending[event_id] = game
                    if exc.retry_after is not None:
                        retry_afters.append(float(exc.retry_after))
                    failures[event_id] = _failure_record(event_id, exc, attempts[event_id], fallback=True)
                    continue
                failures[event_id] = _failure_record(
                    event_id,
                    exc,
                    attempts[event_id],
                    fallback=exc.retryable,
                )

            permanent = sum(
                1 for eid, failure in failures.items() if eid not in next_pending and not failure.get("fallback")
            )
            log.info(
                "Detalhes rodada %d/%d: ok=%d/%d, pendentes=%d, erros permanentes=%d (%.1fs)",
                round_no,
                max_rounds,
                len(results),
                total,
                len(next_pending),
                permanent,
                time.monotonic() - started,
            )
            pending = next_pending
            if pending and round_no < max_rounds:
                delay = max(retry_afters) if retry_afters else DEFAULT_RETRY_DELAY
                delay = min(MAX_RETRY_DELAY, max(2.0, delay))
                log.info(
                    "Aguardando %.1fs para tentar de novo %d evento(s) com 503/erro temporario...",
                    delay,
                    len(pending),
                )
                await asyncio.sleep(delay)

        log.info(
            "Detalhes concluidos: %d/%d ok, %d falhas (%.1fs)",
            len(results),
            total,
            len(failures),
            time.monotonic() - started,
        )
        return results, failures
