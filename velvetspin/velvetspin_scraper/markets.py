from __future__ import annotations

import fnmatch
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .grouping import (
    GROUP_PRIORITY,
    menu_group_label,
    menu_group_rank,
    norm_text,
)


@dataclass(frozen=True)
class MarketPreset:
    id: str
    label: str
    description: str
    type_ids: tuple[int, ...] = ()
    groups: tuple[str, ...] = ()
    exact_names: tuple[str, ...] = ()
    globs: tuple[str, ...] = ()
    exclude_globs: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    match_all: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "_type_set", frozenset(int(x) for x in self.type_ids))
        object.__setattr__(self, "_group_set", frozenset(norm_text(g) for g in self.groups))
        object.__setattr__(self, "_name_set", frozenset(norm_text(n) for n in self.exact_names))
        object.__setattr__(self, "_glob_list", tuple(norm_text(g) for g in self.globs))
        object.__setattr__(self, "_exclude_list", tuple(norm_text(g) for g in self.exclude_globs))

    def matches(self, name_norm: str, type_id: int | None, groups_norm: tuple[str, ...]) -> bool:
        if self.match_all:
            return True
        if any(fnmatch.fnmatchcase(name_norm, pat) for pat in self._exclude_list):
            return False
        if type_id is not None and type_id in self._type_set:
            return True
        if self._group_set and any(g in self._group_set for g in groups_norm):
            return True
        if name_norm in self._name_set:
            return True
        return any(fnmatch.fnmatchcase(name_norm, pat) for pat in self._glob_list)


