"""Fechas: lectura tolerante (lo que sale de la ficha, de SQL o de Excel) y formato dd/mm/aaaa."""
from datetime import date, datetime, timedelta
import re

MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

_DMY = re.compile(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})")
_YMD = re.compile(r"^(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})")


def parse_date(value: object) -> date | None:
    """Acepta dd/mm/aaaa, aaaa-mm-dd (con o sin hora), datetime, date o número de serie de Excel."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        # Número de serie de Excel (días desde 1899-12-30)
        return date(1899, 12, 30) + timedelta(days=int(value)) if 20000 < value < 80000 else None
    text = str(value).strip()
    if not text:
        return None
    try:
        if m := _YMD.match(text):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := _DMY.match(text):
            return date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        return None
    return None


def fmt_date(value: date | None) -> str:
    return value.strftime("%d/%m/%Y") if value else ""


def fecha_larga(value: date | None) -> str:
    """date(2026, 11, 10) -> '10 de noviembre de 2026'."""
    if not value:
        return ""
    return f"{value.day:02d} de {MESES[value.month - 1]} de {value.year}"


def add_years(value: date, years: int) -> date:
    """Suma años; un 29 de febrero cae el 28 en un año no bisiesto."""
    try:
        return value.replace(year=value.year + years)
    except ValueError:
        return value.replace(year=value.year + years, day=28)
