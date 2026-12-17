from __future__ import annotations

import fnmatch
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .labels import CATEGORY_ORDER, PERIOD_ORDER, norm_text


@dataclass(frozen=True)
class MarketPreset:
    id: str
    label: str
    description: str
    market_ids: tuple[int, ...] = ()
    periods: tuple[int, ...] = ()
    exact_names: tuple[str, ...] = ()
    globs: tuple[str, ...] = ()
    exclude_globs: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    match_all: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "_id_set", frozenset(int(x) for x in self.market_ids))
        object.__setattr__(self, "_period_set", frozenset(int(x) for x in self.periods))
        object.__setattr__(self, "_name_set", frozenset(norm_text(n) for n in self.exact_names))
        object.__setattr__(self, "_glob_list", tuple(norm_text(g) for g in self.globs))
        object.__setattr__(self, "_exclude_list", tuple(norm_text(g) for g in self.exclude_globs))

    def matches(self, mid: int | None, period: int | None, names_norm: tuple[str, ...]) -> bool:
        if self.match_all:
            return True
        if any(fnmatch.fnmatchcase(name, pat) for name in names_norm for pat in self._exclude_list):
            return False
        if self._period_set and (period is None or period not in self._period_set):
            return False
        if self._id_set and mid is not None and mid in self._id_set:
            return True
        if self._name_set and any(name in self._name_set for name in names_norm):
            return True
        if self._glob_list and any(fnmatch.fnmatchcase(name, pat) for name in names_norm for pat in self._glob_list):
            return True
        if self._period_set and not self._id_set and not self._name_set and not self._glob_list:
            return True
        return False


