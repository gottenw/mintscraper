from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from .config import BASE_URL, PASSE_REFRESH_MARGIN_S, PATH_PASSE

log = logging.getLogger("finta_scraper.passe")

CHROME_CANDIDATES = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
)

_FALLBACK_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
_PASSE_RE = re.compile(r"^p1\.\d{10}\.[A-Za-z0-9_-]{16}\.[0-9a-f]{32}$")
_CACHE_FILE = "passe_cache.json"


class PasseUnavailable(RuntimeError):
    """Nao foi possivel obter o token X-Passe pelo navegador."""


@dataclass(slots=True)
class PasseSession:
    token: str
    device: str
    expires_at: float
    user_agent: str | None = None


def find_chrome(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit
    env = os.environ.get("FINTA_CHROME_PATH")
    if env:
        return env
    for name in CHROME_CANDIDATES:
        path = shutil.which(name)
        if path:
            return path
    return None


class PasseBroker:
    """Obtem o token X-Passe usando um Chrome real e o fluxo do proprio site.

    O site usa um widget Cloudflare Turnstile (acao "passe") para emitir o
    token em /rs/finta/public/passe. Ao abrir uma pagina de jogo, o JavaScript
    do site resolve o desafio e guarda o token em localStorage ("rs_passe").
    Nada e forjado: apenas automatizamos um navegador de verdade e lemos o
    token que o proprio site obteve.

    Para evitar abrir o navegador o maximo possivel:
    - o token e salvo em <profile_dir>/passe_cache.json e reutilizado enquanto
      estiver valido (o servidor limita ~128 requisicoes por token);
    - quando o navegador e necessario, a janela abre fora da tela por padrao
      (show_browser=False) e e fechada ao final da coleta.
    """

    def __init__(
        self,
        token_page_path: str,
        *,
        base_url: str = BASE_URL,
        profile_dir: Path,
        headless: bool,
        show_browser: bool = False,
        timeout: float = 60.0,
        chrome_path: str | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token_page_path = token_page_path
        self.profile_dir = Path(profile_dir)
        self.headless = headless
        self.show_browser = show_browser
        self.timeout = timeout
        self.chrome_path = find_chrome(chrome_path)
        self._lock = asyncio.Lock()
        self._cached: PasseSession | None = None
        self._obtained_at = 0.0
        self._pw = None
        self._ctx = None
        self._page = None

    async def get(self, *, force: bool = False) -> PasseSession:
        async with self._lock:
            now = time.time()
            fresh_enough = (
                self._cached is not None
                and now < self._cached.expires_at - PASSE_REFRESH_MARGIN_S
            )
            if fresh_enough and (not force or now - self._obtained_at < 5.0):
                return self._cached

            if not force:
                cached = self._load_cache()
                if cached is not None:
                    self._cached = cached
                    self._obtained_at = 0.0
                    log.info(
                        "X-Passe carregado do cache local (expira em %.0fs); navegador nao sera aberto",
                        max(0.0, cached.expires_at - now),
                    )
                    return cached
            else:
                self._clear_cache()
                self._cached = None

            try:
                await self._ensure_browser()
                session = await self._acquire(force=force)
            except PasseUnavailable:
                raise
            except Exception as exc:
                raise PasseUnavailable(f"falha no navegador: {exc}") from exc
            self._cached = session
            self._obtained_at = time.time()
            self._save_cache(session)
            log.info(
                "X-Passe obtido pelo navegador (expira em %.0fs, device=%s...)",
                max(0.0, session.expires_at - time.time()),
                session.device[:8],
            )
            return session

    async def _ensure_browser(self) -> None:
        if self._page is not None:
            return
        from playwright.async_api import async_playwright

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._pw = await async_playwright().start()
        args = [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--no-first-run",
            "--no-default-browser-check",
            "--lang=pt-BR",
        ]
        if not self.headless and not self.show_browser:
            args.append("--window-position=-32000,-32000")
        log.info(
            "Abrindo Chrome %s para obter X-Passe (perfil: %s)",
            "headless" if self.headless else ("visivel" if self.show_browser else "oculto"),
            self.profile_dir,
        )
        self._ctx = await self._pw.chromium.launch_persistent_context(
            user_data_dir=str(self.profile_dir),
            headless=self.headless,
            executable_path=self.chrome_path,
            viewport={"width": 1366, "height": 900},
            locale="pt-BR",
            args=args,
        )
        self._page = self._ctx.pages[0] if self._ctx.pages else await self._ctx.new_page()

    async def _acquire(self, *, force: bool) -> PasseSession:
        page = self._page
        loop = asyncio.get_running_loop()
        response_future: asyncio.Future = loop.create_future()
        passe_path = f"{self.base_url}{PATH_PASSE}"

        def on_response(resp):
            if response_future.done():
                return
            if resp.url.split("?", 1)[0] == passe_path:
                response_future.set_result(resp)

        page.on("response", on_response)
        target = f"{self.base_url}{self.token_page_path}"
        try:
            if force:
                if not page.url.startswith(self.base_url):
                    await page.goto(self.base_url + "/", wait_until="domcontentloaded", timeout=self.timeout * 1000)
                await page.evaluate(
                    "() => { try { localStorage.removeItem('rs_passe'); } catch (e) {} }"
                )
                if page.url.split("?", 1)[0] == target:
                    await page.reload(wait_until="domcontentloaded", timeout=self.timeout * 1000)
                else:
                    await page.goto(target, wait_until="domcontentloaded", timeout=self.timeout * 1000)
            else:
                await page.goto(target, wait_until="domcontentloaded", timeout=self.timeout * 1000)

            deadline = loop.time() + self.timeout
            fresh_seen = force
            while loop.time() < deadline:
                if response_future.done() and not fresh_seen:
                    try:
                        data = await response_future.result().json()
                        if isinstance(data, dict) and data.get("passe"):
                            fresh_seen = True
                    except Exception:
                        pass
                session = await self._read_state(force=force and not fresh_seen)
                if session is not None and (not force or fresh_seen):
                    return session
                await asyncio.sleep(0.4)
            raise PasseUnavailable(
                "Turnstile nao emitiu o token a tempo. Rode com display (headed) "
                "ou via xvfb-run; headless costuma ser bloqueado pelo desafio."
            )
        finally:
            page.remove_listener("response", on_response)

    async def _read_state(self, *, force: bool) -> PasseSession | None:
        state = await self._page.evaluate(
            """() => {
                try {
                    return {
                        passe: localStorage.getItem('rs_passe'),
                        device: localStorage.getItem('rs_dev'),
                        ua: navigator.userAgent,
                    };
                } catch (e) { return null; }
            }"""
        )
        if not state or not state.get("passe") or not state.get("device"):
            return None
        try:
            raw = json.loads(state["passe"])
        except Exception:
            return None
        token = raw.get("v") if isinstance(raw, dict) else None
        expires_ms = raw.get("ate") if isinstance(raw, dict) else None
        if not isinstance(token, str) or not isinstance(expires_ms, (int, float)):
            return None
        if not token.startswith("p1.") or "." not in token:
            return None
        expires_at = float(expires_ms) / 1000.0
        if expires_at - time.time() < 5.0:
            return None
        if force:
            return None
        return PasseSession(
            token=token,
            device=str(state["device"]),
            expires_at=expires_at,
            user_agent=state.get("ua") or _FALLBACK_UA,
        )

    def _cache_path(self) -> Path:
        return self.profile_dir / _CACHE_FILE

    def _load_cache(self) -> PasseSession | None:
        path = self._cache_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(data, dict):
            return None
        token = data.get("token")
        device = data.get("device")
        expires_at = data.get("expires_at")
        if (
            not isinstance(token, str)
            or not _PASSE_RE.match(token)
            or not isinstance(device, str)
            or not device
            or not isinstance(expires_at, (int, float))
        ):
            return None
        if float(expires_at) - time.time() < PASSE_REFRESH_MARGIN_S:
            return None
        return PasseSession(
            token=token,
            device=device,
            expires_at=float(expires_at),
            user_agent=data.get("user_agent") or _FALLBACK_UA,
        )

    def _save_cache(self, session: PasseSession) -> None:
        try:
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            path = self._cache_path()
            tmp = path.with_suffix(".tmp")
            payload = {
                "token": session.token,
                "device": session.device,
                "expires_at": session.expires_at,
                "user_agent": session.user_agent,
                "saved_at": time.time(),
            }
            tmp.write_text(json.dumps(payload), encoding="utf-8")
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, path)
        except Exception as exc:
            log.debug("Nao foi possivel salvar o cache do X-Passe: %s", exc)

    def _clear_cache(self) -> None:
        try:
            self._cache_path().unlink(missing_ok=True)
        except Exception:
            pass

    async def close(self) -> None:
        try:
            if self._ctx is not None:
                await self._ctx.close()
        except Exception:
            pass
        try:
            if self._pw is not None:
                await self._pw.stop()
        except Exception:
            pass
        self._ctx = None
        self._pw = None
        self._page = None
