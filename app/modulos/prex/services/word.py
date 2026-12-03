"""Genera la Resolución de Intendencia (Word) a partir de la plantilla con marcadores {{CAMPO}}.

Marcadores globales:
    {{NRO_RES}} {{FECHA_RES_LARGA}} {{FECHA_RI}} {{NRO_EXP}} {{FEC_EXP}} {{FECHA_EXP}}
    {{RAZON_SOCIAL}} {{RUC}} {{DOMICILIO}} {{TOTAL_DEUDA}}

Filas que se repiten por cada valor (tablas de la resolución y del Anexo 1):
    {{V_NRO}} {{V_VALOR}} {{V_PERIODO}} {{V_COD}} {{V_DESC}} {{V_SALDO}} {{V_FACULTAD}}

Tabla del Anexo 2 (una por cada valor):
    {{B_NRO}} {{B_PERIODO}} {{B_VALOR}} {{B_INICIO}} {{B_RESULTADO}} {{B_TRIBUTO}} {{B_NOTIF}} {{B_PLAZO}} {{B_DEUDA}}
    y la fila de eventos {{E_DESC}} {{E_DOC}} {{E_FECHA}} {{E_TIPO}}, que se repite por cada evento.

Párrafo del Artículo (se repite por cada resultado distinto):
    {{ART_N}} {{RESULTADO}} {{ART_TIPO}} {{ART_VALORES}}
"""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import shutil

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from app.modulos.prex.services.analisis import (
    AnalisisValor,
    RESULTADO_IMPROCEDENTE,
    RESULTADO_PROCEDENTE,
    codigo_tributo_corto,
    periodo_barra,
)
from app.modulos.prex.utils.dates import fecha_larga, fmt_date

PLACEHOLDER = "[COMPLETAR]"
DEFAULT_TEMPLATE = "MODELO PRESCRIPCION.docx"
FACULTAD = "Para exigir el pago"

_MARKER_RE = re.compile(r"\{\{[^}]*\}\}")

# Cómo se nombra el tipo de valor en el Artículo (singular / plural)
_TIPOS_ARTICULO = {
    "orden de pago": ("la orden de pago", "las órdenes de pago"),
    "resolución de multa": ("la resolución de multa", "las resoluciones de multa"),
    "resolución de determinación": ("la resolución de determinación", "las resoluciones de determinación"),
}


class TemplateNotFoundError(FileNotFoundError):
    pass


@dataclass
class ResolucionParams:
    nro_resolucion: str
    nro_expediente: str
    fecha_expediente: date
    fecha_resolucion: date
    plazo_anios: int = 4
    resultado: str | None = None  # fuerza PROCEDENTE / IMPROCEDENTE para todos los valores


# ── Plantilla ──────────────────────────────────────────────────────────────────────────────


def ensure_templates(templates_dir: Path, bundled_dir: Path) -> None:
    """Copia los modelos incluidos a la carpeta editable si aún no están (no pisa los que el usuario modificó)."""
    templates_dir.mkdir(parents=True, exist_ok=True)
    if not bundled_dir.is_dir():
        return
    for src in bundled_dir.glob("*.docx"):
        dst = templates_dir / src.name
        if not dst.exists():
            shutil.copyfile(src, dst)


def resolve_template(templates_dir: Path, name: str | None = None) -> Path:
    candidates = sorted(p for p in templates_dir.glob("*.docx") if not p.name.startswith("~$"))
    wanted = (name or DEFAULT_TEMPLATE).lower()
    for p in candidates:
        if p.name.lower() == wanted:
            return p
    raise TemplateNotFoundError(f"No se encontró la plantilla Word '{name or DEFAULT_TEMPLATE}' en {templates_dir}")


# ── Reemplazo de marcadores (los runs que Word parte se juntan primero) ───────────────────────


def _merge_placeholder_runs(runs: list[Run], texts: list[str]) -> None:
    full = "".join(texts)
    if "}}" not in full:
        return
    for match in re.finditer(r"\{\{[^}]+\}\}", full):
        start, end = match.start(), match.end()
        pos, first, last = 0, -1, -1
        for i, text in enumerate(texts):
            if pos <= start < pos + len(text):
                first = i
            if pos < end <= pos + len(text):
                last = i
                break
            pos += len(text)
        if first != -1 and last > first:
            texts[first] = "".join(texts[first:last + 1])
            runs[first].text = texts[first]
            for j in range(first + 1, last + 1):
                texts[j] = ""
                runs[j].text = ""


def _runs(p: Paragraph) -> list[Run]:
    """Trozos de texto del párrafo, incluidos los que están dentro de un control de contenido (selector de fecha)."""
    runs: list[Run] = []
    for child in p._p:
        if child.tag == qn("w:r"):
            runs.append(Run(child, p))
        elif child.tag == qn("w:sdt"):
            content = child.find(qn("w:sdtContent"))
            if content is not None:
                runs.extend(Run(r, p) for r in content.findall(qn("w:r")))
    return runs


