"""Lectura de la Ficha del Valor (PDF de SUNAT) y extracción de los datos priorizados.

Datos que se leen (los marcados en amarillo en la ficha):

* Intendencia (cabecera), RUC y razón social.
* Por cada valor: N° de valor, tipo, periodo, REC, tributo (código y nombre), inicio de interés,
  tributo asociado y la tabla de Etapas (descripción, inicio, fin, días y documentos de sustento).
* Complementarios: fecha de emisión, notificación, estado y montos (para el Anexo del Word).
"""
from dataclasses import asdict, dataclass, field
from io import BytesIO
import logging
import re

import pdfplumber

from app.modulos.prex.core.config import settings

logger = logging.getLogger("prex.pdf")

# Patrón estándar de RUC SUNAT: 11 dígitos iniciando en 10, 15, 16, 17 o 20
_RUC_LABELED_RE = re.compile(r"RUC\s*[:\-#]?\s*\b((?:10|15|16|17|20)\d{9})\b", re.IGNORECASE)
_RUC_GENERIC_RE = re.compile(r"\b((?:10|15|16|17|20)\d{9})\b")

_DATE = r"\d{2}/\d{2}/\d{4}"
_VALOR_HEADER_RE = re.compile(r"Valor\s+Nro\.?\s+(\d{13})", re.IGNORECASE)


@dataclass
class Etapa:
    descripcion: str
    inicio: str = ""
    fin: str = ""
    dias: str = ""
    doc_inicio: str = ""
    doc_fin: str = ""


@dataclass
class FichaValor:
    """Datos de una Ficha del Valor (un valor)."""

    nro_valor: str = ""
    tipo_valor: str = ""
    periodo: str = ""
    rec: str = ""  # vacío = la ficha no trae REC
    codigo_tributo: str = ""
    nombre_tributo: str = ""  # p. ej. M6411, IGVICP
    inicio_interes: str = ""
    tributo_asociado: str = ""
    nombre_tributo_asociado: str = ""
    estado: str = ""
    fecha_emision: str = ""
    fecha_notificacion: str = ""
    saldo_total: str = ""
    saldo_fecha: str = ""
    formulario_pdt: str = ""
    nro_declaracion: str = ""
    etapas: list[Etapa] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ExtractedPdfData:
    """Datos extraídos de un PDF de Ficha del Valor."""

    filename: str
    page_count: int = 0
    intendencia: str | None = None
    ruc: str | None = None
    ruc_is_valid: bool = False
    razon_social: str | None = None
    valores: list[FichaValor] = field(default_factory=list)
    raw_text_length: int = 0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ExtractedPdfData":
        """Reconstruye lo guardado en la base (lo contrario de to_dict)."""
        valores = [
            FichaValor(**{**v, "etapas": [Etapa(**e) for e in v.get("etapas", [])]})
            for v in data.get("valores", [])
        ]
        return cls(**{**data, "valores": valores})

    @property
    def recs(self) -> list[str]:
        """REC de las fichas, sin repetir y sin vacíos."""
        return _unique([v.rec for v in self.valores if v.rec])

    @property
    def nros_valor(self) -> list[str]:
        return [v.nro_valor for v in self.valores if v.nro_valor]


def is_valid_sunat_ruc(ruc: str) -> bool:
    """Valida formato (11 dígitos SUNAT) y dígito verificador módulo 11."""
    if not re.fullmatch(r"(?:10|15|16|17|20)\d{9}", ruc):
        return False
    factors = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    total = sum(int(d) * f for d, f in zip(ruc[:10], factors, strict=True))
    remainder = 11 - (total % 11)
    check_digit = 0 if remainder == 10 else (1 if remainder == 11 else remainder)
    return int(ruc[10]) == check_digit


def extract_ruc_from_text(text: str) -> tuple[str | None, bool]:
    """Busca un RUC en el texto del PDF priorizando candidatos con dígito verificador válido."""
    if not text:
        return None, False

    for match in _RUC_LABELED_RE.finditer(text):
        candidate = match.group(1)
        if is_valid_sunat_ruc(candidate):
            return candidate, True

    for match in _RUC_GENERIC_RE.finditer(text):
        candidate = match.group(1)
        if is_valid_sunat_ruc(candidate):
            return candidate, True

    labeled = _RUC_LABELED_RE.search(text)
    if labeled:
        return labeled.group(1), False

    return None, False


def _unique(items: list[str]) -> list[str]:
    """Quita duplicados conservando el orden de aparición."""
    return list(dict.fromkeys(items))


# ── Datos comunes de la ficha (cabecera, RUC y razón social) ────────────────────────────────


def _parse_intendencia(text: str) -> str | None:
    m = re.search(r"^(I\.T\.I\.[^\n]+)", text, re.MULTILINE)
    if m:
        return re.split(r"\s+Ficha del Valor", m.group(1))[0].strip() or None
    m_alt = re.search(r"^(.+?)\s+Ficha del Valor", text, re.MULTILINE)
    return m_alt.group(1).strip() if m_alt else None


