from __future__ import annotations

import asyncio
import json
import logging
import random
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx

from .browser import PasseBroker, PasseSession
from .config import (
    API_PREFIX,
    BASE_URL,
    PASSE_REFRESH_MARGIN_S,
    PATH_LOBBY,
    PATH_LIVE_EXTRA,
    PATH_LIVE_STREAM,
    PATH_MATCH,
    PATH_PASSE,
)

log = logging.getLogger("finta_scraper.http")

_DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class FintaApiError(Exception):
    def __init__(
        self,
        status: int,
        detail: str,
        path: str,
        reason_code: str | None = None,
    ) -> None:
        super().__init__(f"HTTP {status} {path}: {detail}")
        self.status = status
        self.detail = detail
        self.path = path
        self.reason_code = reason_code


class FintaClient:
    def __init__(
        self,
        base_url: str = BASE_URL,
        *,
        timeout: float = 20.0,
        max_retries: int = 3,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self._fallback_device = str(uuid.uuid4())
        self._session: PasseSession | None = None
        self._passe_provider: PasseBroker | None = None
        self._http = httpx.AsyncClient(
            base_url=self.base_url + API_PREFIX,
            timeout=httpx.Timeout(timeout, connect=15.0),
            limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
            follow_redirects=True,
        )

    async def __aenter__(self) -> "FintaClient":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    def set_passe_provider(self, provider: PasseBroker | None) -> None:
        self._passe_provider = provider

    def has_passe_provider(self) -> bool:
        return self._passe_provider is not None

    async def ensure_passe(self, *, force: bool = False) -> PasseSession:
        now = time.time()
        if (
            not force
            and self._session is not None
            and now < self._session.expires_at - PASSE_REFRESH_MARGIN_S
        ):
            return self._session
        if self._passe_provider is None:
            raise FintaApiError(
                403,
                "Navegador desabilitado (--no-browser); X-Passe indisponivel.",
                PATH_PASSE,
                "passe",
            )
        self._session = await self._passe_provider.get(force=force)
        return self._session

    def _headers(self, *, passe: bool, referer_path: str) -> dict[str, str]:
        device = self._session.device if self._session else self._fallback_device
        ua = (self._session.user_agent if self._session else None) or _DEFAULT_UA
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": ua,
            "X-Device": device,
            "Referer": self.base_url + referer_path,
            "Accept-Language": "pt-BR,pt;q=0.9",
            "Cache-Control": "no-store",
        }
        if passe and self._session is not None:
            headers["X-Passe"] = self._session.token
        return headers

    async def _get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        passe: bool = False,
        referer_path: str = "/sportsbook",
    ) -> Any:
        attempt = 0
        refreshes = 0
        while True:
            if passe and (self._session is None or time.time() >= self._session.expires_at - PASSE_REFRESH_MARGIN_S):
                await self.ensure_passe()
            headers = self._headers(passe=passe, referer_path=referer_path)
            try:
                resp = await self._http.get(path, params=params, headers=headers)
            except httpx.HTTPError as exc:
                if attempt < self.max_retries:
                    attempt += 1
                    await self._sleep_backoff(attempt)
                    continue
                raise FintaApiError(0, f"falha de rede: {exc}", path) from exc

            payload = self._try_json(resp)
            if resp.status_code == 200:
                return payload

            reason = payload.get("reason_code") if isinstance(payload, dict) else None
            detail = (
                (payload.get("detail") or payload.get("error") or f"HTTP {resp.status_code}")
                if isinstance(payload, dict)
                else f"HTTP {resp.status_code}"
            )

            if resp.status_code == 403 and reason == "passe" and passe and refreshes < 2:
                refreshes += 1
                log.info("X-Passe recusado em %s; renovando pelo navegador...", path)
                await self.ensure_passe(force=True)
                continue

            if resp.status_code == 429 or 500 <= resp.status_code < 600:
                if attempt < self.max_retries:
                    attempt += 1
                    delay = self._retry_after(resp)
                    if delay is None:
                        delay = self._backoff_delay(attempt)
                    log.warning(
                        "HTTP %s em %s; retry %d/%d em %.1fs",
                        resp.status_code,
                        path,
                        attempt,
                        self.max_retries,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue

            raise FintaApiError(resp.status_code, str(detail), path, reason)

    async def get_lobby(self, *, hours: int = 360) -> dict[str, Any]:
        params = {"hours": hours}
        data = await self._get_json(PATH_LOBBY, params=params, passe=False, referer_path="/sportsbook")
        if not isinstance(data, dict):
            raise FintaApiError(200, "resposta inesperada do lobby", PATH_LOBBY)
        return data

    async def get_match(self, match_id: str) -> dict[str, Any]:
        path = PATH_MATCH + _quote(match_id)
        data = await self._get_json(
            path,
            params={"et": 1},
            passe=True,
            referer_path=f"/jogo/{match_id}",
        )
        if not isinstance(data, dict) or "markets" not in data:
            raise FintaApiError(200, "resposta inesperada do jogo", path)
        return data

    async def get_live_extra(self, live_id: str) -> dict[str, Any]:
        path = PATH_LIVE_EXTRA + _quote(live_id)
        data = await self._get_json(
            path,
            passe=True,
            referer_path=f"/ao-vivo/jogo/{live_id}",
        )
        if not isinstance(data, dict):
            raise FintaApiError(200, "resposta inesperada do live/extra", path)
        return data

    async def iter_live_lines(self) -> AsyncIterator[str]:
        """Itera as linhas SSE do stream publico de odds ao vivo."""
        headers = {
            "Accept": "text/event-stream",
            "User-Agent": _DEFAULT_UA,
            "X-Device": self._session.device if self._session else self._fallback_device,
            "Referer": self.base_url + "/ao-vivo",
            "Accept-Language": "pt-BR,pt;q=0.9",
            "Cache-Control": "no-cache",
        }
        timeout = httpx.Timeout(connect=15.0, read=35.0, write=10.0, pool=10.0)
        async with self._http.stream(
            "GET",
            PATH_LIVE_STREAM,
            headers=headers,
            timeout=timeout,
        ) as resp:
            if resp.status_code != 200:
                body = (await resp.aread()).decode("utf-8", "replace")
                try:
                    payload = json.loads(body)
                except Exception:
                    payload = {}
                reason = payload.get("reason_code") if isinstance(payload, dict) else None
                detail = payload.get("detail") if isinstance(payload, dict) else f"HTTP {resp.status_code}"
                raise FintaApiError(resp.status_code, str(detail or f"HTTP {resp.status_code}"), PATH_LIVE_STREAM, reason)
            async for line in resp.aiter_lines():
                yield line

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
            return max(0.0, min(60.0, float(value)))
        except ValueError:
            return None

    def _backoff_delay(self, attempt: int) -> float:
        return min(30.0, (1.5 * (2 ** (attempt - 1))) + random.uniform(0.0, 0.6))

    async def _sleep_backoff(self, attempt: int) -> None:
        await asyncio.sleep(self._backoff_delay(attempt))


def _quote(value: str) -> str:
    from urllib.parse import quote

    return quote(str(value), safe="")
