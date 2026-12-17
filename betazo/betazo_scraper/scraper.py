from __future__ import annotations

import asyncio
import logging
from typing import Any

from .client import BetazoClient
from .config import Settings
from .labels import PERIOD_NAMES_PT
from .markets import MarketFilter, filter_events, save_learned_catalog
from .normalize import (
    count_closed_odds,
    count_markets,
    count_open_odds,
    normalize_event,
    utc_now_iso,
)

log = logging.getLogger("betazo_scraper")


def _int_or_none(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class BetazoScraper:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def run(self) -> dict[str, Any]:
        s = self.settings
        market_filter = s.market_filter or MarketFilter.all()
        log.info(
            "Coleta iniciada: esporte=%s (id=%d) mercados=%s paginas=%d",
            s.sport_name,
            s.sport_id,
            ",".join(market_filter.describe()),
            s.page_size,
        )
        catalog_notes: list[str] = []
        async with BetazoClient(s.base_url, timeout=s.timeout) as client:
            captured_at = utc_now_iso()
            events_raw, pages, total = await client.get_all_prematch(
                sport_id=s.sport_id,
                page_size=s.page_size,
                concurrency=s.concurrency,
            )
            log.info(
                "Lista prematch: %d eventos em %d pagina(s) (total informado pela API: %d)",
                len(events_raw),
                pages,
                total,
            )
            try:
                market_types_raw, periods_raw = await asyncio.gather(
                    client.get_market_types(s.lang),
                    client.get_periods(s.sport_id, s.lang),
                )
            except Exception as exc:
                log.warning("Falha ao obter catalogo de nomes/periodos; usando nomes da API: %s", exc)
                market_types_raw, periods_raw = [], []
                catalog_notes.append(str(exc))

        market_types: dict[int, dict[str, Any]] = {}
        for item in market_types_raw or []:
            if isinstance(item, dict):
                mid = _int_or_none(item.get("id"))
                if mid is not None:
                    market_types[mid] = item
        period_names: dict[int, str] = dict(PERIOD_NAMES_PT)
        for item in periods_raw or []:
            if isinstance(item, dict):
                pid = _int_or_none(item.get("period_identifier"))
                name = item.get("name")
                if pid is not None and pid not in period_names and isinstance(name, str) and name.strip():
                    period_names[pid] = name.strip()

        games: list[dict[str, Any]] = []
        seen: set[Any] = set()
        live_ignored = 0
        for event in events_raw:
            if str(event.get("sportId")) != str(s.sport_id):
                continue
            event_id = event.get("id")
            if event_id is None or event_id in seen:
                continue
            seen.add(event_id)
            if event.get("isLive"):
                live_ignored += 1
                continue
            games.append(event)
        games.sort(key=lambda e: (str(e.get("startTime") or ""), str(e.get("id") or "")))
        log.info("Pre-match: %d eventos (live ignorados: %d)", len(games), live_ignored)
        if s.max_events is not None:
            games = games[: s.max_events]
            log.info("Limite --max-events aplicado: %d eventos", len(games))

        prematch_events = [
            normalize_event(
                event,
                market_types=market_types,
                period_names=period_names,
                captured_at=captured_at,
            )
            for event in games
        ]

        if prematch_events:
            try:
                learned = save_learned_catalog(s.profile_dir, prematch_events)
                if learned:
                    log.info(
                        "Catalogo de mercados atualizado: %d mercado(s)/periodo(s) novo(s) no perfil %s",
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
                "api_prefix": "/api",
                "sport_id": s.sport_id,
                "pages": pages,
                "list_events_total": len(events_raw),
                "selected_markets": market_filter.describe(),
                "max_events": s.max_events,
            },
            "summary": {
                "prematch_events_listed": len(games),
                "prematch_events": len(prematch_events),
                "prematch_events_dropped_no_selected_market": dropped,
                "prematch_events_skipped_live": live_ignored,
                "prematch_markets": count_markets(prematch_events),
                "prematch_open_odds": open_odds,
                "prematch_closed_odds": count_closed_odds(prematch_events),
                "total_open_odds": open_odds,
                "failures": catalog_notes,
            },
            "prematch": prematch_events,
        }
        log.info(
            "Resumo: %d jogos (%d sem mercado selecionado) | %d mercados | %d odds abertas",
            len(prematch_events),
            dropped,
            result["summary"]["prematch_markets"],
            open_odds,
        )
        return result