# IDs de tipo (typeId) do provedor (Altenar) observados nos detalhes dos jogos.
PRESETS: tuple[MarketPreset, ...] = (
    MarketPreset(
        id="principais",
        label="Principais",
        description="1X2, Total de gols, Ambas marcam, Handicap, Handicap europeu, Chance dupla e Empate devolve aposta",
        type_ids=(1, 18, 29, 16, 14, 10, 11),
        exact_names=(
            "Vencedor do encontro",
            "Total de gols",
            "Ambas equipes marcam",
            "Handicap",
            "Handicap Europeu 1x2",
            "Chance dupla",
            "Empate devolve aposta",
        ),
    ),
    MarketPreset(
        id="grupo-principal",
        label="Grupo Principal (como no site)",
        description="Todos os mercados do grupo Principal da pagina do jogo",
        groups=("Principal",),
    ),
    MarketPreset(
        id="resultado",
        label="Resultado e handicap",
        description="1X2, dupla chance, empate anula, handicap (asiatico e europeu) e variantes de 1º/2º tempo",
        type_ids=(1, 10, 11, 14, 16, 60, 63, 64, 65, 66, 83, 85, 86, 87, 88),
        exact_names=(
            "Vencedor do encontro",
            "Chance dupla",
            "Empate devolve aposta",
            "Handicap",
            "Handicap Europeu 1x2",
            "1º tempo - 1x2",
            "2º tempo - 1x2",
            "1º tempo - chance dupla",
            "2º tempo - chance dupla",
            "1º tempo - empate devolve aposta",
            "2º tempo - empate devolve aposta",
            "1º tempo - handicap",
            "2º tempo - handicap",
            "1º tempo - handicap 1X2",
            "2º tempo - handicap 1X2",
        ),
    ),
    MarketPreset(
        id="1x2",
        label="Vencedor do encontro (1X2)",
        description="Vencedor do encontro (tempo normal) + 1x2 do 1º e do 2º tempo",
        type_ids=(1, 60, 83),
        exact_names=("Vencedor do encontro", "1º tempo - 1x2", "2º tempo - 1x2"),
        aliases=("vencedor", "resultado-final"),
    ),
    MarketPreset(
        id="dupla-chance",
        label="Dupla chance",
        description="Chance dupla (tempo normal, 1º e 2º tempo)",
        type_ids=(10, 63, 85),
        exact_names=("Chance dupla", "1º tempo - chance dupla", "2º tempo - chance dupla"),
        aliases=("double-chance",),
    ),
    MarketPreset(
        id="empate-anula",
        label="Empate devolve aposta",
        description="Empate anula aposta / draw no bet (tempo normal, 1º e 2º tempo)",
        type_ids=(11, 64, 86),
        exact_names=(
            "Empate devolve aposta",
            "1º tempo - empate devolve aposta",
            "2º tempo - empate devolve aposta",
        ),
        aliases=("empate-anula-aposta", "dnb"),
    ),
    MarketPreset(
        id="handicap",
        label="Handicap / Spread",
        description="Handicap asiatico e europeu de gols (tempo normal, 1º/2º tempo)",
        type_ids=(16, 14, 66, 65, 88, 87),
        exact_names=(
            "Handicap",
            "Handicap Europeu 1x2",
            "1º tempo - handicap",
            "1º tempo - handicap 1X2",
            "2º tempo - handicap",
            "2º tempo - handicap 1X2",
        ),
        aliases=("spread", "handicap-asiatico"),
    ),
    MarketPreset(
        id="total-gols",
        label="Total de gols",
        description="Mais/menos gols: jogo, por equipe, 1º/2º tempo, gols exatos, multi-gols e ambos os tempos",
        type_ids=(18, 19, 20, 68, 69, 70, 90, 91, 92, 21, 23, 24, 548, 549, 550, 58, 59, 553, 71, 73, 93),
        globs=(
            "*total de gols*",
            "*gols exatos*",
            "*no exato de gols*",
            "*multi-gols*",
            "*ambos os tempos mais de*",
            "*ambos os tempos menos de*",
            "alcance de gols",
        ),
        aliases=("gols", "over-under", "mais-menos-gols"),
    ),
    MarketPreset(
        id="ambas-marcam",
        label="Ambas equipes marcam (BTTS)",
        description="Ambas equipes marcam (tempo normal, 1º e 2º tempo e variantes)",
        type_ids=(29, 75, 95),
        exact_names=(
            "Ambas equipes marcam",
            "1º tempo - ambas equipes marcam",
            "2º tempo - ambas equipes marcam",
        ),
        globs=("ambas as equipes para marcar*",),
        aliases=("btts", "ambas-equipes-marcam"),
    ),
    MarketPreset(
        id="escanteios",
        label="Escanteios",
        description="Todos os mercados de escanteios (total, handicap, por equipe, 1º/2º tempo, primeiro/ultimo)",
        groups=("Escanteios",),
        globs=("*escanteio*",),
        aliases=("corners",),
    ),
    MarketPreset(
        id="cartoes",
        label="Cartoes",
        description="Todos os mercados de cartoes (total, handicap, 1x2, por equipe, 1º tempo, exatos)",
        groups=("Cartões",),
        type_ids=(136, 139, 140, 141, 142, 152, 155, 3279, 3282, 3288, 3289, 18233),
        globs=(
            "*total de cartoes*",
            "*total cartoes*",
            "cartoes 1x2",
            "*cartoes exatos*",
            "handicap cartoes",
            "*cartoes impar/par*",
        ),
        aliases=("cards",),
    ),
    MarketPreset(
        id="jogadores",
        label="Jogadores",
        description="Mercados de jogador: marcador, 2+ gols, chutes, assistencias, cartao, faltas etc.",
        groups=("Especiais de Jogadores",),
        type_ids=(
            21001, 20999, 15735, 15734, 15736, 31125, 31155, 17950, 31200, 31199, 21162, 17752,
            17754, 21164, 17863, 17885, 17954, 17955, 31452, 31451, 17866, 17869, 17872, 17875,
        ),
        globs=("*jogador*",),
        aliases=("players",),
    ),
    MarketPreset(
        id="estatisticas",
        label="Estatisticas do jogo",
        description="Faltas, impedimentos, chutes, chutes a gol e 1x2 dessas estatisticas",
        groups=("Estatísticas",),
        type_ids=(15726, 15727, 15728, 15729, 15730, 15731, 15737, 15738, 15739, 15740, 15741, 15742, 15744),
        globs=(
            "total de faltas*",
            "*total de faltas*",
            "1x2 faltas",
            "total de impedimentos*",
            "*total de impedimentos*",
            "totais chutes*",
            "total (mais/menos) chutes*",
            "1x2 chutes*",
            "1x2 totais chutes",
        ),
        aliases=("stats",),
    ),
    MarketPreset(
        id="primeiro-tempo",
        label="1º tempo",
        description="Todos os mercados de 1º tempo (grupo 1° tempo e nomes com '1º tempo')",
        groups=("1º tempo",),
        globs=("*1o tempo*",),
        aliases=("1t", "1h", "first-half"),
    ),
    MarketPreset(
        id="segundo-tempo",
        label="2º tempo",
        description="Todos os mercados de 2º tempo (grupo 2° tempo e nomes com '2º tempo')",
        groups=("2º tempo",),
        globs=("*2o tempo*",),
        aliases=("2t", "2h", "second-half"),
    ),
    MarketPreset(
        id="team-specials",
        label="Team Specials",
        description="Mercados por equipe: total de gols, escanteios, cartoes, chutes, vencedor a zero etc.",
        groups=("Team Specials",),
        aliases=("equipes",),
    ),
    MarketPreset(
        id="asiaticos",
        label="Mercados Asiaticos",
        description="Grupo Mercados Asiáticos (handicap asiatico, handicap europeu, 1º/2º tempo)",
        groups=("Mercados Asiáticos",),
        aliases=("asiatico",),
    ),
    MarketPreset(
        id="combo",
        label="Combo",
        description="Mercados combinados (1x2 e total, 1x2 e ambas marcam, intervalo/final, etc.)",
        groups=("Combo",),
        aliases=("combos",),
    ),
    MarketPreset(
        id="extra",
        label="Extra",
        description="Grupo Extra (alcance de gols, primeiro tipo de gol, penalti, gol contra, multiresultados, etc.)",
        groups=("Extra",),
        aliases=("extras",),
    ),
    MarketPreset(
        id="insights",
        label="Insights",
        description="Grupo Insights (destaques estatisticos do jogo)",
        groups=("Insights",),
    ),
    MarketPreset(
        id="flash",
        label="Flash",
        description="Grupo Flash (mercados rapidos de curiosidades da partida)",
        groups=("Flash⚡", "Flash"),
        globs=("flash*",),
    ),
    MarketPreset(
        id="criar-aposta",
        label="Criar Aposta",
        description="Grupo Criar Aposta (mercados disponiveis para o Bet Builder)",
        groups=("Criar Aposta",),
        aliases=("betbuilder", "bet-builder"),
    ),
    MarketPreset(
        id="placar",
        label="Placar exato e faixas de gols",
        description="Resultado correto/exato, gols exatos, multi-gols, alcance de gols, intervalo/final e total exato",
        type_ids=(45, 81, 98, 47, 21, 25, 548, 549, 550, 553, 551),
        globs=(
            "*resultado correto*",
            "*resultado exato*",
            "*golos exatos*",
            "*gols exatos*",
            "*alcance de gols*",
            "*multi-gols*",
            "intervalo/final*",
        ),
        aliases=("correct-score", "cs"),
    ),
    MarketPreset(
        id="todos",
        label="Todos os mercados",
        description="Sem filtro: extrai todas as odds abertas de todos os mercados",
        aliases=("all", "todas", "*"),
        match_all=True,
    ),
)

