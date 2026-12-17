from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone, tzinfo
from typing import Any

from .grouping import display_group


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def format_event_datetime(starts_at: str | None, tz: tzinfo | None = None) -> tuple[str, str]:
    """Converte starts_at (ISO UTC) em (data, hora) no fuso informado (None = local)."""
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


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _split_teams(event: dict[str, Any]) -> tuple[str | None, str | None]:
    competitors = event.get("competitors") or []
    names = [c.get("name") for c in competitors if isinstance(c, dict) and c.get("name")]
    if len(names) >= 2:
        return names[0], names[1]
    title = str(event.get("name") or "")
    for sep in (" vs. ", " vs ", " x "):
        if sep in title:
            home, away = title.split(sep, 1)
            return home.strip() or None, away.strip() or None
    return (names[0] if names else None), None


def _build_market(market: dict[str, Any], groups: list[str]) -> dict[str, Any]:
    selections: list[dict[str, Any]] = []
    for odd in market.get("odds") or []:
        if not isinstance(odd, dict):
            continue
        price = _num(odd.get("price"))
        odd_id = odd.get("id")
        status = odd.get("status")
        try:
            odd_id_int = int(odd_id) if odd_id is not None else 0
        except (TypeError, ValueError):
            odd_id_int = 0
        is_open = status == 0 and price is not None and price > 1.0 and odd_id_int > 0
        selections.append(
            {
                "odd_id": odd_id_int or None,
                "selection": odd.get("label"),
                "odd": price,
                "status": status,
                "open": is_open,
            }
        )
    return {
        "market_id": market.get("id"),
        "type_id": market.get("typeId"),
        "market": market.get("name"),
        "group": display_group(groups),
        "groups": groups,
        "selections": selections,
    }


def normalize_detail(raw: dict[str, Any], captured_at: str | None = None) -> dict[str, Any]:
    data = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else raw
    event = data.get("event") or {}
    api_groups = data.get("groups") or []
    market_by_id = {m.get("id"): m for m in (event.get("markets") or []) if isinstance(m, dict)}

    groups_by_market: dict[Any, list[str]] = {}
    for group in api_groups:
        if not isinstance(group, dict):
            continue
        name = group.get("name")
        if not isinstance(name, str):
            continue
        for market_id in group.get("marketIds") or []:
            if market_id not in market_by_id:
                continue
            bucket = groups_by_market.setdefault(market_id, [])
            if name not in bucket:
                bucket.append(name)

    markets: list[dict[str, Any]] = []
    seen: set[Any] = set()
    ordered_ids: list[Any] = []
    for group in api_groups:
        if isinstance(group, dict):
            for market_id in group.get("marketIds") or []:
                if market_id in market_by_id and market_id not in seen:
                    seen.add(market_id)
                    ordered_ids.append(market_id)
    for market_id in market_by_id:
        if market_id not in seen:
            seen.add(market_id)
            ordered_ids.append(market_id)

    for market_id in ordered_ids:
        markets.append(_build_market(market_by_id[market_id], groups_by_market.get(market_id, [])))

    home, away = _split_teams(event)
    return {
        "event_id": str(event.get("id")),
        "source": "prematch",
        "detail": "full",
        "sport": "Futebol",
        "league": event.get("championship"),
        "category": event.get("category"),
        "home": home,
        "away": away,
        "starts_at": event.get("startDate"),
        "live": False,
        "markets": markets,
    }


def normalize_list_event(game: dict[str, Any], captured_at: str | None = None) -> dict[str, Any]:
    """Fallback resumido usando os mercados compactos que vem na lista de eventos."""
    markets = [
        _build_market(market, [])
        for market in (game.get("markets") or [])
        if isinstance(market, dict)
    ]
    home, away = _split_teams(game)
    return {
        "event_id": str(game.get("id")),
        "source": "prematch",
        "detail": "summary",
        "sport": "Futebol",
        "league": game.get("championship"),
        "category": game.get("category"),
        "home": home,
        "away": away,
        "starts_at": game.get("startDate"),
        "live": False,
        "markets": markets,
    }


def iter_open_odds(
    events: list[dict[str, Any]],
    captured_at: str,
    tz: tzinfo | None = None,
) -> Iterator[dict[str, Any]]:
    for event in events:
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
            "category": event.get("category"),
            "home_team": event.get("home"),
            "away_team": event.get("away"),
        }
        for market in event.get("markets") or []:
            for sel in market.get("selections") or []:
                if not sel.get("open"):
                    continue
                yield {
                    **base,
                    "market": market.get("market"),
                    "group": market.get("group"),
                    "selection": sel.get("selection"),
                    "odd": sel.get("odd"),
                    "type_id": market.get("type_id"),
                    "market_id": market.get("market_id"),
                    "odd_id": sel.get("odd_id"),
                }


def count_open_odds(events: list[dict[str, Any]]) -> int:
    return sum(1 for _ in iter_open_odds(events, ""))


def count_markets(events: list[dict[str, Any]]) -> int:
    return sum(len(event.get("markets") or []) for event in events)


def count_closed_odds(events: list[dict[str, Any]]) -> int:
    total = 0
    for event in events:
        for market in event.get("markets") or []:
            for sel in market.get("selections") or []:
                if not sel.get("open"):
                    total += 1
    return total
