from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone, tzinfo
from typing import Any

from .config import FOOTBALL_SPORT_NAME

_CX_MARKET_NAMES = {
    "gols": "Total",
    "btts": "Both to score",
    "ah": "Spread",
    "cs": "Correct Score",
    "esc": "Total - Corners",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def format_event_datetime(starts_at: str | None, tz: tzinfo | None = None) -> tuple[str, str]:
    """Converte starts_at (ISO UTC) em (data, hora) no fuso informado.

    tz=None usa o fuso local do sistema.
    """
    if not starts_at:
        return "", ""
    try:
        dt = datetime.fromisoformat(str(starts_at).replace("Z", "+00:00"))
    except ValueError:
        return "", ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    local = dt.astimezone(tz) if tz is not None else dt.astimezone()
    return local.strftime("%Y-%m-%d"), local.strftime("%H:%M")


def _iso_from_ms(ms: Any) -> str | None:
    if not isinstance(ms, (int, float)) or ms <= 0:
        return None
    return (
        datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _odd(value: Any) -> float | None:
    odd = _num(value)
    if odd is None or odd <= 0:
        return None
    return odd


def normalize_prematch_match(raw: dict[str, Any], captured_at: str) -> dict[str, Any]:
    event_locked = raw.get("game_lock") is not None
    markets: list[dict[str, Any]] = []
    for market in raw.get("markets") or []:
        selections: list[dict[str, Any]] = []
        for sel in market.get("selections") or []:
            odd = _odd(sel.get("odd"))
            locked = bool(sel.get("locked")) or bool(sel.get("live_lock")) or event_locked
            selections.append(
                {
                    "sel_id": sel.get("sel_id"),
                    "selection": sel.get("selection"),
                    "selection_line": _num(sel.get("line")),
                    "odd": odd,
                    "locked": locked,
                    "open": (not locked) and odd is not None,
                }
            )
        markets.append(
            {
                "market": market.get("market"),
                "period": market.get("period") if market.get("period") is not None else 0,
                "line": _num(market.get("line")),
                "family": market.get("family"),
                "selections": selections,
            }
        )
    return {
        "event_id": str(raw.get("id")),
        "source": "prematch",
        "detail": "full",
        "sport": raw.get("sport") or FOOTBALL_SPORT_NAME,
        "league": raw.get("league"),
        "home": raw.get("home"),
        "away": raw.get("away"),
        "starts_at": raw.get("starts_at"),
        "closes_at": raw.get("closes_at"),
        "live": None,
        "markets": markets,
    }


def normalize_lobby_summary(game: dict[str, Any], captured_at: str) -> dict[str, Any]:
    """Fallback: odds compactas do lobby (1X2 + mercados 'cx') quando o
    detalhe completo do jogo nao esta disponivel."""
    event_locked = bool(game.get("locked"))
    markets: list[dict[str, Any]] = []

    def add_selection(sel_id, name, odd_value, locked_value, line=None) -> dict[str, Any]:
        odd = _odd(odd_value)
        locked = event_locked or bool(locked_value)
        return {
            "sel_id": sel_id,
            "selection": name,
            "selection_line": _num(line),
            "odd": odd,
            "locked": locked,
            "open": (not locked) and odd is not None,
        }

    primary = game.get("x") or []
    if primary:
        sels = []
        for item in primary:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            sels.append(
                add_selection(
                    item[0],
                    item[1],
                    item[2] if len(item) > 2 else None,
                    item[3] if len(item) > 3 else False,
                )
            )
        markets.append(
            {
                "market": game.get("mk") or "1X2",
                "period": 0,
                "line": 0.0,
                "family": "resultado",
                "selections": sels,
            }
        )

    for cx in game.get("cx") or []:
        if not isinstance(cx, (list, tuple)) or len(cx) < 4:
            continue
        code, name, line, rows = cx[0], cx[1], cx[2], cx[3]
        market_name = _CX_MARKET_NAMES.get(str(code), name or str(code))
        if str(code) == "cods":
            continue
        line_values = line if isinstance(line, (list, tuple)) else None
        base_line = None if line_values is not None else _num(line)
        sels = []
        for idx, row in enumerate(rows or []):
            if not isinstance(row, (list, tuple)) or len(row) < 2:
                continue
            sel_line = None
            if line_values is not None and idx < len(line_values):
                sel_line = line_values[idx]
            elif base_line is not None:
                sel_line = base_line
            sels.append(
                add_selection(
                    row[0],
                    row[1],
                    row[2] if len(row) > 2 else None,
                    row[3] if len(row) > 3 else False,
                    sel_line,
                )
            )
        markets.append(
            {
                "market": market_name,
                "period": 0,
                "line": base_line,
                "family": None,
                "selections": sels,
            }
        )

    return {
        "event_id": str(game.get("id")),
        "source": "prematch",
        "detail": "summary",
        "sport": game.get("sport") or FOOTBALL_SPORT_NAME,
        "league": game.get("league"),
        "home": game.get("home"),
        "away": game.get("away"),
        "starts_at": game.get("starts_at"),
        "closes_at": game.get("closes_at"),
        "live": None,
        "markets": markets,
    }


def normalize_live_event(
    raw: dict[str, Any],
    extra: dict[str, Any] | None = None,
    captured_at: str | None = None,
    sport: str = FOOTBALL_SPORT_NAME,
) -> dict[str, Any]:
    """Normaliza um evento do stream ao vivo (mk) + mercados extras (xm)."""
    event_id = str(raw.get("id"))
    entries: list[dict[str, Any]] = []
    for key in ("mk", "xm"):
        if key == "mk":
            entries.extend(entry for entry in (raw.get("mk") or []) if isinstance(entry, dict))
        else:
            if isinstance(extra, dict) and extra.get("id") in (None, raw.get("id")):
                entries.extend(entry for entry in (extra.get("xm") or []) if isinstance(entry, dict))

    suspended = bool(raw.get("lk")) or bool((extra or {}).get("lk"))
    markets: list[dict[str, Any]] = []
    for entry in entries:
        name = entry.get("n") or entry.get("name")
        period = entry.get("p") if entry.get("p") is not None else 0
        for line_entry in entry.get("ln") or []:
            if not isinstance(line_entry, dict):
                continue
            line_value = _num(line_entry.get("l"))
            line_locked = bool(line_entry.get("z"))
            selections: list[dict[str, Any]] = []
            for sel in line_entry.get("s") or []:
                if not isinstance(sel, dict):
                    continue
                odd = _odd(sel.get("o"))
                locked = suspended or line_locked or bool(sel.get("z"))
                token_m = sel.get("m")
                token_x = sel.get("x")
                live_token = f"lv~{token_m}~{token_x}" if token_m or token_x else None
                selections.append(
                    {
                        "sel_id": None,
                        "live_token": live_token,
                        "selection": sel.get("k"),
                        "selection_line": _num(sel.get("l")),
                        "line_now": _num(sel.get("n")),
                        "odd": odd,
                        "locked": locked,
                        "open": (not locked) and odd is not None,
                    }
                )
            markets.append(
                {
                    "market": name,
                    "period": period,
                    "line": line_value,
                    "family": None,
                    "selections": selections,
                }
            )

    detail = "base+extra" if extra is not None else "base"
    return {
        "event_id": event_id,
        "source": "live",
        "detail": detail,
        "sport": sport,
        "league": raw.get("lg"),
        "home": raw.get("h"),
        "away": raw.get("a"),
        "starts_at": _iso_from_ms(raw.get("st")),
        "closes_at": None,
        "live": {
            "minute": raw.get("mi"),
            "score": raw.get("sc"),
            "phase": raw.get("pe"),
            "suspended": suspended,
        },
        "markets": markets,
    }


def iter_open_odds(
    events: list[dict[str, Any]],
    captured_at: str,
    tz: tzinfo | None = None,
) -> Iterator[dict[str, Any]]:
    for event in events:
        live = event.get("live") or {}
        event_date, event_time = format_event_datetime(event.get("starts_at"), tz)
        base = {
            "captured_at": captured_at,
            "source": event.get("source"),
            "detail": event.get("detail"),
            "event_id": event.get("event_id"),
            "event_date": event_date,
            "event_time": event_time,
            "starts_at": event.get("starts_at"),
            "league": event.get("league"),
            "home_team": event.get("home"),
            "away_team": event.get("away"),
            "live_minute": live.get("minute"),
            "live_score": live.get("score"),
        }
        for market in event.get("markets") or []:
            for sel in market.get("selections") or []:
                if not sel.get("open"):
                    continue
                yield {
                    **base,
                    "market": market.get("market"),
                    "period": market.get("period"),
                    "line": market.get("line"),
                    "family": market.get("family"),
                    "selection": sel.get("selection"),
                    "selection_line": sel.get("selection_line"),
                    "line_now": sel.get("line_now"),
                    "odd": sel.get("odd"),
                    "sel_id": sel.get("sel_id"),
                    "live_token": sel.get("live_token"),
                }


def count_open_odds(events: list[dict[str, Any]]) -> int:
    return sum(1 for _ in iter_open_odds(events, ""))


def count_markets(events: list[dict[str, Any]]) -> int:
    return sum(len(event.get("markets") or []) for event in events)