_BY_KEY: dict[str, MarketPreset] = {}
for _preset in PRESETS:
    _BY_KEY[norm_text(_preset.id)] = _preset
    for _alias in _preset.aliases:
        _BY_KEY[norm_text(_alias)] = _preset

_TYPE_TOKEN_RE = re.compile(r"^(?:tipo|type|typeid|tid)[:\s]+(\d+)$")


class MarketSelectionError(ValueError):
    pass


def find_preset(token: str) -> MarketPreset | None:
    return _BY_KEY.get(norm_text(token))


def _is_glob(token: str) -> bool:
    return any(ch in token for ch in "*?[")


def unknown_selector_error(token: str) -> MarketSelectionError:
    ids = ", ".join(preset.id for preset in PRESETS)
    return MarketSelectionError(
        f"Seletor de mercado desconhecido: {token!r}. "
        f"Use um preset ({ids}), um glob (ex.: \"*escanteio*\"), "
        "um rotulo do catalogo ou tipo:<typeId>. "
        "Use --list-markets para ver tudo."
    )


# ---------------------------------------------------------------------------
# Catalogo de tipos de mercado (menu numerico)
# ---------------------------------------------------------------------------

CATALOG_FILE = Path(__file__).with_name("data") / "market_catalog.json"
LEARNED_CATALOG_FILE = "market_catalog.json"