# Rótulos de la ficha que pueden quedar pegados a la razón social en la misma línea del PDF.
# Van con su mayúscula exacta para no confundirlos con la razón social (que viene en mayúsculas).
_RS_STOP_RE = re.compile(
    r"\b(?:Notificaci[oó]n|Emisi[oó]n|Montos|Periodo|Estado|Tributo|Inicio|Etapa|Fecha|Datos|Total|"
    r"Capitalizado|Inter[eé]s|C[aá]lculo|Saldo)\b|\bREC\b(?=\s*(?:\d|$))"
)


def _razon_social_part(line: str) -> str:
    """Parte de la línea que corresponde a la razón social (antes del primer rótulo de la ficha)."""
    return _RS_STOP_RE.split(line)[0].strip()


def _parse_razon_social(text: str, ruc: str | None) -> str | None:
    """La razón social viene en la misma línea del RUC y puede continuar en la línea de abajo."""
    m = re.search(r"RUC\s*[:\s]*\b(?:10|15|16|17|20)\d{9}\b[ \t]*([^\n\r]*)", text, re.IGNORECASE)
    if not m and ruc:
        m = re.search(rf"\b{ruc}\b[ \t]*([^\n\r]*)", text)
    if not m:
        return None
    line = m.group(1).strip()
    rs = _razon_social_part(line)
    # La razón social puede seguir en la línea de abajo (si esa línea empieza con un rótulo, no aporta nada)
    next_lines = text[m.end():].lstrip("\r\n").splitlines()
    cont = _razon_social_part(next_lines[0]) if next_lines else ""
    if cont and re.fullmatch(r"[A-ZÁÉÍÓÚÑ0-9&.,\-()/ ]{3,}", cont):
        rs = f"{rs} {cont}"
    rs = re.sub(r"\s+", " ", rs).strip()
    return rs or None


# ── Datos de cada valor ────────────────────────────────────────────────────────────────────


_ETAPA_RE = re.compile(
    rf"^(?P<desc>[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ.\s/()-]*?)\s+"
    rf"(?P<ini>{_DATE})"
    rf"(?:\s+(?P<fin>{_DATE}))?"
    rf"(?:\s+(?P<dias>\d{{1,5}}))?"
    rf"(?:\s+(?P<doc1>[0-9A-Za-z\-/]{{4,}}))?"
    rf"(?:\s+(?P<doc2>[0-9A-Za-z\-/]{{4,}}))?\s*$"
)


def _parse_etapas(text: str) -> list[Etapa]:
    """Lee la tabla de Etapas (entre "Etapas" y "Eventos")."""
    m = re.search(r"^\s*Etapas\b(.*?)(?=^\s*Eventos\b|\Z)", text, re.MULTILINE | re.DOTALL)
    if not m:
        return []
    etapas: list[Etapa] = []
    for line in m.group(1).splitlines():
        row = _ETAPA_RE.match(line.strip())
        if not row:
            continue
        etapas.append(
            Etapa(
                descripcion=re.sub(r"\s+", " ", row["desc"]).strip(),
                inicio=row["ini"],
                fin=row["fin"] or "",
                dias=row["dias"] or "",
                doc_inicio=row["doc1"] or "",
                doc_fin=row["doc2"] or "",
            )
        )
    return etapas


def _first(pattern: str, text: str, flags: int = re.IGNORECASE, group: int = 1) -> str:
    m = re.search(pattern, text, flags)
    return m.group(group).strip() if m else ""


