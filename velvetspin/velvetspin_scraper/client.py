from __future__ import annotations

import asyncio
import json
import logging
import random
from typing import Any

import httpx

from .config import (
    API_PREFIX,
    BASE_URL,
    MAX_RETRY_DELAY,
    PATH_EVENT_DETAIL,
    PATH_EVENTS,
    PATH_MENU_SPORTS,
    USER_AGENT,
)

log = logging.getLogger("velvetspin_scraper.http")


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        detail: str,
        path: str,
        *,
        retry_after: float | None = None,
        code: str | None = None,
        retryable: bool | None = None,
    ) -> None:
        super().__init__(f"HTTP {status} {path}: {detail}")
        self.status = status
        self.detail = detail
        self.path = path
        self.retry_after = retry_after
        self.code = code
        if retryable is None:
            retryable = status == 0 or status == 429 or 500 <= status < 600
        self.retryable = retryable


class Play99Client:
    """Cliente HTTP para o proxy nativo de esportes da VelvetSpin."""

    def __init__(
        self,
        base_url: str = BASE_URL,
        *,
        timeout: float = 30.0,
        max_retries: int = 4,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        headers = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
            "Accept-Language": "pt-BR,pt;q=0.9",
            "Referer": self.base_url + "/sports",
            "Origin": self.base_url,
        }
        self._http = httpx.AsyncClient(
            base_url=self.base_url + API_PREFIX,
            headers=headers,
            timeout=httpx.Timeout(timeout, connect=15.0),
            limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
            follow_redirects=True,
        )

    async def __aenter__(self) -> "Play99Client":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def get_sports(self) -> list[dict[str, Any]]:
        data = await self._get_json(PATH_MENU_SPORTS, max_attempts=self.max_retries)
        payload = data.get("data") if isinstance(data, dict) else None
        return payload if isinstance(payload, list) else []

    async def list_events_page(self, *, sport_id: int, page: int, page_size: int) -> dict[str, Any]:
        params = {"sportId": sport_id, "pageSize": page_size, "page": page}
        data = await self._get_json(PATH_EVENTS, params=params, max_attempts=self.max_retries)
        payload = data.get("data") if isinstance(data, dict) else None
        if not isinstance(payload, dict):
            raise ApiError(200, "resposta inesperada na lista de eventos", PATH_EVENTS)
        return payload

    async def get_all_events(
        self,
        *,
        sport_id: int,
        page_size: int,
        max_pages: int = 300,
    ) -> tuple[list[dict[str, Any]], int]:
        events: list[dict[str, Any]] = []
        seen: set[int] = set()
        page = 1
        pages = 0
        while page <= max_pages:
            payload = await self.list_events_page(sport_id=sport_id, page=page, page_size=page_size)
            pages += 1
            page_events = payload.get("events") or []
            for event in page_events:
                event_id = event.get("id")
                if event_id is None or event_id in seen:
                    continue
                seen.add(event_id)
                events.append(event)
            has_more = bool(payload.get("hasMore"))
            log.debug(
                "Lista pagina %d: %d eventos (hasMore=%s, acumulado=%d)",
                page,
                len(page_events),
                has_more,
                len(events),
            )
            if not has_more or not page_events:
                break
            page += 1
            await asyncio.sleep(0.05)
        return events, pages

    async def get_event_detail(self, event_id: int | str) -> dict[str, Any]:
        """Uma unica tentativa: quem orquestra os retries (503) e o scraper."""
        path = PATH_EVENT_DETAIL + str(event_id)
        data = await self._get_json(path, max_attempts=1, allow_retry=False)
        payload = data.get("data") if isinstance(data, dict) else None
        if not isinstance(payload, dict) or not isinstance(payload.get("event"), dict):
            raise ApiError(200, "resposta inesperada do detalhe do evento", path, retryable=False)
        return data

    async def _get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        max_attempts: int = 4,
        allow_retry: bool = True,
    ) -> Any:
        attempt = 0
        while True:
            try:
                resp = await self._http.get(path, params=params)
            except httpx.HTTPError as exc:
                if allow_retry and attempt + 1 < max_attempts:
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
            code = None
            if isinstance(payload, dict):
                detail = str(payload.get("message") or payload.get("statusMessage") or payload.get("detail") or detail)
                inner = payload.get("data")
                if isinstance(inner, dict) and inner.get("code"):
                    code = str(inner.get("code"))
            elif resp.text:
                detail = resp.text[:200]

            retryable = status == 429 or 500 <= status < 600
            if allow_retry and retryable and attempt + 1 < max_attempts:
                attempt += 1
                delay = retry_after if retry_after is not None else self._backoff(attempt)
                delay = min(MAX_RETRY_DELAY, max(1.0, delay))
                log.warning(
                    "HTTP %s em %s (%s); retry %d/%d em %.1fs",
                    status,
                    path,
                    code or detail,
                    attempt,
                    max_attempts - 1,
                    delay,
                )
                await asyncio.sleep(delay)
                continue

            raise ApiError(status, detail, path, retry_after=retry_after, code=code, retryable=retryable)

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
        return min(MAX_RETRY_DELAY, (1.5 * (2 ** (attempt - 1))) + random.uniform(0.0, 0.6))
