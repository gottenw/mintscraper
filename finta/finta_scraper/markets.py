from __future__ import annotations

import fnmatch
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


def norm_text(value: str | None) -> str:
    text = unicodedata.normalize("NFKD", value or "")
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(text.split())


@dataclass(frozen=True)
class MarketPreset:
    id: str
    label: str
    description: str
    families: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    globs: tuple[str, ...] = ()
    exclude_globs: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    match_all: bool = False

    def matches(self, market_name: str | None, family: str | None = None) -> bool:
        if self.match_all:
            return True
        name = norm_text(market_name)
        if any(fnmatch.fnmatchcase(name, norm_text(pattern)) for pattern in self.exclude_globs):
            return False
        if family:
            fam = norm_text(family)
            if any(fam == norm_text(item) for item in self.families):
                return True
        if name in {norm_text(item) for item in self.names}:
            return True
        return any(fnmatch.fnmatchcase(name, norm_text(pattern)) for pattern in self.globs)


PRESETS: tuple[MarketPreset, ...] = (
    MarketPreset(
        id="principais",
        label="Principais",
        description="1X2, Dupla chance, Empate anula, Handicap (Spread), Total de gols e Ambas marcam (linha principal do jogo)",
        names=("1X2", "Double Chance", "Draw no bet", "Spread", "Total", "Both to score"),
    ),
    MarketPreset(
        id="resultado",
        label="Resultado e handicap",
        description="Mercados de resultado/handicap do tempo normal e variantes (1º/2º tempo, handicap europeu, etc.)",
        families=("resultado",),
        globs=(
            "extra: 1x2*",
            "extra: double chance*",
            "extra: draw no bet*",
            "extra: spread*",
            "extra: euro handicap*",
            "extra: team1 to win*",
            "extra: team2 to win*",
            "extra: win1 and total*",
            "extra: win2 and total*",
            "1st half result",
            "2nd half result",
            "1st half double chance",
            "1st half handicap",
            "2nd half handicap",
            "win either half",
            "win both halves",
            "euro handicap",
            "handicap",
        ),
        exclude_globs=("*fouls*", "*shots*", "*corners*", "*card*", "*offside*", "*&*"),
    ),
    MarketPreset(
        id="dupla-chance",
        label="Dupla chance",
        description="Dupla chance (tempo normal, 1º/2º tempo e extras)",
        globs=("*double chance*",),
        exclude_globs=("*card*", "*offside*"),
    ),
    MarketPreset(
        id="empate-anula",
        label="Empate anula",
        description="Draw no bet / empate anula aposta",
        globs=("*draw no bet*",),
    ),
    MarketPreset(
        id="handicap",
        label="Handicap / Spread",
        description="Handicap asiático e europeu de gols (tempo normal, 1º/2º tempo e extras)",
        names=("Spread",),
        globs=("extra: spread*", "extra: euro handicap*", "1st half handicap", "2nd half handicap", "euro handicap", "*handicap*"),
        exclude_globs=("*fouls*", "*shots*", "*corners*", "*card*", "*offside*"),
    ),
    MarketPreset(
        id="total-gols",
        label="Total de gols",
        description="Mais/menos gols (jogo todo, por equipe, 1º/2º tempo, total exato, 3-way)",
        families=("gols",),
        globs=(
            "extra: total*",
            "extra: 3way total",
            "extra: exact total*",
            "extra: both halves*",
            "1st half total",
            "2nd half total",
            "1st half team goals",
            "2nd half team goals",
        ),
        exclude_globs=("*both to score*",),
    ),
    MarketPreset(
        id="ambas-marcam",
        label="Ambas marcam (BTTS)",
        description="Both to score / ambas as equipes marcam (tempo normal, 1º/2º tempo e extras)",
        globs=("both to score", "extra: both to score*", "1st half both to score", "2nd half both to score", "teams to score"),
        exclude_globs=("*&*",),
    ),
    MarketPreset(
        id="escanteios",
        label="Escanteios",
        description="Total, handicap e por equipe de escanteios",
        families=("escanteios",),
        globs=("*corner*",),
    ),
    MarketPreset(
        id="cartoes",
        label="Cartões",
        description="Mercados de cartões amarelos/vermelhos",
        families=("cartoes",),
        globs=("*card*", "*yellow*"),
    ),
    MarketPreset(
        id="jogadores",
        label="Jogadores",
        description="Marcadores, assistências, chutes, defesas e faltas por jogador",
        families=("jogador",),
        globs=("*player*", "*goalscorer*"),
    ),
    MarketPreset(
        id="estatisticas",
        label="Estatísticas do jogo",
        description="Faltas, chutes, impedimentos, desarmes, escanteios etc. (inclui Stats: e extras)",
        families=("estatisticas",),
        globs=(
            "stats:*",
            "extra: offsides*",
            "extra: shots on goal*",
            "extra: spread - fouls*",
            "extra: spread - shots on goal*",
            "extra: odd/even - fouls*",
            "extra: odd/even - shots on goal*",
            "extra: double chance - offsides",
        ),
    ),
    MarketPreset(
        id="primeiro-tempo",
        label="1º tempo",
        description="Todos os mercados de 1st Half (inclui [1st Half] e variantes derivadas)",
        globs=("*1st half*",),
    ),
    MarketPreset(
        id="segundo-tempo",
        label="2º tempo",
        description="Todos os mercados de 2nd Half (inclui [2nd Half] e variantes derivadas)",
        globs=("*2nd half*",),
    ),
    MarketPreset(
        id="placar",
        label="Placar exato e faixas de gols",
        description="Correct score, total exato, faixas de gols por equipe/tempo",
        globs=(
            "*correct score*",
            "exact goals",
            "1st half exact goals",
            "2nd half exact goals",
            "team exact goals",
            "goal range",
            "1st half goal range",
            "2nd half goal range",
            "team goal range",
            "extra: exact total*",
        ),
    ),
    MarketPreset(
        id="derivados",
        label="Derivados (feed alternativo)",
        description="Mercados da família 'derivado' (Correct score, Result & total, Halftime/Fulltime, etc.)",
        families=("derivado",),
    ),
    MarketPreset(
        id="extras",
        label="Extras (API detalhada)",
        description="Todos os mercados cujo nome começa com 'Extra:'",
        globs=("extra:*",),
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
        f"Use um preset ({ids}), um glob (ex.: \"*escanteio*\") ou o nome exato "
        "do catalogo. Use --list-markets para ver tudo."
    )


@dataclass(frozen=True)
class MarketFilter:
    presets: tuple[MarketPreset, ...] = ()
    globs: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    selectors: tuple[str, ...] = ()

    @classmethod
    def all(cls) -> "MarketFilter":
        return cls(presets=(find_preset("todos"),), selectors=("todos",))

    @classmethod
    def from_selectors(
        cls,
        selectors: list[str] | tuple[str, ...],
        catalog: list[MarketEntry] | None = None,
    ) -> "MarketFilter":
        cleaned: list[str] = []
        for raw in selectors:
            for part in str(raw).split(","):
                token = part.strip()
                if token:
                    cleaned.append(token)
        if not cleaned:
            raise MarketSelectionError("Nenhum mercado foi selecionado.")
        known: set[str] = set()
        if catalog:
            for entry in catalog:
                key = norm_text(entry.name)
                if key:
                    known.add(key)
        presets: list[MarketPreset] = []
        globs: list[str] = []
        names: list[str] = []
        for token in cleaned:
            preset = find_preset(token)
            if preset is not None:
                if preset not in presets:
                    presets.append(preset)
                continue
            if _is_glob(token):
                if token not in globs:
                    globs.append(token)
                continue
            normalized = norm_text(token)
            if not normalized:
                raise MarketSelectionError(f"Seletor de mercado invalido: {token!r}")
            if catalog is not None and normalized not in known:
                raise unknown_selector_error(token)
            if normalized not in names:
                names.append(normalized)
        return cls(
            presets=tuple(presets),
            globs=tuple(globs),
            names=tuple(names),
            selectors=tuple(cleaned),
        )

    def matches(self, market_name: str | None, family: str | None = None) -> bool:
        if any(preset.matches(market_name, family) for preset in self.presets):
            return True
        name = norm_text(market_name)
        if name in self.names:
            return True
        return any(fnmatch.fnmatchcase(name, norm_text(pattern)) for pattern in self.globs)

    def describe(self) -> list[str]:
        labels: list[str] = []
        for preset in self.presets:
            labels.append(preset.id)
        labels.extend(self.globs)
        labels.extend(self.names)
        return labels


def filter_events(
    events: list[dict],
    market_filter: MarketFilter,
) -> tuple[list[dict], int]:
    """Filtra mercados de cada evento; descarta eventos sem nenhum mercado selecionado."""
    kept: list[dict] = []
    dropped = 0
    for event in events:
        markets = [
            market
            for market in event.get("markets") or []
            if market_filter.matches(market.get("market"), market.get("family"))
        ]
        if not markets:
            dropped += 1
            continue
        filtered = dict(event)
        filtered["markets"] = markets
        kept.append(filtered)
    return kept, dropped


MENU_HEADER = "Mercados disponiveis para extracao:"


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
    lines.append("Tambem e possivel passar nomes exatos ou globs (ex.: --markets \"Extra: *\" --markets \"*Corners*\").")
    lines.append("No menu interativo (sem --markets) os mercados individuais aparecem numerados")
    lines.append("e podem ser escolhidos por numero ou faixa (ex.: 1,5,7-12).")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Catalogo de mercados individuais (menu numerico)
# ---------------------------------------------------------------------------

CATALOG_FILE = Path(__file__).with_name("data") / "markets_catalog.json"
LEARNED_CATALOG_FILE = "market_catalog.json"

FAMILY_LABELS = {
    "resultado": "Resultado e handicap",
    "gols": "Gols",
    "escanteios": "Escanteios",
    "cartoes": "Cartões",
    "jogador": "Jogadores",
    "estatisticas": "Estatísticas",
    "bzx": "Extras (API detalhada)",
    "derivado": "Derivados",
}
_FAMILY_ORDER = ["resultado", "gols", "escanteios", "cartoes", "jogador", "estatisticas", "bzx", "derivado"]


@dataclass(frozen=True)
class MarketEntry:
    name: str
    family: str | None = None


def _entry_from_obj(obj) -> MarketEntry | None:
    if isinstance(obj, dict):
        name = obj.get("name")
        family = obj.get("family")
        if isinstance(name, str) and name.strip():
            return MarketEntry(name.strip(), family if isinstance(family, str) and family else None)
    elif isinstance(obj, (list, tuple)) and obj and isinstance(obj[0], str):
        return MarketEntry(obj[0], obj[1] if len(obj) > 1 and isinstance(obj[1], str) else None)
    return None


def _read_catalog(path: Path) -> list[MarketEntry]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    items = data.get("markets") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return []
    entries: list[MarketEntry] = []
    for obj in items:
        entry = _entry_from_obj(obj)
        if entry is not None:
            entries.append(entry)
    return entries


def _sort_entries(entries) -> list[MarketEntry]:
    def key(entry: MarketEntry):
        fam = norm_text(entry.family)
        rank = _FAMILY_ORDER.index(fam) if fam in _FAMILY_ORDER else len(_FAMILY_ORDER)
        return (rank, fam, norm_text(entry.name))

    return sorted(entries, key=key)


def load_market_catalog(profile_dir: Path | None = None) -> list[MarketEntry]:
    """Catalogo embutido + nomes aprendidos em execucoes anteriores."""
    merged: dict[str, MarketEntry] = {}
    for entry in _read_catalog(CATALOG_FILE):
        merged.setdefault(norm_text(entry.name), entry)
    if profile_dir is not None:
        for entry in _read_catalog(Path(profile_dir) / LEARNED_CATALOG_FILE):
            key = norm_text(entry.name)
            if key not in merged:
                merged[key] = entry
            elif merged[key].family is None and entry.family:
                merged[key] = MarketEntry(merged[key].name, entry.family)
    return _sort_entries(merged.values())


def save_learned_catalog(profile_dir: Path, events: list[dict]) -> int:
    """Aprende nomes de mercados vistos no scrape e mescla ao catalogo do perfil.

    Retorna a quantidade de nomes novos (que ainda nao estavam no catalogo embutido).
    """
    if not events:
        return 0
    profile = Path(profile_dir)
    path = profile / LEARNED_CATALOG_FILE
    bundled_keys = {norm_text(entry.name) for entry in _read_catalog(CATALOG_FILE)}
    existing: dict[str, MarketEntry] = {}
    for entry in _read_catalog(path):
        existing.setdefault(norm_text(entry.name), entry)

    added = 0
    changed = False
    for event in events:
        for market in event.get("markets") or []:
            name = market.get("market")
            family = market.get("family")
            if not isinstance(name, str) or not name.strip():
                continue
            key = norm_text(name)
            if not key:
                continue
            fam = family if isinstance(family, str) and family else None
            if key in bundled_keys:
                continue
            current = existing.get(key)
            if current is None:
                existing[key] = MarketEntry(name.strip(), fam)
                changed = True
                added += 1
            elif current.family is None and fam:
                existing[key] = MarketEntry(current.name, fam)
                changed = True

    if changed:
        try:
            profile.mkdir(parents=True, exist_ok=True)
            payload = {
                "markets": [
                    {"name": entry.name, "family": entry.family}
                    for entry in _sort_entries(existing.values())
                ]
            }
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass
    return added


def format_numbered_menu(entries: list[MarketEntry]) -> str:
    lines = [
        f"==================== MERCADOS DISPONIVEIS ({len(entries)}) ====================",
        "Digite os numeros dos mercados que quer extrair (ex.: 1,5,7-12)",
        "Enter = principais | t = todos | g = escolher por grupos/presets | q = sair",
    ]
    if not entries:
        lines.append("")
        lines.append("(catalogo vazio; use 'g' para escolher por grupos ou 't' para todos)")
        return "\n".join(lines)
    current_label: str | None = None
    for index, entry in enumerate(entries, start=1):
        fam = norm_text(entry.family)
        label = FAMILY_LABELS.get(fam, "Outros" if not fam else str(entry.family))
        if label != current_label:
            current_label = label
            lines.append("")
            lines.append(f"-- {label} --")
        lines.append(f"{index:>4}) {entry.name}")
    lines.append("")
    lines.append("=" * 62)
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


def parse_numbered_menu_choice(text: str, entries: list[MarketEntry]) -> MenuDecision:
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
                name = entries[number - 1].name
                if name not in chosen:
                    chosen.append(name)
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
