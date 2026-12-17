from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone, tzinfo
from typing import Any

from .labels import (
    category_label,
    display_label,
    friendly_selection,
    period_name_pt,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def format_event_datetime(starts_at: str | None, tz: tzinfo | None = None) -> tuple[str, str]:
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


def _int_or_none(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _float_or_none(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return number


def _odds(value: Any) -> float | None:
    number = _float_or_none(value)
    if number is None or number <= 0:
        return None
    return number


def _split_teams(event: dict[str, Any]) -> tuple[str | None, str | None]:
    home = event.get("homeTeam")
    away = event.get("awayTeam")
    if isinstance(home, str) and isinstance(away, str) and home and away:
        return home, away
    title = str(event.get("name") or "")
    for sep in (" - ", " vs. ", " vs "):
        if sep in title:
            parts = title.split(sep, 1)
            return parts[0].strip() or None, parts[1].strip() or None
    return (home if isinstance(home, str) else None), (away if isinstance(away, str) else None)


def normalize_event(
    raw_event: dict[str, Any],
    *,
    market_types: dict[int, dict[str, Any]] | None = None,
    period_names: dict[Any, str] | None = None,
    captured_at: str | None = None,
) -> dict[str, Any]:
    market_types = market_types or {}
    period_names = period_names or {}
    event = raw_event
    home, away = _split_teams(event)
    is_live = bool(event.get("isLive"))
    is_suspended = bool(event.get("isSuspended"))

    markets: list[dict[str, Any]] = []
    for market in event.get("markets") or []:
        if not isinstance(market, dict):
            continue
        market_id = _int_or_none(market.get("marketId"))
        period = _int_or_none(market.get("periodIdentifier"))
        if period is None:
            period = 0
        market_type = market_types.get(market_id, {}) if market_id is not None else {}
        localized = market_type.get("name") if isinstance(market_type.get("name"), str) and market_type["name"].strip() else None
        raw_market = market.get("name")
        if not localized:
            localized = raw_market or f"Mercado {market_id}"
        category = category_label(market_id, market_type)
        fallback_period = period_names.get(period)
        if fallback_period is None:
            fallback_period = period_names.get(str(period))
        pname = period_name_pt(period, fallback_period if isinstance(fallback_period, str) else None)
        label = display_label(localized, period, pname)
        market_active = bool(market.get("isActive", True)) and not is_live and not is_suspended

        selections: list[dict[str, Any]] = []
        for line in market.get("lines") or []:
            if not isinstance(line, dict):
                continue
            line_value = _float_or_none(line.get("line"))
            for sel in line.get("selections") or []:
                if not isinstance(sel, dict):
                    continue
                odds = _odds(sel.get("odds"))
                sel_active = bool(sel.get("isActive", True))
                is_open = market_active and sel_active and odds is not None and odds > 1.0
                friendly = friendly_selection(
                    market_id=market_id,
                    home=home,
                    away=away,
                    kind=sel.get("kind"),
                    raw_name=sel.get("name"),
                    selection=sel,
                    line_value=line_value,
                )
                selections.append(
                    {
                        "selection_id": str(sel.get("id")) if sel.get("id") is not None else None,
                        "selection": friendly,
                        "selection_raw": sel.get("name"),
                        "kind": sel.get("kind"),
                        "line": line_value,
                        "odd": odds,
                        "active": sel_active,
                        "open": is_open,
                    }
                )
        markets.append(
            {
                "market_id": str(market_id) if market_id is not None else str(market.get("marketId")),
                "market": localized,
                "market_raw": raw_market,
                "market_category": category,
                "period": period,
                "period_name": pname,
                "label": label,
                "market_type": market.get("type"),
                "active": bool(market.get("isActive", True)),
                "selections": selections,
            }
        )

    return {
        "event_id": str(event.get("id")),
        "source": "prematch",
        "detail": "full",
        "sport": "Futebol",
        "league": event.get("leagueName"),
        "league_id": event.get("leagueId"),
        "league_tier": event.get("leagueTier"),
        "region_id": event.get("regionId"),
        "home": home,
        "away": away,
        "starts_at": event.get("startTime"),
        "live": is_live,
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
            "home_team": event.get("home"),
            "away_team": event.get("away"),
        }
        for market in event.get("markets") or []:
            for sel in market.get("selections") or []:
                if not sel.get("open"):
                    continue
                yield {
                    **base,
                    "market_category": market.get("market_category"),
                    "market": market.get("market"),
                    "period": market.get("period"),
                    "period_name": market.get("period_name"),
                    "selection": sel.get("selection"),
                    "selection_raw": sel.get("selection_raw"),
                    "kind": sel.get("kind"),
                    "line": sel.get("line"),
                    "odd": sel.get("odd"),
                    "market_id": market.get("market_id"),
                    "selection_id": sel.get("selection_id"),
                }


def count_open_odds(events: list[dict[str, Any]]) -> int:
    return sum(1 for _ in iter_open_odds(events, ""))


def count_closed_odds(events: list[dict[str, Any]]) -> int:
    total = 0
    for event in events:
        for market in event.get("markets") or []:
            for sel in market.get("selections") or []:
                if not sel.get("open"):
                    total += 1
    return total


def count_markets(events: list[dict[str, Any]]) -> int:
    return sum(len(event.get("markets") or []) for event in events)
