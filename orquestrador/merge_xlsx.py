"""Junta todos os CSVs de uma pasta de saida em um unico XLSX.

Gera ``<pasta>/odds.xlsx`` com:

- ``resumo``  — indice (aba, arquivo, linhas, colunas, tamanho);
- ``tudo``    — todos os CSVs empilhados, com a coluna ``site`` na frente e a
  uniao das colunas de todos os arquivos (as colunas que um site nao tem ficam
  vazias);
- uma aba por CSV, com o esquema proprio daquele site.

Uso::

    python3 -m orquestrador.merge_xlsx saidas/20261217-100915
    python3 -m orquestrador.merge_xlsx -o /tmp/tudo.xlsx saidas/...

Tambem e chamado automaticamente pelo orquestrador ao fim de cada execucao.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

DEFAULT_XLSX_NAME = "odds.xlsx"
INDEX_SHEET = "resumo"
COMBINED_SHEET = "tudo"
MAX_COLUMN_WIDTH = 40
MIN_COLUMN_WIDTH = 8
WIDTH_SAMPLE_ROWS = 500

_INT_RE = re.compile(r"-?(?:0|[1-9][0-9]*)")
_FLOAT_RE = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_FORBIDDEN_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_RESERVED_SHEET_NAMES = {"history"}


def coerce(value: str | None) -> Any:
    """Converte texto de celula em int/float/date quando for seguro.

    Mantem como texto tudo o que nao for numerico puro (ids com letras,
    nomes com virgula, ISO 8601 com hora/fuso — o proprio ISO ja ordena
    corretamente como texto).
    """
    if value is None or value == "":
        return None
    if _INT_RE.fullmatch(value):
        return int(value)
    if _FLOAT_RE.fullmatch(value):
        return float(value)
    if _DATE_RE.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return value
    return value


def safe_sheet_name(raw: str, used: set[str]) -> str:
    """Nome de aba valido no Excel (<=31 chars, sem caracteres proibidos)."""
    name = _FORBIDDEN_SHEET_CHARS.sub("_", str(raw or "")).strip() or "planilha"
    name = name[:31].strip() or "planilha"
    if name.lower() in _RESERVED_SHEET_NAMES:
        name = "hist"
    base = name
    suffix_index = 2
    while name.lower() in used:
        suffix = f" ({suffix_index})"
        name = f"{base[: 31 - len(suffix)].rstrip()}{suffix}"
        suffix_index += 1
    used.add(name.lower())
    return name


def _import_openpyxl():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError as exc:  # pragma: no cover - dependencia opcional
        raise RuntimeError(
            "openpyxl nao esta instalado. Instale com: pip install openpyxl"
        ) from exc
    return Workbook, Font


def _read_header(path: Path) -> list[str]:
    with path.open(encoding="utf-8", newline="") as fh:
        return next(csv.reader(fh), None) or []


def _append(
    ws: Any,
    values: list[Any],
    widths: dict[int, int],
    state: dict[str, int],
    *,
    font: Any = None,
) -> None:
    """Acrescenta uma linha sem usar ``ws.max_row`` (que e O(n) e derruba o tempo).

    ``state`` guarda o contador de linhas da folha. A largura das colunas e
    calculada so nas primeiras ``WIDTH_SAMPLE_ROWS`` linhas.
    """
    if not values:
        return
    ws.append(values)
    state["row"] += 1
    row_number = state["row"]
    if row_number <= WIDTH_SAMPLE_ROWS:
        for index, value in enumerate(values, start=1):
            if value is None:
                continue
            length = len(value) if isinstance(value, str) else len(str(value))
            if length <= MAX_COLUMN_WIDTH and length > widths.get(index, 0):
                widths[index] = length
    if font is not None:
        for cell in ws[row_number]:
            cell.font = font


def _apply_widths(ws: Any, widths: dict[int, int]) -> None:
    from openpyxl.utils import get_column_letter

    for index in range(1, (ws.max_column or 0) + 1):
        width = widths.get(index, 0)
        ws.column_dimensions[get_column_letter(index)].width = max(
            MIN_COLUMN_WIDTH, min(MAX_COLUMN_WIDTH, width + 2)
        )


def merge_csvs(csv_dir: Path, output: Path | None = None) -> Path:
    """Le todos os ``*.csv`` de ``csv_dir`` e grava um unico XLSX.

    Nao altera nem remove os CSVs. Retorna o caminho do XLSX gerado.
    """
    csv_dir = Path(csv_dir)
    if not csv_dir.is_dir():
        raise FileNotFoundError(f"pasta nao encontrada: {csv_dir}")
    csv_paths = sorted(csv_dir.glob("*.csv"), key=lambda p: p.name.lower())
    if not csv_paths:
        raise FileNotFoundError(f"nenhum CSV encontrado em {csv_dir}")

    output = Path(output) if output is not None else csv_dir / DEFAULT_XLSX_NAME
    if output.is_dir():
        output = output / DEFAULT_XLSX_NAME

    Workbook, Font = _import_openpyxl()

    headers: dict[Path, list[str]] = {}
    for path in csv_paths:
        headers[path] = _read_header(path)

    union: list[str] = []
    seen: set[str] = set()
    for path in csv_paths:
        for column in headers[path]:
            if column and column not in seen:
                seen.add(column)
                union.append(column)

    used: set[str] = set()
    workbook = Workbook()
    ws_index = workbook.active
    ws_index.title = safe_sheet_name(INDEX_SHEET, used)
    ws_combined = workbook.create_sheet(safe_sheet_name(COMBINED_SHEET, used))
    ws_by_path = {
        path: workbook.create_sheet(safe_sheet_name(path.stem, used)) for path in csv_paths
    }

    bold = Font(bold=True)
    widths: dict[Any, dict[int, int]] = {sheet: {} for sheet in workbook.worksheets}
    rows_written: dict[Any, dict[str, int]] = {sheet: {"row": 0} for sheet in workbook.worksheets}

    _append(
        ws_index,
        ["aba", "arquivo", "linhas", "colunas", "tamanho_kb"],
        widths[ws_index],
        rows_written[ws_index],
        font=bold,
    )
    ws_index.freeze_panes = "A2"

    _append(
        ws_combined,
        ["site", *union],
        widths[ws_combined],
        rows_written[ws_combined],
        font=bold,
    )
    ws_combined.freeze_panes = "B2"
    union_slots = [None] * len(union)

    total_rows = 0
    for path in csv_paths:
        columns = headers[path]
        ws = ws_by_path[path]
        index_of = {column: position for position, column in enumerate(columns)}
        _append(ws, columns, widths[ws], rows_written[ws], font=bold)
        ws.freeze_panes = "A2"
        for position, column in enumerate(union):
            union_slots[position] = index_of.get(column, -1)

        rows = 0
        with path.open(encoding="utf-8", newline="") as fh:
            reader = csv.reader(fh)
            next(reader, None)
            for row in reader:
                if not row:
                    continue
                values = [coerce(value) for value in row]
                if len(values) < len(columns):
                    values.extend([None] * (len(columns) - len(values)))
                _append(ws, values, widths[ws], rows_written[ws])
                combined = [
                    values[slot] if slot >= 0 and slot < len(values) else None
                    for slot in union_slots
                ]
                _append(
                    ws_combined,
                    [path.stem, *combined],
                    widths[ws_combined],
                    rows_written[ws_combined],
                )
                rows += 1
        total_rows += rows
        _append(
            ws_index,
            [
                ws.title,
                path.name,
                rows,
                len(columns),
                round(path.stat().st_size / 1024, 1),
            ],
            widths[ws_index],
            rows_written[ws_index],
        )

    _append(
        ws_index,
        [
            ws_combined.title,
            " + ".join(path.name for path in csv_paths),
            total_rows,
            len(union),
            "",
        ],
        widths[ws_index],
        rows_written[ws_index],
    )

    for sheet in workbook.worksheets:
        _apply_widths(sheet, widths[sheet])

    output.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output)
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="merge-xlsx",
        description="Junta todos os CSVs de uma pasta de saida em um unico XLSX.",
    )
    parser.add_argument(
        "csv_dir",
        type=Path,
        nargs="?",
        default=Path.cwd(),
        metavar="PASTA",
        help="pasta com os CSVs (padrao: diretorio atual)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        metavar="PATH",
        help="arquivo XLSX de saida (padrao: <pasta>/odds.xlsx)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        path = merge_csvs(args.csv_dir, args.output)
    except FileNotFoundError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    with path.open("rb") as fh:
        size_kb = round(fh.seek(0, 2) / 1024, 1)
    print(f"Planilha: {path} ({size_kb} kB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