PRESETS: tuple[MarketPreset, ...] = (
    MarketPreset(
        id="principais",
        label="Principais",
        description="Tempo regulamentar: Resultado Final, Dupla Chance, Empate Anula, Handicap, Handicap Europeu, Total de Gols e Ambas Marcam",
        market_ids=(1, 2, 3, 4, 6, 7, 11),
        periods=(0,),
    ),
    MarketPreset(
        id="resultado",
        label="Resultado e handicap",
        description="Resultado Final, Dupla Chance, Empate Anula, Handicap, Handicap Europeu e Para se Classificar (todos os periodos)",
        market_ids=(1, 2, 3, 4, 5, 6),
    ),
    MarketPreset(
        id="1x2",
        label="Resultado Final (1X2)",
        description="Resultado Final (tempo regulamentar, 1º e 2º tempo)",
        market_ids=(1,),
        aliases=("vencedor", "resultado-final"),
    ),
    MarketPreset(
        id="dupla-chance",
        label="Dupla Chance",
        description="Dupla Chance (tempo regulamentar, 1º e 2º tempo)",
        market_ids=(2,),
        aliases=("double-chance",),
    ),
    MarketPreset(
        id="empate-anula",
        label="Empate Anula",
        description="Empate Anula / Draw no bet (tempo regulamentar, 1º e 2º tempo)",
        market_ids=(4,),
        aliases=("dnb", "draw-no-bet"),
    ),
    MarketPreset(
        id="handicap",
        label="Handicap / Spread",
        description="Handicap asiatico e Handicap Europeu (todos os periodos disponiveis)",
        market_ids=(3, 6),
        aliases=("spread", "handicap-europeu"),
    ),
    MarketPreset(
        id="total-gols",
        label="Total de Gols",
        description="Total de Gols, Total mandante, Total visitante e 3Way Total (todos os periodos disponiveis)",
        market_ids=(7, 8, 9, 314),
        aliases=("gols", "over-under", "mais-menos-gols"),
    ),
    MarketPreset(
        id="ambas-marcam",
        label="Ambas Marcam (BTTS)",
        description="Ambas Marcam / Both to score (tempo regulamentar, 1º e 2º tempo)",
        market_ids=(11,),
        aliases=("btts",),
    ),
    MarketPreset(
        id="escanteios",
        label="Escanteios",
        description=(
            "Total, handicap, por equipe, exatos, primeiro/ultimo e 1x2 de escanteios "
            "(a lista pre-jogo so expoe estes mercados em poucos jogos)"
        ),
        market_ids=(
            21, 22, 23, 24, 25, 26, 27, 88, 89, 317, 318, 319, 320, 321, 322,
            323, 324, 325, 379, 486, 487, 498, 499,
        ),
        globs=("*escanteio*",),
        aliases=("corners",),
    ),
    MarketPreset(
        id="par-impar",
        label="Par ou Impar",
        description="Par ou Impar (tempo regulamentar, 1º e 2º tempo)",
        market_ids=(10,),
        aliases=("odd-even",),
    ),
    MarketPreset(
        id="placar",
        label="Placar Exato",
        description="Placar Exato / Correct Score (tempo regulamentar, 1º e 2º tempo)",
        market_ids=(30,),
        aliases=("correct-score", "cs"),
    ),
    MarketPreset(
        id="jogadores",
        label="Jogadores (Anytime para marcar)",
        description="Anytime para marcar / Player to Score",
        market_ids=(383,),
        aliases=("players", "marcadores"),
    ),
    MarketPreset(
        id="cartoes",
        label="Cartoes",
        description="Cartoes - Total (Cards. Total)",
        market_ids=(302,),
        aliases=("cards",),
    ),
    MarketPreset(
        id="para-classificar",
        label="Para se Classificar",
        description="Vencedor - Para se Classificar (Moneyline, periodo -100)",
        market_ids=(5,),
        periods=(-100,),
        aliases=("to-qualify", "moneyline"),
    ),
    MarketPreset(
        id="tempo-regulamentar",
        label="Tempo Regulamentar (todos os mercados)",
        description="Todos os mercados do periodo 0 (tempo regulamentar)",
        periods=(0,),
        aliases=("regular-time", "tempo-normal"),
    ),
    MarketPreset(
        id="primeiro-tempo",
        label="1º Tempo (todos os mercados)",
        description="Todos os mercados do periodo 1 (1º tempo)",
        periods=(1,),
        aliases=("1t", "1h", "first-half"),
    ),
    MarketPreset(
        id="segundo-tempo",
        label="2º Tempo (todos os mercados)",
        description="Todos os mercados do periodo 2 (2º tempo)",
        periods=(2,),
        aliases=("2t", "2h", "second-half"),
    ),
    MarketPreset(
        id="todos",
        label="Todos os mercados",
        description="Sem filtro: extrai todas as odds abertas de todos os mercados e periodos",
        aliases=("all", "todas", "*"),
        match_all=True,
    ),
)

_BY_KEY: dict[str, MarketPreset] = {}
for _preset in PRESETS:
    _BY_KEY[norm_text(_preset.id)] = _preset
    for _alias in _preset.aliases:
        _BY_KEY[norm_text(_alias)] = _preset

_MID_TOKEN_RE = re.compile(r"^(?:mid|market|tipo|type|typeid)[:\s]+(\d+)(?:[:\s]+(-?\d+))?$")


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
        "um rotulo do catalogo ou mid:<market_id>. "
        "Use --list-markets para ver tudo."
    )


# ---------------------------------------------------------------------------
# Catalogo de mercados (market_id x periodo)
# ---------------------------------------------------------------------------

CATALOG_FILE = Path(__file__).with_name("data") / "market_catalog.json"
LEARNED_CATALOG_FILE = "market_catalog.json"


@dataclass(frozen=True)
class CatalogEntry:
    market_id: int
    period: int
    label: str
    market: str | None = None
    raw: str | None = None
    category: str | None = None


def _entry_from_obj(obj) -> CatalogEntry | None:
    if not isinstance(obj, dict):
        return None
    try:
        market_id = int(obj.get("market_id"))
        period = int(obj.get("period"))
    except (TypeError, ValueError):
        return None
    label = obj.get("label")
    if not isinstance(label, str) or not label.strip():
        return None
    market = obj.get("market") if isinstance(obj.get("market"), str) else None
    raw = obj.get("raw") if isinstance(obj.get("raw"), str) else None
    category = obj.get("category") if isinstance(obj.get("category"), str) else None
    return CatalogEntry(market_id, period, label.strip(), market, raw, category)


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