@dataclass(frozen=True)
class CatalogEntry:
    type_id: int
    label: str
    group: str | None = None


def _entry_from_obj(obj) -> CatalogEntry | None:
    if not isinstance(obj, dict):
        return None
    try:
        type_id = int(obj.get("type_id"))
    except (TypeError, ValueError):
        return None
    label = obj.get("label")
    group = obj.get("group")
    if not isinstance(label, str) or not label.strip():
        return None
    return CatalogEntry(type_id, label.strip(), group if isinstance(group, str) and group else None)


def _read_catalog(path: Path) -> list[CatalogEntry]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    items = data.get("markets") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return []
    entries: list[CatalogEntry] = []
    for obj in items:
        entry = _entry_from_obj(obj)
        if entry is not None:
            entries.append(entry)
    return entries


def _catalog_sort_key(entry: CatalogEntry):
    return (menu_group_rank(entry.group), norm_text(entry.label), entry.type_id)


def load_market_catalog(profile_dir: Path | None = None) -> list[CatalogEntry]:
    """Catalogo embutido + tipos novos aprendidos em execucoes anteriores."""
    merged: dict[int, CatalogEntry] = {}
    for entry in _read_catalog(CATALOG_FILE):
        merged.setdefault(entry.type_id, entry)
    if profile_dir is not None:
        for entry in _read_catalog(Path(profile_dir) / LEARNED_CATALOG_FILE):
            merged.setdefault(entry.type_id, entry)
    return sorted(merged.values(), key=_catalog_sort_key)


def canonical_market_name(name: str, home: str | None, away: str | None) -> str:
    """Troca os nomes dos times por Casa/Fora para gerar um rotulo estavel por tipo."""
    result = name
    teams = [(t, token) for t, token in ((home, "Casa"), (away, "Fora")) if isinstance(t, str) and len(t.strip()) >= 2]
    teams.sort(key=lambda pair: len(pair[0]), reverse=True)
    for team, token in teams:
        pattern = r"(?<!\w)" + re.escape(team.strip()) + r"(?!\w)"
        result = re.sub(pattern, token, result, flags=re.IGNORECASE)
    return " ".join(result.split())


def derive_label(labels: Counter[str]) -> str:
    """Escolhe um rotulo representativo para um typeId com base nos nomes vistos."""
    distinct = [label for label, _ in labels.most_common() if label]
    if not distinct:
        return ""
    if len(distinct) == 1:
        return distinct[0]
    prefix = distinct[0]
    for label in distinct[1:]:
        limit = min(len(prefix), len(label))
        index = 0
        while index < limit and prefix[index] == label[index]:
            index += 1
        prefix = prefix[:index]
        if not prefix:
            break
    cleaned = prefix.rstrip(" -–—,:;/•")
    cleaned = cleaned.rstrip(" 0123456789,.")
    cleaned = cleaned.rstrip(" -–—,:;/.")
    if len(cleaned) >= 8:
        return cleaned + " …"
    return min(labels.items(), key=lambda kv: (-kv[1], len(kv[0]), norm_text(kv[0])))[0]


