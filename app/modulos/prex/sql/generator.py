"""Generador de consultas SQL a partir de la Ficha del Valor y las plantillas configuradas."""
from dataclasses import dataclass
import re

from app.modulos.prex.core.config import settings
from app.modulos.prex.pdf.extractor import ExtractedPdfData, FichaValor
from app.modulos.prex.sql.templates import SQL_TEMPLATES, SqlQueryTemplate

COACTIVA_ID = "coactiva"


@dataclass(frozen=True)
class GeneratedSqlQuery:
    id: str  # clave única dentro de la ficha: "fraccionamiento:<valor>" o "coactiva"
    template_id: str
    code: str
    title: str
    description: str
    sql: str
    valor: str | None = None  # N° de valor al que pertenece (consultas por valor)
    applies: bool = True  # False si la ficha no necesita ejecutarla (p. ej. sin REC)
    note: str = ""


@dataclass(frozen=True)
class SqlGenerationResult:
    ruc_used: str
    ruc_source: str  # "extracted" | "demo"
    ruc_is_valid: bool
    queries: list[GeneratedSqlQuery]


def _sanitize_sql_literal(value: str) -> str:
    """Escapa comillas simples y restringe caracteres peligrosos para literales SQL."""
    cleaned = re.sub(r"[^0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ\-_./ ]", "", value)
    return cleaned.replace("'", "''").strip()


def _sql_in_list(values: list[str], empty: str) -> str:
    """Arma el contenido de un IN (...) con cada valor entre comillas simples."""
    cleaned = [v for v in values if v]
    return ", ".join(f"'{v}'" for v in cleaned) if cleaned else empty


def periodo_sql(periodo: str) -> str:
    """'2026-05' pasa a '202605' (formato de per_doc en la base)."""
    return re.sub(r"\D", "", periodo or "")


def generate_queries(
    extracted: ExtractedPdfData,
    templates: tuple[SqlQueryTemplate, ...] = SQL_TEMPLATES,
) -> SqlGenerationResult:
    """Genera las consultas SQL reemplazando los marcadores con los valores de la ficha."""
    if extracted.ruc:
        ruc_used = _sanitize_sql_literal(extracted.ruc)
        ruc_source = "extracted"
        ruc_is_valid = extracted.ruc_is_valid
    else:
        ruc_used = settings.demo_ruc
        ruc_source = "demo"
        ruc_is_valid = False

    recs = [_sanitize_sql_literal(r) for r in extracted.recs]
    valores_ids = [_sanitize_sql_literal(v.nro_valor) for v in extracted.valores if v.nro_valor]
    # Sin REC / valores en la ficha se usa '0' (la consulta no devolverá nada y se marca como "no aplica")
    base_ctx = {
        "ruc": ruc_used,
        "cgb_rec": _sql_in_list(recs, empty="'0'"),
        "cgb_valores": _sql_in_list(valores_ids, empty="'0'"),
    }

    queries: list[GeneratedSqlQuery] = []
    for tpl in templates:
        if tpl.scope == "valor":
            for valor in extracted.valores or [FichaValor()]:
                queries.append(_query_for_valor(tpl, valor, base_ctx))
        else:
            needs_rec = "{cgb_rec}" in tpl.sql_template
            needs_val = "{cgb_valores}" in tpl.sql_template
            applies = bool(recs) if needs_rec else (bool(valores_ids) if needs_val else True)
            note = ""
            if needs_rec and not recs:
                note = "La ficha no trae REC: no hace falta ejecutar esta consulta."
            elif needs_val and not valores_ids:
                note = "La ficha no trae valores: no hace falta ejecutar esta consulta."
            queries.append(
                GeneratedSqlQuery(
                    id=tpl.id,
                    template_id=tpl.id,
                    code=tpl.code,
                    title=tpl.title,
                    description=tpl.description,
                    sql=tpl.sql_template.format(**base_ctx, tributo="", periodo=""),
                    applies=applies,
                    note=note,
                )
            )

    return SqlGenerationResult(
        ruc_used=ruc_used,
        ruc_source=ruc_source,
        ruc_is_valid=ruc_is_valid,
        queries=queries,
    )


def _query_for_valor(tpl: SqlQueryTemplate, valor: FichaValor, base_ctx: dict[str, str]) -> GeneratedSqlQuery:
    tributo = _sanitize_sql_literal(valor.codigo_tributo)
    periodo = _sanitize_sql_literal(periodo_sql(valor.periodo))
    missing = [name for name, val in (("tributo", tributo), ("periodo", periodo)) if not val]
    return GeneratedSqlQuery(
        id=f"{tpl.id}:{valor.nro_valor}",
        template_id=tpl.id,
        code=tpl.code,
        title=tpl.title,
        description=tpl.description,
        sql=tpl.sql_template.format(**base_ctx, tributo=tributo, periodo=periodo),
        valor=valor.nro_valor or None,
        applies=not missing,
        note=f"La ficha no trae {' ni '.join(missing)}: complete el dato en la consulta." if missing else "",
    )
