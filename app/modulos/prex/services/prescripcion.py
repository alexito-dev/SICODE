"""Orquesta el flujo de PREX: ficha (PDF) -> consultas -> resultados importados -> análisis -> Word."""
from dataclasses import dataclass
import hashlib
from pathlib import Path

from app.modulos.prex.core.config import Settings
from app.modulos.prex.db.store import ESTADO_COMPLETADO, ESTADO_PENDIENTE, ESTADO_VACIO, Store
from app.modulos.prex.pdf.extractor import ExtractedPdfData, FichaValor, extract_from_pdf_bytes
from app.modulos.prex.services.analisis import AnalisisValor, analizar_valor, codigo_tributo_corto
from app.modulos.prex.services.importer import read_table, rows_for_template
from app.modulos.prex.services.padron import PadronClient, PadronError
from app.modulos.prex.services.word import (
    ResolucionParams,
    ensure_templates,
    generate_resolucion,
    resolve_template,
)
from app.modulos.prex.sql.generator import COACTIVA_ID, GeneratedSqlQuery, generate_queries
from app.modulos.prex.sql.templates import TEMPLATES_BY_ID
from app.modulos.prex.utils.addresses import format_domicilio
from app.modulos.prex.utils.dates import fmt_date
from app.modulos.prex.utils.filenames import sanitize_filename

ESTADO_NO_APLICA = "no_aplica"


class FichaNotFoundError(LookupError):
    pass


class QueryNotFoundError(LookupError):
    pass


@dataclass
class GenerationOutput:
    path: Path
    avisos: list[str]
    analisis: list[AnalisisValor]
    resultados: list[str]


def _campo(clave: str, etiqueta: str, valor: str, nota: str = "") -> dict:
    valor = (valor or "").strip()
    return {
        "clave": clave,
        "etiqueta": etiqueta,
        "valor": valor,
        "estado": ESTADO_COMPLETADO if valor else ESTADO_VACIO,
        "nota": nota if not valor else "",
    }


def _con_nombre(codigo: str, nombre: str) -> str:
    return f"{codigo} {nombre}".strip()