def _derive_group(groups: Counter[str]) -> str | None:
    candidates = [(group, count) for group, count in groups.items() if group]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda pair: (
            -pair[1],
            GROUP_PRIORITY.index(pair[0]) if pair[0] in GROUP_PRIORITY else len(GROUP_PRIORITY),
            norm_text(pair[0]),
        ),
    )[0]


def save_learned_catalog(profile_dir: Path, events: list[dict]) -> int:
    """Aprende typeIds/rotulos/grupos vistos nos eventos com detalhe completo.

    Retorna a quantidade de typeIds novos (que ainda nao estavam no catalogo embutido).
    """
    full_events = [e for e in events if e.get("detail") == "full"]
    if not full_events:
        return 0

    labels_by_type: dict[int, Counter[str]] = {}
    groups_by_type: dict[int, Counter[str]] = {}
    for event in full_events:
        home = event.get("home")
        away = event.get("away")
        for market in event.get("markets") or []:
            type_id = market.get("type_id")
            name = market.get("market")
            if type_id is None or not isinstance(name, str) or not name.strip():
                continue
            type_id = int(type_id)
            label = canonical_market_name(name, home, away)
            labels_by_type.setdefault(type_id, Counter())[label] += 1
            group = market.get("group") or "Outros"
            groups_by_type.setdefault(type_id, Counter())[group] += 1

    bundled_ids = {entry.type_id for entry in _read_catalog(CATALOG_FILE)}
    path = Path(profile_dir) / LEARNED_CATALOG_FILE
    existing = {entry.type_id: entry for entry in _read_catalog(path)}
    previous_ids = set(existing)

    added = 0
    for type_id, counter in labels_by_type.items():
        label = derive_label(counter)
        group = _derive_group(groups_by_type.get(type_id, Counter()))
        if not label:
            continue
        kept_group = group if group else (existing[type_id].group if type_id in existing else None)
        existing[type_id] = CatalogEntry(type_id, label, kept_group)
        if type_id not in bundled_ids and type_id not in previous_ids:
            added += 1

    if labels_by_type:
        try:
            profile = Path(profile_dir)
            profile.mkdir(parents=True, exist_ok=True)
            payload = {
                "markets": [
                    {"type_id": entry.type_id, "label": entry.label, "group": entry.group}
                    for entry in sorted(existing.values(), key=_catalog_sort_key)
                ]
            }
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass
    return added


def format_numbered_menu(entries: list[CatalogEntry]) -> str:
    lines = [
        f"==================== MERCADOS VELVETSPIN DISPONIVEIS ({len(entries)}) ====================",
        "Digite os numeros dos mercados que quer extrair (ex.: 1,5,7-12)",
        "Enter = principais | t = todos | g = escolher por grupos/presets | q = sair",
    ]
    if not entries:
        lines.append("")
        lines.append("(catalogo vazio; use 'g' para escolher por grupos ou 't' para todos)")
        return "\n".join(lines)
    label_counts = Counter((menu_group_rank(e.group), norm_text(e.label)) for e in entries)
    current_group: str | None = None
    for index, entry in enumerate(entries, start=1):
        group_label = menu_group_label(entry.group)
        if group_label != current_group:
            current_group = group_label
            lines.append("")
            lines.append(f"-- {group_label} --")
        label = entry.label
        if label_counts[(menu_group_rank(entry.group), norm_text(entry.label))] > 1:
            label = f"{label} [tipo {entry.type_id}]"
        lines.append(f"{index:>4}) {label}")
    lines.append("")
    lines.append("=" * 68)
    return "\n".join(lines)


@dataclass(frozen=True)
class MenuDecision:
    action: str  # select | groups | quit | invalid
    selectors: tuple[str, ...] = ()
    error: str | None = None


