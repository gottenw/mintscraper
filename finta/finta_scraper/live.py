from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from .client import FintaClient
from .config import FOOTBALL_SPORT_ID

log = logging.getLogger("finta_scraper.live")


class LiveBook:
    """Mantem o estado das odds ao vivo aplicando snap / ev / rm do SSE."""

    def __init__(self, sport_id: str = FOOTBALL_SPORT_ID) -> None:
        self.sport_id = str(sport_id)
        self.events: dict[str, dict[str, Any]] = {}
        self.snapshot_seen = False
        self.updates = 0
        self.removals = 0

    def apply(self, event_name: str, payload: Any) -> None:
        if event_name == "snap":
            fresh: dict[str, dict[str, Any]] = {}
            if isinstance(payload, list):
                for item in payload:
                    if (
                        isinstance(item, dict)
                        and item.get("id")
                        and str(item.get("sp")) == self.sport_id
                    ):
                        fresh[str(item["id"])] = item
            self.events = fresh
            self.snapshot_seen = True
            return

        if event_name == "ev":
            if (
                isinstance(payload, dict)
                and payload.get("id")
                and str(payload.get("sp")) == self.sport_id
            ):
                self.events[str(payload["id"])] = payload
                self.updates += 1
            return

        if event_name == "rm":
            ids: list[str] = []
            if isinstance(payload, str):
                ids = [payload]
            elif isinstance(payload, list):
                ids = [str(x) for x in payload if x]
            elif isinstance(payload, dict) and payload.get("id"):
                ids = [str(payload["id"])]
            for event_id in ids:
                if event_id in self.events:
                    del self.events[event_id]
                    self.removals += 1
            return


async def collect_live_snapshot(
    client: FintaClient,
    *,
    window_s: float,
    sport_id: str = FOOTBALL_SPORT_ID,
) -> list[dict[str, Any]]:
    """Le o stream SSE por alguns segundos e devolve o estado consolidado."""
    started = time.monotonic()
    hard_deadline = started + window_s + 30.0
    book = LiveBook(sport_id)
    snap_at: float | None = None

    event_name = "message"
    data_parts: list[str] = []

    async def handle_event() -> bool:
        nonlocal event_name, data_parts, snap_at
        if not data_parts:
            event_name, data_parts = "message", []
            return False
        name = event_name
        raw = "".join(data_parts)
        event_name, data_parts = "message", []
        try:
            payload = json.loads(raw)
        except Exception:
            return False
        if name == "snap" and snap_at is None:
            snap_at = time.monotonic()
            log.info("Snapshot ao vivo recebido (%d eventos no total)", len(payload) if isinstance(payload, list) else 0)
        book.apply(name, payload)
        if snap_at is not None and time.monotonic() >= snap_at + window_s:
            return True
        return False

    async for line in client.iter_live_lines():
        if time.monotonic() > hard_deadline:
            log.warning("Stream ao vivo sem snapshot dentro do limite de espera.")
            break
        if line == "":
            if await handle_event():
                break
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event_name = line[6:].strip() or "message"
        elif line.startswith("data:"):
            data_parts.append(line[5:].strip())

    elapsed = time.monotonic() - started
    log.info(
        "Stream ao vivo: %d eventos de futebol (snapshot=%s, updates=%d, removals=%d, %.1fs)",
        len(book.events),
        book.snapshot_seen,
        book.updates,
        book.removals,
        elapsed,
    )
    return sorted(book.events.values(), key=lambda e: str(e.get("id")))
