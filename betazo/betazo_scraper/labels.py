from __future__ import annotations

import re
import unicodedata
from typing import Any


def norm_text(value: str | None) -> str:
    text = str(value or "").replace("º", "o").replace("°", "o").replace("ª", "a")
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(text.split())


PERIOD_NAMES_PT: dict[int, str] = {
    0: "Tempo Regulamentar",
    1: "1º Tempo",
    2: "2º Tempo",
    -100: "Para se Classificar",
    -200: "Vencedor",
    -2: "Tempo Extra + Pênaltis",
    -4: "Prorrogação",
    -5: "Pênaltis",
}

CATEGORY_OVERRIDES: dict[int, str] = {
    1: "Resultado (1x2)",
    2: "Dupla Chance",
    3: "Handicap",
    4: "Empate Anula",
    5: "Para se Classificar",
    6: "Handicap Europeu",
    7: "Total de Gols",
    8: "Total de Gols — Mandante",
    9: "Total de Gols — Visitante",
    10: "Par ou Ímpar",
    11: "Ambas Marcam",
    30: "Placar Exato",
    314: "3Way Total",
    383: "Jogadores (Anytime para marcar)",
    302: "Cartões — Total",
}

PT_CATEGORY_LABELS: dict[str, str] = {
    "result": "Resultado (1x2)",
    "double_chance": "Dupla Chance",
    "handicap": "Handicap",
    "draw_no_bet": "Empate Anula",
    "euro_handicap": "Handicap Europeu",
    "over_under": "Total de Gols",
    "team_totals": "Total por Equipe",
    "both_to_score": "Ambas Marcam",
    "odd_even": "Par ou Ímpar",
    "correct_score": "Placar Exato",
    "three_way_total": "3Way Total",
    "bookings": "Cartões",
    "corners": "Escanteios",
    "asian_handicap": "Handicap Asiático",
    "player_props": "Jogadores",
}

CATEGORY_ORDER: tuple[str, ...] = (
    "Resultado (1x2)",
    "Dupla Chance",
    "Handicap",
    "Empate Anula",
    "Para se Classificar",
    "Handicap Europeu",
    "Total de Gols",
    "Total de Gols — Mandante",
    "Total de Gols — Visitante",
    "Par ou Ímpar",
    "Ambas Marcam",
    "Placar Exato",
    "3Way Total",
    "Jogadores (Anytime para marcar)",
    "Cartões — Total",
    "Outros",
)

PERIOD_ORDER: tuple[int, ...] = (0, 1, 2, -100, -2, -4, -5, -200)


def period_name_pt(period: int, fallback: str | None = None) -> str:
    if period in PERIOD_NAMES_PT:
        return PERIOD_NAMES_PT[period]
    if fallback:
        return str(fallback)
    return f"Período {period}"


def category_label(market_id: int | None, market_type: dict[str, Any] | None) -> str:
    if market_id is not None and market_id in CATEGORY_OVERRIDES:
        return CATEGORY_OVERRIDES[market_id]
    if market_type:
        for key in ("derivation_category", "category"):
            value = market_type.get(key)
            if isinstance(value, str) and value in PT_CATEGORY_LABELS:
                return PT_CATEGORY_LABELS[value]
    return "Outros"


def display_label(market_name: str, period: int, period_name: str) -> str:
    if period == 0:
        return market_name
    return f"{market_name} — {period_name}"


def fmt_line(value: Any) -> str | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:g}"


_PAREN_RE = re.compile(r"\(([^)]+)\)")
_3WAY_EXACT_RE = re.compile(r"Exact\(([^)]+)\)", re.IGNORECASE)
_3WAY_OVER_RE = re.compile(r"Over\(([^)]+)\)", re.IGNORECASE)
_3WAY_UNDER_RE = re.compile(r"Under\(([^)]+)\)", re.IGNORECASE)
_HANDICAP_RE = re.compile(r"\(([+-]?[0-9]+(?:[.,][0-9]+)?)\)")


def friendly_selection(
    *,
    market_id: int | None,
    home: str | None,
    away: str | None,
    kind: str | None,
    raw_name: str | None,
    selection: dict[str, Any],
    line_value: Any = None,
) -> str:
    """Traduz o nome cru da selecao (ex.: AH1(-0.5), TO(2.5)) para algo legivel."""
    raw = str(raw_name or "").strip()
    kind = str(kind or "").strip()
    home_s = home or "Casa"
    away_s = away or "Fora"

    player = selection.get("playerName")
    if isinstance(player, str) and player.strip():
        suffix = "não marca" if kind == "bts_no" else "marca"
        return f"{player.strip()} ({suffix})"

    if market_id == 30 or raw.lower().startswith("score ("):
        match = _PAREN_RE.search(raw)
        return match.group(1) if match else raw

    if market_id == 314 or "3-way" in raw.lower():
        match = _3WAY_EXACT_RE.search(raw)
        if match:
            return f"Exatamente {fmt_line(match.group(1))} gols"
        match = _3WAY_OVER_RE.search(raw)
        if match:
            return f"Mais de {fmt_line(match.group(1))} gols"
        match = _3WAY_UNDER_RE.search(raw)
        if match:
            return f"Menos de {fmt_line(match.group(1))} gols"
        return raw

    if market_id == 10 or raw.lower() in ("odd", "even"):
        return {"odd": "Ímpar", "even": "Par"}.get(raw.lower(), raw)

    if market_id == 11 or raw.lower() in ("both to score", "one scoreless"):
        if kind == "bts_no" or raw.lower() == "one scoreless":
            return "Não"
        if kind == "bts_yes" or raw.lower() == "both to score":
            return "Sim"

    if kind == "dc_1x":
        return f"{home_s} ou Empate"
    if kind == "dc_12":
        return f"{home_s} ou {away_s}"
    if kind == "dc_x2":
        return f"Empate ou {away_s}"

    if kind in ("home", "away", "draw"):
        team = home_s if kind == "home" else away_s if kind == "away" else "Empate"
        suffix = ""
        if market_id in (3, 6):
            match = _HANDICAP_RE.search(raw)
            if match:
                suffix = f" ({match.group(1)})"
        return f"{team}{suffix}"

    if kind in ("over", "under"):
        value = selection.get("total")
        if not isinstance(value, (int, float)):
            value = line_value
        value_txt = fmt_line(value)
        if kind == "over":
            base = f"Mais de {value_txt}" if value_txt is not None else "Mais"
        else:
            base = f"Menos de {value_txt}" if value_txt is not None else "Menos"
        if "card" in raw.lower():
            base += " cartões"
        return base

    if kind == "bts_yes":
        return "Sim"
    if kind == "bts_no":
        return "Não"

    return raw