def _expand_number_token(token: str, max_number: int) -> list[int] | None:
    if "-" in token:
        parts = token.split("-")
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            return None
        start, end = int(parts[0]), int(parts[1])
        if start > end:
            start, end = end, start
        if start < 1 or end > max_number:
            return None
        return list(range(start, end + 1))
    if not token.isdigit():
        return None
    number = int(token)
    if 1 <= number <= max_number:
        return [number]
    return None


def parse_numbered_menu_choice(text: str, entries: list[CatalogEntry]) -> MenuDecision:
    raw = (text or "").strip().lower()
    if not raw:
        return MenuDecision("select", ("principais",))
    if raw in ("q", "quit", "sair"):
        return MenuDecision("quit")
    if raw in ("t", "0", "todos", "all", "todas", "*"):
        return MenuDecision("select", ("todos",))
    if raw in ("g", "grupo", "grupos", "preset", "presets"):
        return MenuDecision("groups")

    max_number = len(entries)
    tokens = [token for token in re.split(r"[,;\s]+", raw) if token]
    chosen: list[str] = []
    invalid: list[str] = []
    for token in tokens:
        if token.isdigit() or "-" in token:
            numbers = _expand_number_token(token, max_number)
            if numbers is None:
                invalid.append(token)
                continue
            for number in numbers:
                selector = f"tipo:{entries[number - 1].type_id}"
                if selector not in chosen:
                    chosen.append(selector)
            continue
        preset = find_preset(token)
        if preset is not None:
            if preset.id not in chosen:
                chosen.append(preset.id)
        else:
            invalid.append(token)
    if invalid:
        return MenuDecision(
            "invalid",
            error=(
                f"Opcao invalida: {', '.join(invalid)}. Use numeros de 1 a {max_number}, "
                "intervalos (ex.: 5-10), 't' (todos), 'g' (grupos) ou 'q' (sair)."
            ),
        )
    if not chosen:
        return MenuDecision("select", ("principais",))
    return MenuDecision("select", tuple(chosen))


# ---------------------------------------------------------------------------
# Filtro de mercados
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MarketFilter:
    presets: tuple[MarketPreset, ...] = ()
    type_ids: frozenset[int] = frozenset()
    globs: tuple[str, ...] = ()
    names: frozenset[str] = frozenset()
    selectors: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "_norm_globs", tuple(norm_text(g) for g in self.globs))

    @classmethod
    def all(cls) -> "MarketFilter":
        return cls(presets=(find_preset("todos"),), selectors=("todos",))

    @classmethod
    def from_selectors(
        cls,
        selectors: list[str] | tuple[str, ...],
        catalog: list[CatalogEntry] | None = None,
    ) -> "MarketFilter":
        cleaned: list[str] = []
        for raw in selectors:
            for part in str(raw).split(","):
                token = part.strip()
                if token:
                    cleaned.append(token)
        if not cleaned:
            raise MarketSelectionError("Nenhum mercado foi selecionado.")

        label_to_types: dict[str, list[int]] = {}
        if catalog:
            for entry in catalog:
                label_to_types.setdefault(norm_text(entry.label), []).append(entry.type_id)

        presets: list[MarketPreset] = []
        type_ids: set[int] = set()
        globs: list[str] = []
        names: set[str] = set()
        for token in cleaned:
            match_type = _TYPE_TOKEN_RE.match(token.strip().lower())
            if match_type:
                type_ids.add(int(match_type.group(1)))
                continue
            preset = find_preset(token)
            if preset is not None:
                if preset not in presets:
                    presets.append(preset)
                continue
            if _is_glob(token):
                if token not in globs:
                    globs.append(token)
                continue
            key = norm_text(token)
            if not key:
                raise MarketSelectionError(f"Seletor de mercado invalido: {token!r}")
            if key in label_to_types:
                type_ids.update(label_to_types[key])
                continue
            if catalog is None:
                names.add(key)
                continue
            raise unknown_selector_error(token)
        return cls(
            presets=tuple(presets),
            type_ids=frozenset(type_ids),
            globs=tuple(globs),
            names=frozenset(names),
            selectors=tuple(cleaned),
        )

    def matches(self, name: str | None, type_id: int | None = None, groups: list[str] | tuple[str, ...] | None = None) -> bool:
        name_norm = norm_text(name)
        try:
            tid = int(type_id) if type_id is not None else None
        except (TypeError, ValueError):
            tid = None
        groups_norm = tuple(norm_text(g) for g in (groups or ()))
        if tid is not None and tid in self.type_ids:
            return True
        if any(preset.matches(name_norm, tid, groups_norm) for preset in self.presets):
            return True
        if name_norm in self.names:
            return True
        return any(fnmatch.fnmatchcase(name_norm, pat) for pat in self._norm_globs)

    def describe(self) -> list[str]:
        return list(self.selectors)