class PrexService:
    def __init__(self, settings: Settings, store: Store, padron: PadronClient):
        self.settings = settings
        self.store = store
        self.padron = padron
        ensure_templates(settings.templates_dir, settings.bundled_templates_dir)

    # ── Carga de la ficha ─────────────────────────────────────────────────────────────────

    def process_pdf(self, content: bytes, filename: str) -> tuple[int, str]:
        """Lee el PDF, lo guarda en la base y consulta el domicilio. Devuelve (id de la ficha, mensaje del domicilio)."""
        extracted = extract_from_pdf_bytes(content, filename)
        ficha_id = self.store.save_ficha(hashlib.sha256(content).hexdigest(), filename, extracted.to_dict())
        return ficha_id, self.completar_domicilio(ficha_id)

    def completar_domicilio(self, ficha_id: int, force: bool = False) -> str:
        """Busca el domicilio fiscal del RUC en el padrón (igual que RIbot). Devuelve un mensaje si no se pudo."""
        ficha = self._ficha(ficha_id)
        if ficha.get("domicilio") and not force:
            return ""
        if not ficha.get("ruc"):
            return "La ficha no trae RUC: no se pudo consultar el domicilio fiscal."
        try:
            registro = self.padron.consultar(ficha["ruc"])
        except PadronError as exc:
            return f"No se pudo consultar el domicilio en el padrón SUNAT: {exc}."
        if not registro.domicilio:
            return "El padrón SUNAT no devolvió domicilio para este RUC."
        self.store.set_domicilio(ficha_id, format_domicilio(registro.domicilio))
        return ""

    def set_domicilio(self, ficha_id: int, domicilio: str) -> None:
        self._ficha(ficha_id)
        self.store.set_domicilio(ficha_id, domicilio.strip())

    # ── Vista de la ficha (resumen + consultas + estado de cada una) ──────────────────────

    def _ficha(self, ficha_id: int) -> dict:
        ficha = self.store.get_ficha(ficha_id)
        if not ficha:
            raise FichaNotFoundError(f"No existe la ficha {ficha_id}.")
        return ficha

    def _extracted(self, ficha: dict) -> ExtractedPdfData:
        return ExtractedPdfData.from_dict(ficha["datos"])

    def view(self, ficha_id: int, domicilio_mensaje: str = "") -> dict:
        ficha = self._ficha(ficha_id)
        data = self._extracted(ficha)
        generated = generate_queries(data)
        datasets = self.store.get_datasets(ficha_id)

        queries = []
        for q in generated.queries:
            ds = datasets.get(q.id)
            estado = ESTADO_NO_APLICA if not q.applies else (ds["estado"] if ds else ESTADO_PENDIENTE)
            queries.append(
                {
                    "id": q.id,
                    "template_id": q.template_id,
                    "code": q.code,
                    "title": q.title,
                    "description": q.description,
                    "sql": q.sql,
                    "valor": q.valor,
                    "note": q.note,
                    "estado": estado,
                    "filas": ds["filas"] if ds else 0,
                    "importado": ds["importado"] if ds else None,
                    "origen": ds["origen"] if ds else "",
                    "columnas": list(TEMPLATES_BY_ID[q.template_id].import_columns),
                }
            )
        aplicables = [q for q in queries if q["estado"] != ESTADO_NO_APLICA]
        progreso = {
            "total": len(aplicables),
            "completadas": sum(q["estado"] == ESTADO_COMPLETADO for q in aplicables),
            "vacias": sum(q["estado"] == ESTADO_VACIO for q in aplicables),
            "pendientes": sum(q["estado"] == ESTADO_PENDIENTE for q in aplicables),
        }

        valores = [self._view_valor(v) for v in data.valores]
        domicilio = ficha.get("domicilio") or ""
        return {
            "ficha_id": ficha_id,
            "filename": ficha["archivo"],
            "page_count": data.page_count,
            "ruc_used": generated.ruc_used,
            "ruc_source": generated.ruc_source,
            "ruc_is_valid": generated.ruc_is_valid,
            "warnings": data.warnings,
            "generales": [
                _campo("intendencia", "Intendencia", data.intendencia or ""),
                _campo("ruc", "RUC", data.ruc or ""),
                _campo("razon_social", "Razón social", data.razon_social or ""),
                {
                    **_campo("domicilio", "Domicilio fiscal (padrón SUNAT)", domicilio, domicilio_mensaje or "Aún no consultado"),
                },
            ],
            "valores": valores,
            "queries": queries,
            "progreso": progreso,
        }

    @staticmethod
    def _view_valor(v: FichaValor) -> dict:
        return {
            "nro_valor": v.nro_valor,
            "campos": [
                _campo("nro_valor", "Valor", v.nro_valor),
                _campo("tipo_valor", "Tipo de valor", v.tipo_valor),
                _campo("periodo", "Periodo", v.periodo),
                _campo("rec", "REC", v.rec, "La ficha no trae REC"),
                _campo("tributo", "Tributo", _con_nombre(v.codigo_tributo, v.nombre_tributo)),
                _campo("inicio_interes", "Inicio de interés", v.inicio_interes),
                _campo(
                    "tributo_asociado",
                    "Tributo asociado",
                    _con_nombre(v.tributo_asociado, v.nombre_tributo_asociado),
                    "La ficha no trae tributo asociado",
                ),
                _campo("fecha_notificacion", "Notificación", v.fecha_notificacion),
                _campo("saldo_total", "Saldo total", v.saldo_total),
            ],
            "codigo_word": codigo_tributo_corto(v.codigo_tributo, v.nombre_tributo),
            "etapas": [
                {
                    "descripcion": e.descripcion,
                    "inicio": e.inicio,
                    "fin": e.fin,
                    "dias": e.dias,
                    "doc_inicio": e.doc_inicio,
                    "doc_fin": e.doc_fin,
                }
                for e in v.etapas
            ],
            "etapas_estado": ESTADO_COMPLETADO if v.etapas else ESTADO_VACIO,
        }

    def list_fichas(self) -> list[dict]:
        return self.store.list_fichas()

    def delete_ficha(self, ficha_id: int) -> None:
        if not self.store.delete_ficha(ficha_id):
            raise FichaNotFoundError(f"No existe la ficha {ficha_id}.")

    # ── Importación del resultado de una consulta ─────────────────────────────────────────

    def _query(self, ficha_id: int, clave: str) -> GeneratedSqlQuery:
        data = self._extracted(self._ficha(ficha_id))
        for q in generate_queries(data).queries:
            if q.id == clave:
                return q
        raise QueryNotFoundError(f"La ficha no tiene la consulta '{clave}'.")

    def import_dataset(
        self, ficha_id: int, clave: str, *, content: bytes = b"", filename: str = "", empty: bool = False
    ) -> None:
        """Guarda el resultado de una consulta (archivo o texto pegado). `empty` marca "sin resultados"."""
        query = self._query(ficha_id, clave)
        template = TEMPLATES_BY_ID[query.template_id]
        if empty:
            rows: list[dict] = []
        else:
            table = read_table(content, filename)
            rows = rows_for_template(table, template, self.settings.max_import_rows)
        origen = filename or ("pegado" if content else "sin resultados")
        self.store.save_dataset(ficha_id, clave, rows, origen)

    def clear_dataset(self, ficha_id: int, clave: str) -> None:
        self._query(ficha_id, clave)  # valida que exista en la ficha
        self.store.delete_dataset(ficha_id, clave)

    # ── Análisis y Word ───────────────────────────────────────────────────────────────────

    def analizar(self, ficha_id: int, params: ResolucionParams) -> tuple[list[AnalisisValor], list[str]]:
        ficha = self._ficha(ficha_id)
        data = self._extracted(ficha)
        datasets = self.store.get_datasets(ficha_id)
        avisos: list[str] = []

        coactiva = self.store.get_rows(ficha_id, COACTIVA_ID)
        if len(data.recs) > 1:
            avisos.append(
                "La ficha tiene más de un REC: los eventos coactivos se muestran en todos los valores que tienen REC; revíselos."
            )
        resultado: list[AnalisisValor] = []
        for v in data.valores:
            clave = f"fraccionamiento:{v.nro_valor}"
            if clave not in datasets:
                avisos.append(f"Valor {v.nro_valor}: falta importar {TEMPLATES_BY_ID['fraccionamiento'].code} (fraccionamiento); no se consideró.")
            resultado.append(
                analizar_valor(
                    v.to_dict(),
                    fecha_solicitud=params.fecha_expediente,
                    nro_expediente=params.nro_expediente,
                    plazo_anios=params.plazo_anios,
                    fraccionamiento=self.store.get_rows(ficha_id, clave),
                    coactiva=coactiva if v.rec else [],
                )
            )
        if data.recs and COACTIVA_ID not in datasets:
            avisos.append(f"Falta importar {TEMPLATES_BY_ID['coactiva'].code} (coactiva); los eventos de cobranza coactiva no se consideraron.")
        return resultado, avisos

    def generar(self, ficha_id: int, params: ResolucionParams) -> GenerationOutput:
        ficha = self._ficha(ficha_id)
        analisis, avisos_datos = self.analizar(ficha_id, params)
        if not analisis:
            raise ValueError("La ficha no tiene valores para analizar.")

        template = resolve_template(self.settings.templates_dir)
        ficha_word = {**ficha["datos"], "domicilio": ficha.get("domicilio") or ""}
        nombre = "_".join(
            [
                sanitize_filename(ficha_word.get("ruc"), "SIN_RUC"),
                sanitize_filename(params.nro_resolucion, "SIN_NRO"),
                sanitize_filename(ficha_word.get("razon_social"), "SIN_NOMBRE"),
            ]
        )
        out = self.settings.output_dir / str(ficha_id) / f"{nombre}_prescripcion.docx"
        avisos = generate_resolucion(
            ficha=ficha_word, analisis=analisis, params=params, template_path=template, output_path=out
        )
        avisos = list(dict.fromkeys(avisos_datos + avisos))
        resultados = [params.resultado or a.resultado or "" for a in analisis]
        self.store.log_resolucion(
            ficha_id,
            out.name,
            params.nro_resolucion,
            {
                "nro_expediente": params.nro_expediente,
                "fecha_expediente": fmt_date(params.fecha_expediente),
                "fecha_resolucion": fmt_date(params.fecha_resolucion),
                "plazo_anios": params.plazo_anios,
                "resultado": params.resultado,
            },
        )
        return GenerationOutput(path=out, avisos=avisos, analisis=analisis, resultados=resultados)

