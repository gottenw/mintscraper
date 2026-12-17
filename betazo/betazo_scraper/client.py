from __future__ import annotations

import asyncio
import json
import logging
import random
from typing import Any

import httpx

from .config import (
    BASE_URL,
    LANG,
    PATH_MARKET_TYPES,
    PATH_PERIODS,
    PATH_PREMATCH,
    USER_AGENT,
)

log = logging.getLogger("betazo_scraper.http")


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        detail: str,
        path: str,
        *,
        retry_after: float | None = None,
        retryable: bool | None = None,
    ) -> None:
        super().__init__(f"HTTP {status} {path}: {detail}")
        self.status = status
        self.detail = detail
        self.path = path
        self.retry_after = retry_after
        if retryable is None:
            retryable = status == 0 or status == 429 or 500 <= status < 600
        self.retryable = retryable


class BetazoClient:
    """Cliente HTTP para a API de odds da Betazo (Montara)."""

    def __init__(
        self,
        base_url: str = BASE_URL,
        *,
        timeout: float = 60.0,
        max_retries: int = 4,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        headers = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
            "Accept-Language": "pt-BR,pt;q=0.9",
            "Referer": self.base_url + "/pt/proximos/esporte/soccer",
            "Origin": self.base_url,
        }
        self._http = httpx.AsyncClient(
            base_url=self.base_url,
            headers=headers,
            timeout=httpx.Timeout(timeout, connect=15.0),
            limits=httpx.Limits(max_connections=8, max_keepalive_connections=4),
            follow_redirects=True,
        )

    async def __aenter__(self) -> "BetazoClient":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def get_prematch_page(self, *, sport_id: int, limit: int, offset: int) -> dict[str, Any]:
        data = await self._get_json(
            PATH_PREMATCH,
            params={"sport": sport_id, "limit": limit, "offset": offset},
            max_attempts=self.max_retries,
        )
        payload = data.get("data") if isinstance(data, dict) else None
        if not isinstance(payload, dict):
            raise ApiError(200, "resposta inesperada de /api/odds/prematch", PATH_PREMATCH)
        return payload

    async def get_all_prematch(
        self,
        *,
        sport_id: int,
        page_size: int,
        concurrency: int = 3,
        max_pages: int = 100,
    ) -> tuple[list[dict[str, Any]], int, int]:
        first = await self.get_prematch_page(sport_id=sport_id, limit=page_size, offset=0)
        seen: set[Any] = set()
        events: list[dict[str, Any]] = []

        def add(batch: list[dict[str, Any]] | None) -> int:
            added = 0
            for event in batch or []:
                event_id = event.get("id")
                if event_id is None or event_id in seen:
                    continue
                seen.add(event_id)
                events.append(event)
                added += 1
            return added

        add(first.get("events"))
        try:
            total = int(first.get("total") or 0)
        except (TypeError, ValueError):
            total = 0
        pages = 1
        offset = page_size
        sem = asyncio.Semaphore(max(1, concurrency))

        async def fetch(page_offset: int) -> tuple[int, dict[str, Any]]:
            async with sem:
                data = await self.get_prematch_page(sport_id=sport_id, limit=page_size, offset=page_offset)
                return page_offset, data

        while offset < total and pages < max_pages:
            offsets = list(range(offset, total, page_size))[: max(0, max_pages - pages)]
            if not offsets:
                break
            results = await asyncio.gather(*(fetch(off) for off in offsets))
            pages += len(offsets)
            added_here = 0
            for _, data in results:
                added_here += add(data.get("events"))
                try:
                    latest_total = int(data.get("total") or 0)
                except (TypeError, ValueError):
                    latest_total = 0
                if latest_total:
                    total = latest_total
            log.debug(
                "Paginas %s: +%d eventos (total API=%d, acumulado=%d)",
                offsets,
                added_here,
                total,
                len(events),
            )
            if added_here == 0 and all(len((data.get("events") or [])) < page_size for _, data in results):
                break
            offset = offsets[-1] + page_size
        return events, pages, total

    async def get_market_types(self, lang: str = LANG) -> list[dict[str, Any]]:
        data = await self._get_json(PATH_MARKET_TYPES, params={"lang": lang}, max_attempts=self.max_retries)
        payload = data.get("data") if isinstance(data, dict) else data
        return payload if isinstance(payload, list) else []

    async def get_periods(self, sport_id: int, lang: str = LANG) -> list[dict[str, Any]]:
        data = await self._get_json(
            PATH_PERIODS,
            params={"sportId": sport_id, "lang": lang},
            max_attempts=self.max_retries,
        )
        payload = data.get("data") if isinstance(data, dict) else data
        return payload if isinstance(payload, list) else []

    async def _get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        max_attempts: int = 4,
    ) -> Any:
        attempt = 0
        while True:
            try:
                resp = await self._http.get(path, params=params)
            except httpx.HTTPError as exc:
                if attempt + 1 < max_attempts:
                    attempt += 1
                    delay = self._backoff(attempt)
                    log.warning("Falha de rede em %s (%s); retry %d/%d em %.1fs", path, exc, attempt, max_attempts - 1, delay)
                    await asyncio.sleep(delay)
                    continue
                raise ApiError(0, f"falha de rede: {exc}", path) from exc

            payload = self._try_json(resp)
            if resp.status_code == 200:
                return payload

            status = resp.status_code
            retry_after = self._retry_after(resp)
            detail = f"HTTP {status}"
            if isinstance(payload, dict):
                detail = str(payload.get("message") or payload.get("error") or payload.get("detail") or detail)
            elif resp.text:
                detail = resp.text[:200]

            retryable = status == 429 or 500 <= status < 600
            if retryable and attempt + 1 < max_attempts:
                attempt += 1
                delay = retry_after if retry_after is not None else self._backoff(attempt)
                delay = min(30.0, max(1.0, delay))
                log.warning(
                    "HTTP %s em %s (%s); retry %d/%d em %.1fs",
                    status,
                    path,
                    detail,
                    attempt,
                    max_attempts - 1,
                    delay,
                )
                await asyncio.sleep(delay)
                continue
            raise ApiError(status, detail, path, retry_after=retry_after, retryable=retryable)

    def _try_json(self, resp: httpx.Response) -> Any:
        try:
            return resp.json()
        except Exception:
            return None

    def _retry_after(self, resp: httpx.Response) -> float | None:
        value = resp.headers.get("retry-after")
        if not value:
            return None
        try:
            return max(0.0, float(value))
        except ValueError:
            return None

    def _backoff(self, attempt: int) -> float:
        return min(30.0, (1.5 * (2 ** (attempt - 1))) + random.uniform(0.0, 0.6))
