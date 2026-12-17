from __future__ import annotations

import unicodedata

# Ordem em que os grupos aparecem no menu numerico do catalogo.
MENU_GROUP_ORDER: tuple[str, ...] = (
    "Principal",
    "Gols",
    "1º tempo",
    "2º tempo",
    "Escanteios",
    "Cartões",
    "Mercados Asiáticos",
    "Team Specials",
    "Especiais de Jogadores",
    "Estatísticas",
    "Combo",
    "Extra",
    "Insights",
    "Flash⚡",
    "Criar Aposta",
    "Mercados rápidos",
    "1 minuto",
    "Outros",
)

# Para o catalogo, um mercado que aparece em varios grupos (ex.: Total de gols
# em Principal, Gols, Insights e Criar Aposta) fica no grupo mais especifico.
GROUP_PRIORITY: tuple[str, ...] = (
    "1º tempo",
    "2º tempo",
    "Gols",
    "Escanteios",
    "Cartões",
    "Mercados Asiáticos",
    "Team Specials",
    "Especiais de Jogadores",
    "Estatísticas",
    "Combo",
    "Extra",
    "Flash⚡",
    "Mercados rápidos",
    "1 minuto",
    "Principal",
    "Insights",
    "Criar Aposta",
)


def norm_text(value: str | None) -> str:
    text = str(value or "").replace("º", "o").replace("°", "o").replace("ª", "a")
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(text.split())


def _rank(group: str | None, order: tuple[str, ...]) -> int:
    target = norm_text(group)
    for index, candidate in enumerate(order):
        if norm_text(candidate) == target:
            return index
    return len(order)


def display_group(groups: tuple[str, ...] | list[str] | None) -> str | None:
    """Escolhe o grupo mais representativo de um mercado."""
    if not groups:
        return None
    return min(groups, key=lambda g: (_rank(g, GROUP_PRIORITY), norm_text(g)))


def menu_group_rank(group: str | None) -> int:
    return _rank(group, MENU_GROUP_ORDER)


def menu_group_label(group: str | None) -> str:
    if not group:
        return "Outros"
    target = norm_text(group)
    for candidate in MENU_GROUP_ORDER:
        if norm_text(candidate) == target:
            return candidate
    return group