def _category_rank(category: str | None) -> int:
    target = norm_text(category)
    for index, candidate in enumerate(CATEGORY_ORDER):
        if norm_text(candidate) == target:
            return index
    return len(CATEGORY_ORDER)


def _period_rank(period: int) -> int:
    try:
        return PERIOD_ORDER.index(period)
    except ValueError:
        return len(PERIOD_ORDER)


def _catalog_sort_key(entry: CatalogEntry):
    return (_category_rank(entry.category), _period_rank(entry.period), norm_text(entry.label), entry.market_id)


def load_market_catalog(profile_dir: Path | None = None) -> list[CatalogEntry]:
    merged: dict[tuple[int, int], CatalogEntry] = {}
    for entry in _read_catalog(CATALOG_FILE):
        merged.setdefault((entry.market_id, entry.period), entry)
    if profile_dir is not None:
        for entry in _read_catalog(Path(profile_dir) / LEARNED_CATALOG_FILE):
            merged.setdefault((entry.market_id, entry.period), entry)
    return sorted(merged.values(), key=_catalog_sort_key)


def save_learned_catalog(profile_dir: Path, events: list[dict]) -> int:
    observed: dict[tuple[int, int], CatalogEntry] = {}
    for event in events:
        if event.get("detail") != "full":
            continue
        for market in event.get("markets") or []:
            try:
                market_id = int(market.get("market_id"))
                period = int(market.get("period"))
            except (TypeError, ValueError):
                continue
            label = market.get("label") or market.get("market")
            if not isinstance(label, str) or not label.strip():
                continue
            observed[(market_id, period)] = CatalogEntry(
                market_id,
                period,
                label.strip(),
                market.get("market"),
                market.get("market_raw"),
                market.get("market_category"),
            )
    if not observed:
        return 0

    bundled_keys = {(entry.market_id, entry.period) for entry in _read_catalog(CATALOG_FILE)}
    path = Path(profile_dir) / LEARNED_CATALOG_FILE
    existing = {(entry.market_id, entry.period): entry for entry in _read_catalog(path)}
    previous_keys = set(existing)
    added = 0
    for key, entry in observed.items():
        if key not in existing and key not in bundled_keys:
            added += 1
        existing[key] = entry

    try:
        profile = Path(profile_dir)
        profile.mkdir(parents=True, exist_ok=True)
        payload = {
            "markets": [
                {
                    "market_id": entry.market_id,
                    "period": entry.period,
                    "label": entry.label,
                    "market": entry.market,
                    "raw": entry.raw,
                    "category": entry.category,
                }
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
        f"==================== MERCADOS BETAZO DISPONIVEIS ({len(entries)}) ====================",
        "Digite os numeros dos mercados que quer extrair (ex.: 1,5,7-12)",
        "Enter = principais | t = todos | g = escolher por grupos/presets | q = sair",
    ]
    if not entries:
        lines.append("")
        lines.append("(catalogo vazio; use 'g' para escolher por grupos ou 't' para todos)")
        return "\n".join(lines)
    label_counts = Counter((_category_rank(e.category), norm_text(e.label)) for e in entries)
    current_category: str | None = None
    for index, entry in enumerate(entries, start=1):
        category = entry.category or "Outros"
        if category != current_category:
            current_category = category
            lines.append("")
            lines.append(f"-- {category} --")
        label = entry.label
        if label_counts[(_category_rank(entry.category), norm_text(entry.label))] > 1:
            label = f"{label} [mid {entry.market_id}, per {entry.period}]"
        lines.append(f"{index:>4}) {label}")
    lines.append("")
    lines.append("=" * 70)
    return "\n".join(lines)


@dataclass(frozen=True)
class MenuDecision:
    action: str  # select | groups | quit | invalid
    selectors: tuple[str, ...] = ()
    error: str | None = None


def _expand_number_token(token: str, max_number: int) -> list[int] | None:
    if "-" in token and not token.startswith("-"):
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
        if token.isdigit() or ("-" in token and not token.startswith("-")):
            numbers = _expand_number_token(token, max_number)
            if numbers is None:
                invalid.append(token)
                continue
            for number in numbers:
                entry = entries[number - 1]
                selector = f"mid:{entry.market_id}:{entry.period}"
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
    pairs: frozenset[tuple[int, int]] = frozenset()
    market_ids: frozenset[int] = frozenset()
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

        label_to_pairs: dict[str, set[tuple[int, int]]] = {}
        name_to_mids: dict[str, set[int]] = {}
        if catalog:
            for entry in catalog:
                label_to_pairs.setdefault(norm_text(entry.label), set()).add((entry.market_id, entry.period))
                if entry.market:
                    name_to_mids.setdefault(norm_text(entry.market), set()).add(entry.market_id)
                if entry.raw:
                    name_to_mids.setdefault(norm_text(entry.raw), set()).add(entry.market_id)

        presets: list[MarketPreset] = []
        pairs: set[tuple[int, int]] = set()
        market_ids: set[int] = set()
        globs: list[str] = []
        names: set[str] = set()
        for token in cleaned:
            match = _MID_TOKEN_RE.match(token.strip().lower())
            if match:
                mid = int(match.group(1))
                if match.group(2) is not None:
                    pairs.add((mid, int(match.group(2))))
                else:
                    market_ids.add(mid)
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
            if key in label_to_pairs:
                pairs.update(label_to_pairs[key])
            elif key in name_to_mids:
                market_ids.update(name_to_mids[key])
            elif catalog is None:
                names.add(key)
            else:
                raise unknown_selector_error(token)
        return cls(
            presets=tuple(presets),
            pairs=frozenset(pairs),
            market_ids=frozenset(market_ids),
            globs=tuple(globs),
            names=frozenset(names),
            selectors=tuple(cleaned),
        )

    def matches(
        self,
        name: str | None,
        raw: str | None,
        label: str | None,
        mid: int | None,
        period: int | None,
    ) -> bool:
        if mid is not None and period is not None and (mid, period) in self.pairs:
            return True
        if mid is not None and mid in self.market_ids:
            return True
        names_norm = tuple(norm_text(value) for value in (name, raw, label) if value)
        if any(preset.matches(mid, period, names_norm) for preset in self.presets):
            return True
        if any(value in self.names for value in names_norm):
            return True
        return any(
            fnmatch.fnmatchcase(value, pattern) for value in names_norm for pattern in self._norm_globs
        )

    def describe(self) -> list[str]:
        return list(self.selectors)


def filter_events(events: list[dict], market_filter: MarketFilter) -> tuple[list[dict], int]:
    kept: list[dict] = []
    dropped = 0
    for event in events:
        markets = []
        for market in event.get("markets") or []:
            try:
                mid = int(market.get("market_id"))
            except (TypeError, ValueError):
                mid = None
            try:
                period = int(market.get("period"))
            except (TypeError, ValueError):
                period = None
            if market_filter.matches(
                market.get("market"),
                market.get("market_raw"),
                market.get("label"),
                mid,
                period,
            ):
                markets.append(market)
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
        lines.append(f"  {preset.id:<20} {preset.label}")
        lines.append(f"  {'':<20} {preset.description}")
    lines.append("")
    lines.append("Tambem e possivel passar nomes/rotulos do catalogo, globs (ex.: \"*1o tempo*\")")
    lines.append("ou 'mid:<marketId>:<period>' (ex.: mid:7:1 = Total de Gols no 1º tempo).")
    lines.append("No menu interativo (sem --markets) os mercados aparecem numerados (1..N).")
    return "\n".join(lines)