def _parse_valor(chunk: str, nro_valor: str = "") -> FichaValor:
    v = FichaValor(nro_valor=nro_valor)

    if not v.nro_valor:
        v.nro_valor = _first(r"Valor\s+(?:Nro\.?\s*)?(\d{13})", chunk)

    # Tipo de valor (Orden de Pago, Resolución de Multa...): lo que sigue a "Valor <13 dígitos>"
    m_tipo = re.search(
        r"Valor\s+(?:Nro\.?\s*)?\d{13}\s+([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+(?:[ \t]+(?:de|del|la|las|los|[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+))*?)"
        r"(?=[ \t]+(?:Periodo|Tributo|RUC|Estado|Emisi|Etapa|Fecha)\b|[ \t]*\d|[ \t]*$)",
        chunk,
        re.IGNORECASE | re.MULTILINE,
    )
    if m_tipo:
        v.tipo_valor = re.sub(r"\s+", " ", m_tipo.group(1)).strip()

    v.periodo = _first(r"Periodo\s+(\d{4}-\d{2})", chunk)

    # REC: 13 dígitos; "REC 0" o un REC en blanco significan que la ficha no tiene REC
    v.rec = _first(r"(?:^|\s)REC\s+(\d{13})\b", chunk, re.IGNORECASE | re.MULTILINE)

    m_trib = re.search(r"Tributo\s+(\d{6})(?:\s+([A-Z0-9]{2,}))?", chunk)
    if m_trib:
        v.codigo_tributo = m_trib.group(1)
        v.nombre_tributo = m_trib.group(2) or ""
    m_aso = re.search(r"Tributo\s+Asociado\s+(\d{6})(?:\s+([A-Z0-9]{2,}))?", chunk, re.IGNORECASE)
    if m_aso:
        v.tributo_asociado = m_aso.group(1)
        v.nombre_tributo_asociado = m_aso.group(2) or ""

    v.inicio_interes = _first(rf"Inicio\s+Inter[eé]s\s+({_DATE})", chunk)
    v.fecha_emision = _first(rf"Emisi[oó]n\s+({_DATE})", chunk)
    v.fecha_notificacion = _first(rf"Notificaci[oó]n\s+({_DATE})", chunk)
    v.estado = _first(r"(?:^|\s)Estado\s+(Pendiente|Extinguido|Cancelado|Anulado|Fraccionado|Impugnado|[A-ZÁÉÍÓÚ][a-záéíóú]+)", chunk, re.MULTILINE)

    m_decl = re.search(r"Formulario\s+(\d+)\s+Documento\s+(\d+)", chunk, re.IGNORECASE)
    if m_decl and int(m_decl.group(1)) > 0:  # "Formulario 0" = valor sin declaración
        v.formulario_pdt = m_decl.group(1).zfill(4)
        v.nro_declaracion = m_decl.group(2)

    # Montos: fila Fecha (cálculo / saldo total / saldo exigible) y fila Total
    m_fecha = re.search(rf"^Fecha\s+({_DATE})\s+({_DATE})\s+({_DATE})", chunk, re.MULTILINE)
    if m_fecha:
        v.saldo_fecha = m_fecha.group(2)
    m_total = re.search(r"^Total\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})", chunk, re.MULTILINE)
    if m_total:
        v.saldo_total = m_total.group(2)

    v.etapas = _parse_etapas(chunk)
    # La fecha de notificación sale de la etapa "Notificado" (inicio) si el cuadro de datos generales no la trae
    noti = next((e for e in v.etapas if e.descripcion.lower().startswith("notificado")), None)
    if noti and noti.inicio:
        v.fecha_notificacion = noti.inicio
    return v


def _merge_valor(a: FichaValor, b: FichaValor) -> FichaValor:
    """Une dos trozos del mismo valor (la ficha puede ocupar más de una página)."""
    for name in a.__dataclass_fields__:
        if name == "etapas":
            continue
        if not getattr(a, name) and getattr(b, name):
            setattr(a, name, getattr(b, name))
    known = {(e.descripcion, e.inicio) for e in a.etapas}
    a.etapas.extend(e for e in b.etapas if (e.descripcion, e.inicio) not in known)
    return a


def parse_ficha_text(text: str, filename: str = "ficha.pdf") -> ExtractedPdfData:
    """Interpreta el texto completo de un PDF de Ficha del Valor (una o varias fichas)."""
    result = ExtractedPdfData(filename=filename, raw_text_length=len(text.strip()))
    if not result.raw_text_length:
        return result

    result.intendencia = _parse_intendencia(text)
    ruc, is_valid = extract_ruc_from_text(text)
    result.ruc, result.ruc_is_valid = ruc, is_valid
    result.razon_social = _parse_razon_social(text, ruc)

    headers = list(_VALOR_HEADER_RE.finditer(text))
    valores: dict[str, FichaValor] = {}
    if headers:
        for i, h in enumerate(headers):
            end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
            valor = _parse_valor(text[h.start():end], h.group(1))
            known = valores.get(valor.nro_valor)
            valores[valor.nro_valor] = _merge_valor(known, valor) if known else valor
    else:
        valor = _parse_valor(text)
        if valor.nro_valor or valor.periodo or valor.codigo_tributo:
            valores[valor.nro_valor or "0"] = valor
    result.valores = list(valores.values())
    return result


def extract_from_pdf_bytes(content: bytes, filename: str) -> ExtractedPdfData:
    """Extrae texto y campos de una Ficha del Valor desde los bytes del PDF."""
    result = ExtractedPdfData(filename=filename)

    try:
        with pdfplumber.open(BytesIO(content)) as pdf:
            total_pages = len(pdf.pages)
            pages_to_read = pdf.pages[: settings.max_pdf_pages]
            text = "\n".join((page.extract_text() or "") for page in pages_to_read)
    except Exception as exc:
        logger.warning("Error leyendo PDF %s: %s", filename, exc)
        result.warnings.append(f"No se pudo leer el contenido del PDF: {exc}")
        return result

    if not text.strip():
        result.page_count = total_pages
        result.warnings.append(
            "El PDF no contiene texto extraíble (posiblemente es un documento escaneado)."
        )
        return result

    result = parse_ficha_text(text, filename)
    result.page_count = total_pages
    if total_pages > settings.max_pdf_pages:
        result.warnings.append(
            f"El PDF tiene {total_pages} páginas; se analizaron las primeras {settings.max_pdf_pages}."
        )
    if result.ruc is None:
        result.warnings.append("No se detectó un RUC en la Ficha del Valor.")
    elif not result.ruc_is_valid:
        result.warnings.append(
            f"Se detectó el RUC {result.ruc}, pero su dígito verificador no coincide con el algoritmo SUNAT."
        )
    if not result.valores:
        result.warnings.append("No se encontró ningún valor en el PDF (¿es una Ficha del Valor?).")
    return result