def filter_events(events: list[dict], market_filter: MarketFilter) -> tuple[list[dict], int]:
    """Filtra mercados de cada evento; descarta eventos sem nenhum mercado selecionado."""
    kept: list[dict] = []
    dropped = 0
    for event in events:
        markets = [
            market
            for market in event.get("markets") or []
            if market_filter.matches(market.get("market"), market.get("type_id"), market.get("groups"))
        ]
        if not markets:
            dropped += 1
            continue
        filtered = dict(event)
        filtered["markets"] = markets
        kept.append(filtered)
    return kept, dropped


# ---------------------------------------------------------------------------
# Presets (submenu de grupos)
# ---------------------------------------------------------------------------

MENU_HEADER = "Grupos/presets disponiveis:"


def format_menu() -> str:
    lines = [MENU_HEADER]
    for index, preset in enumerate(PRESETS, start=1):
        lines.append(f"  {index:>2}) {preset.label} — {preset.description}")
    lines.append("   0) Todos os mercados")
    lines.append("   d) catalogo numerado (nomes exatos)")
    lines.append("  Enter = Principais | q = sair")
    lines.append("  Dica: o id do preset vale em todos os sites (ex.: escanteios)")
    return "\n".join(lines)


def parse_menu_choice(text: str) -> tuple[list[str] | None, str | None]:
    raw = (text or "").strip().lower()
    if not raw:
        return ["principais"], None
    if raw in ("0", "t", "todos", "all"):
        return ["todos"], None
    tokens = [tok for tok in re.split(r"[,;\s]+", raw) if tok]
    chosen: list[str] = []
    invalid: list[str] = []
    for token in tokens:
        if token.isdigit():
            number = int(token)
            if 1 <= number <= len(PRESETS):
                preset_id = PRESETS[number - 1].id
                if preset_id not in chosen:
                    chosen.append(preset_id)
            else:
                invalid.append(token)
            continue
        preset = find_preset(token)
        if preset is not None:
            if preset.id not in chosen:
                chosen.append(preset.id)
        else:
            invalid.append(token)
    if invalid:
        return None, (
            f"Opcao invalida: {', '.join(invalid)}. "
            f"Use numeros de 1 a {len(PRESETS)}, 't' para todos ou Enter para principais."
        )
    if not chosen:
        return ["principais"], None
    return chosen, None


def format_preset_table() -> str:
    lines = ["Presets de mercado (use o id em --markets ou escolha no menu interativo):"]
    for preset in PRESETS:
        lines.append(f"  {preset.id:<16} {preset.label}")
        lines.append(f"  {'':<16} {preset.description}")
    lines.append("")
    lines.append("Tambem e possivel passar nomes de mercado, rotulos do catalogo, typeIds (tipo:18)")
    lines.append("ou globs (ex.: --markets \"*escanteio*\" --markets \"total de gols\").")
    lines.append("No menu interativo (sem --markets) os mercados aparecem numerados (1..N).")
    return "\n".join(lines)