def replace_in_paragraph(p: Paragraph, mapping: dict[str, str]) -> None:
    runs = _runs(p)
    texts = [r.text or "" for r in runs]
    if "{{" not in "".join(texts):
        return
    _merge_placeholder_runs(runs, texts)
    for run, text in zip(runs, texts, strict=True):
        if "{{" not in text:
            continue
        new = _MARKER_RE.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)
        if new != text:
            run.text = new


def _paragraphs(element) -> list[Paragraph]:
    return [Paragraph(p, None) for p in element.iter(qn("w:p"))]


def replace_in_element(element, mapping: dict[str, str]) -> None:
    for p in _paragraphs(element):
        replace_in_paragraph(p, mapping)


def _text(element) -> str:
    return "".join(element.itertext())


# ── Datos del documento ──────────────────────────────────────────────────────────────────────


def _money(value: str) -> Decimal | None:
    try:
        return Decimal(value.replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return None


def fmt_money(value: Decimal) -> str:
    return f"{value:,.2f}"


def _lista_y(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " y " + items[-1]


def _tipo_articulo(tipos: list[str], cantidad: int) -> str:
    unicos = {t.strip().lower() for t in tipos if t.strip()}
    if len(unicos) == 1:
        singular, plural = _TIPOS_ARTICULO.get(next(iter(unicos)), ("el valor", "los valores"))
        return singular if cantidad == 1 else plural
    return "el valor" if cantidad == 1 else "los valores"


def _descripcion(tipo: str) -> str:
    """'Resolución de Multa' -> 'Resolución de multa' (como va en la tabla de la resolución)."""
    return tipo.strip().capitalize() if tipo else PLACEHOLDER


def _resultado_final(a: AnalisisValor, forzado: str | None) -> str:
    return forzado or a.resultado or PLACEHOLDER


# ── Tablas y párrafos que se repiten ─────────────────────────────────────────────────────────


def _blank_paragraph():
    return OxmlElement("w:p")


def _expand_value_rows(doc, valores: list[dict]) -> None:
    """Las filas con {{V_*}} se repiten una vez por cada valor."""
    for tbl in doc.element.body.iter(qn("w:tbl")):
        template_rows = [tr for tr in tbl.findall(qn("w:tr")) if "{{V_" in _text(tr)]
        for tr in template_rows:
            for i, v in enumerate(valores, start=1):
                clone = deepcopy(tr)
                replace_in_element(clone, {f"{{{{{k}}}}}": val for k, val in {**v, "V_NRO": str(i)}.items()})
                tr.addprevious(clone)
            tbl.remove(tr)


def _expand_blocks(doc, analisis: list[AnalisisValor], resultados: list[str], global_map: dict[str, str]) -> None:
    """El bloque del Anexo 2 (tabla con {{B_NRO}}) se repite por cada valor, con una fila por evento."""
    tbl = next((t for t in doc.element.body.iter(qn("w:tbl")) if "{{B_NRO}}" in _text(t)), None)
    if tbl is None:
        return
    anchor = tbl
    for i, (a, resultado) in enumerate(zip(analisis, resultados, strict=True), start=1):
        block = deepcopy(tbl)
        v = a.valor
        mapping = {
            "{{B_NRO}}": str(i),
            "{{B_PERIODO}}": periodo_barra(v.get("periodo", "")) or "-",
            "{{B_VALOR}}": v.get("nro_valor") or "-",
            "{{B_INICIO}}": fmt_date(a.inicio_computo) or "-",
            "{{B_RESULTADO}}": resultado,
            "{{B_TRIBUTO}}": codigo_tributo_corto(v.get("codigo_tributo", ""), v.get("nombre_tributo", "")) or "-",
            "{{B_NOTIF}}": fmt_date(a.fec_notificacion) or "-",
            "{{B_PLAZO}}": f"{a.plazo_anios} años",
            "{{B_DEUDA}}": v.get("tipo_valor") or PLACEHOLDER,
            **global_map,
        }
        event_row = next(tr for tr in block.findall(qn("w:tr")) if "{{E_DESC}}" in _text(tr))
        for e in a.eventos[2:-1]:  # entre el inicio del cómputo y la solicitud
            row = deepcopy(event_row)
            replace_in_element(
                row,
                {"{{E_DESC}}": e.descripcion, "{{E_DOC}}": e.documento, "{{E_FECHA}}": e.fecha_texto or "-", "{{E_TIPO}}": e.tipo},
            )
            event_row.addprevious(row)
        block.remove(event_row)
        replace_in_element(block, mapping)
        if i > 1:  # los bloques siguientes van separados por una línea en blanco
            spacer = _blank_paragraph()
            anchor.addnext(spacer)
            anchor = spacer
        anchor.addnext(block)
        anchor = block
    tbl.getparent().remove(tbl)  # se quita el bloque modelo


def _expand_articles(doc, analisis: list[AnalisisValor], resultados: list[str]) -> None:
    """Un Artículo por cada resultado distinto (lo normal es uno solo)."""
    para = next((p for p in doc.paragraphs if "{{ART_N}}" in p.text), None)
    if para is None:
        return
    grupos: dict[str, list[AnalisisValor]] = {}
    for a, r in zip(analisis, resultados, strict=True):
        grupos.setdefault(r, []).append(a)
    anchor = para._p
    for n, (resultado, items) in enumerate(grupos.items(), start=1):
        clone = deepcopy(para._p)
        replace_in_element(
            clone,
            {
                "{{ART_N}}": str(n),
                "{{RESULTADO}}": resultado,
                "{{ART_TIPO}}": _tipo_articulo([a.valor.get("tipo_valor", "") for a in items], len(items)),
                "{{ART_VALORES}}": _lista_y([a.valor.get("nro_valor") or PLACEHOLDER for a in items]),
            },
        )
        anchor.addnext(clone)
        anchor = clone
    para._p.getparent().remove(para._p)


# ── Generación ───────────────────────────────────────────────────────────────────────────────


def generate_resolucion(
    *,
    ficha: dict,
    analisis: list[AnalisisValor],
    params: ResolucionParams,
    template_path: Path,
    output_path: Path,
) -> list[str]:
    """Escribe el Word y devuelve los avisos (datos que faltan, causales sin evaluar, etc.)."""
    avisos: list[str] = []
    for a in analisis:
        avisos.extend(a.avisos)

    resultados = [_resultado_final(a, params.resultado) for a in analisis]
    if PLACEHOLDER in resultados:
        avisos.append("No se pudo proponer el resultado de algún valor: complételo en el Word o elija el resultado al generar.")

    domicilio = ficha.get("domicilio") or ""
    if not domicilio:
        avisos.append("No se obtuvo el domicilio fiscal (padrón SUNAT sin respuesta o sin datos): complételo en el Word.")

    total = Decimal("0")
    saldos_ok = True
    valores_rows: list[dict] = []
    for a in analisis:
        v = a.valor
        saldo = _money(v.get("saldo_total", ""))
        if saldo is None:
            saldos_ok = False
        else:
            total += saldo
        valores_rows.append(
            {
                "V_VALOR": v.get("nro_valor") or PLACEHOLDER,
                "V_PERIODO": periodo_barra(v.get("periodo", "")) or PLACEHOLDER,
                "V_COD": codigo_tributo_corto(v.get("codigo_tributo", ""), v.get("nombre_tributo", "")) or PLACEHOLDER,
                "V_DESC": _descripcion(v.get("tipo_valor", "")),
                "V_SALDO": fmt_money(saldo) if saldo is not None else PLACEHOLDER,
                "V_FACULTAD": FACULTAD,
            }
        )
    if not saldos_ok:
        avisos.append("La ficha no trae el saldo total de algún valor: complételo en el Anexo 1.")

    global_map = {
        "{{NRO_RES}}": params.nro_resolucion or PLACEHOLDER,
        "{{FECHA_RES_LARGA}}": fecha_larga(params.fecha_resolucion),
        "{{FECHA_RI}}": fmt_date(params.fecha_resolucion),
        "{{NRO_EXP}}": params.nro_expediente or PLACEHOLDER,
        "{{FEC_EXP}}": fmt_date(params.fecha_expediente),
        "{{FECHA_EXP}}": fmt_date(params.fecha_expediente),
        "{{RAZON_SOCIAL}}": ficha.get("razon_social") or PLACEHOLDER,
        "{{RUC}}": ficha.get("ruc") or PLACEHOLDER,
        "{{DOMICILIO}}": domicilio or PLACEHOLDER,
        "{{TOTAL_DEUDA}}": fmt_money(total) if saldos_ok else PLACEHOLDER,
    }
    if not params.nro_resolucion:
        avisos.append("Falta el N.° de resolución.")
    if not params.nro_expediente:
        avisos.append("Falta el N.° de expediente.")

    doc = Document(str(template_path))
    _expand_value_rows(doc, valores_rows)
    _expand_blocks(doc, analisis, resultados, global_map)
    _expand_articles(doc, analisis, resultados)

    body_and_parts = [doc.element.body]
    for section in doc.sections:
        for part in (section.header, section.footer):
            if not part.is_linked_to_previous:
                body_and_parts.append(part._element)
    for element in body_and_parts:
        replace_in_element(element, global_map)

    restos = sorted(set(_MARKER_RE.findall(_text(doc.element.body))))
    if restos:
        avisos.append("Campos de la plantilla sin reemplazar: " + ", ".join(restos) + ".")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    return list(dict.fromkeys(avisos))


__all__ = [
    "RESULTADO_IMPROCEDENTE",
    "RESULTADO_PROCEDENTE",
    "ResolucionParams",
    "TemplateNotFoundError",
    "ensure_templates",
    "generate_resolucion",
    "resolve_template",
]
