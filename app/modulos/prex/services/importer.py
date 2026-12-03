"""Lectura del resultado de una consulta: archivo CSV / TXT / XLSX o texto pegado desde el cliente SQL.

El resultado puede traer encabezados (se reconocen por el nombre de columna de la consulta) o no
(se asumen las columnas en el mismo orden que el SELECT).
"""
import csv
from datetime import date, datetime
from io import BytesIO, StringIO
import re

from app.modulos.prex.sql.templates import SqlQueryTemplate


class ImportDataError(ValueError):
    """El resultado no se pudo leer o no corresponde a la consulta."""


def _cell_to_str(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return re.sub(r"\s+", " ", str(value)).strip()


def _read_xlsx(content: bytes) -> list[list[str]]:
    from openpyxl import load_workbook

    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise ImportDataError(f"No se pudo abrir el archivo Excel: {exc}") from exc
    try:
        ws = wb.worksheets[0]
        return [[_cell_to_str(c) for c in row] for row in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def _decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1", errors="replace")


def _read_text(text: str) -> list[list[str]]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []
    sample = lines[0]
    delimiter = max("\t;|,", key=sample.count)
    if sample.count(delimiter) == 0:
        delimiter = "\t"
    reader = csv.reader(StringIO("\n".join(lines)), delimiter=delimiter, skipinitialspace=True)
    return [[_cell_to_str(c) for c in row] for row in reader]


def read_table(content: bytes, filename: str = "") -> list[list[str]]:
    """Devuelve las filas (listas de celdas de texto) del archivo o texto pegado."""
    if not content or not content.strip():
        return []
    is_xlsx = filename.lower().endswith((".xlsx", ".xlsm")) or content[:2] == b"PK"
    if filename.lower().endswith(".xls") and not is_xlsx:
        raise ImportDataError("El formato .xls antiguo no se admite: guárdelo como .xlsx o .csv.")
    return _read_xlsx(content) if is_xlsx else _read_text(_decode(content))


def _norm_header(name: str) -> str:
    name = name.strip().strip("\"'").lower()
    name = re.sub(r"^\w+\.", "", name)  # "sol.num_exp_fra" -> "num_exp_fra"
    return re.sub(r"[^a-z0-9_]+", "_", name).strip("_")


def rows_for_template(table: list[list[str]], template: SqlQueryTemplate, max_rows: int) -> list[dict]:
    """Convierte la tabla en filas {columna: valor} validando las columnas que la consulta necesita."""
    table = [row for row in table if any(c.strip() for c in row)]
    if not table:
        return []

    known = set(template.import_columns)
    first = [_norm_header(c) for c in table[0]]
    has_header = any(c in known for c in first)
    if has_header:
        columns, body = first, table[1:]
        missing = [c for c in template.required if c not in columns]
        if missing:
            raise ImportDataError(
                f"Al resultado le faltan columnas de {template.code}: {', '.join(missing)}. "
                f"Columnas de la consulta: {', '.join(template.import_columns)}."
            )
    else:
        # Una primera fila solo de palabras es un encabezado que no corresponde a esta consulta
        if all(re.fullmatch(r"[A-Za-z_][A-Za-z_ ]*", c.strip()) for c in table[0] if c.strip()):
            raise ImportDataError(
                f"No se reconocen las columnas del resultado ({', '.join(c for c in table[0] if c.strip())}). "
                f"Columnas de {template.code}: {', '.join(template.import_columns)}."
            )
        # Sin encabezados: se asumen las columnas del SELECT en su orden
        width = len(table[0])
        if width < len(template.required):
            raise ImportDataError(
                f"El resultado trae {width} columna(s) y {template.code} necesita al menos "
                f"{len(template.required)} ({', '.join(template.import_columns[: len(template.required)])})."
            )
        columns = list(template.import_columns[:width]) + [f"col_{i}" for i in range(len(template.import_columns), width)]
        body = table

    if len(body) > max_rows:
        raise ImportDataError(f"El resultado tiene {len(body)} filas; el máximo permitido es {max_rows}.")

    rows: list[dict] = []
    for raw in body:
        row = {columns[i]: (raw[i].strip() if i < len(raw) else "") for i in range(len(columns)) if columns[i]}
        if any(row.values()):
            rows.append(row)
    return rows
