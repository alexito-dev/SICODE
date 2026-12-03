"""Análisis de prescripción de cada valor a partir de la Ficha del Valor y de lo importado de las consultas.

Reglas (Código Tributario, TUO D.S. 133-2013-EF):

* El cómputo empieza el día siguiente de la notificación del valor (art. 44° num. 7).
* Cada acto que interrumpe el plazo (art. 45°) reinicia el cómputo desde el día siguiente:
  - solicitud de fraccionamiento (num. 2 inc. d),
  - notificación de actos de cobranza coactiva, incluido el requerimiento de pago (num. 2 inc. f).
* La prescripción procede si, a la fecha de la solicitud, ya transcurrió el plazo completo desde el
  último inicio de cómputo.

Las causales de suspensión (art. 46°: no habido, contencioso, fraccionamiento vigente...) NO se calculan:
se avisa para que el evaluador las revise.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
import re

from app.modulos.prex.utils.dates import add_years, fmt_date, parse_date

RESULTADO_PROCEDENTE = "PROCEDENTE"
RESULTADO_IMPROCEDENTE = "IMPROCEDENTE"

TIPO_INTERRUPTORIO_COACTIVA = "INTERRUPTORIO - Art. 45° Num 2 Inc f) CT"
TIPO_INTERRUPTORIO_FRACC = "INTERRUPTORIO - Art. 45° Num 2 Inc d) CT"
TIPO_SUSPENSIVO_FRACC = "SUSPENSIVO - Art. 46° Num 2 Inc d) CT (verificar vigencia)"
TIPO_SIN_NOTIFICACION = "SIN NOTIFICACIÓN - no interrumpe"


@dataclass
class Evento:
    descripcion: str
    documento: str
    fecha: date | None
    tipo: str = ""
    interrumpe: bool = False

    @property
    def fecha_texto(self) -> str:
        return fmt_date(self.fecha)


@dataclass
class AnalisisValor:
    valor: dict
    fec_notificacion: date | None = None
    inicio_computo: date | None = None  # el día siguiente a la notificación
    plazo_anios: int = 4
    ultimo_acto: date | None = None  # última interrupción (o la notificación si no hubo)
    vencimiento: date | None = None  # cuándo se cumple el plazo desde el último acto
    resultado: str = ""
    eventos: list[Evento] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def codigo_tributo_corto(codigo: str, nombre: str = "") -> str:
    """Código que va en el Word: 064101 / M6411 -> 6411 ; 060401 -> 6041 ; 010101 -> 1011."""
    m = re.fullmatch(r"M(\d{4})", (nombre or "").strip().upper())
    if m:
        return m.group(1)
    codigo = (codigo or "").strip()
    return codigo[1:4] + codigo[5] if len(codigo) == 6 and codigo.isdigit() else codigo


def periodo_barra(periodo: str) -> str:
    """'2026-05' -> '2026/05' (formato del Word)."""
    return (periodo or "").replace("-", "/")


def _dedupe(rows: list[dict], keys: tuple[str, ...]) -> list[dict]:
    seen: set[tuple] = set()
    out = []
    for r in rows:
        k = tuple(r.get(c, "") for c in keys)
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def _eventos_fraccionamiento(rows: list[dict]) -> list[Evento]:
    eventos: list[Evento] = []
    for r in _dedupe(rows, ("num_exp_fra", "fecsoli", "fechari")):
        solicitud = parse_date(r.get("fecsoli"))
        eventos.append(
            Evento("SOLICITUD DE FRACCIONAMIENTO", r.get("num_exp_fra") or "-", solicitud,
                   TIPO_INTERRUPTORIO_FRACC, interrumpe=solicitud is not None)
        )
        resolucion = parse_date(r.get("fechari"))
        if resolucion:
            eventos.append(
                Evento("RESOLUCIÓN DE FRACCIONAMIENTO", r.get("num_doc_rin") or "-", resolucion, TIPO_SUSPENSIVO_FRACC)
            )
    return eventos


def _descripcion_coactiva(row: dict, recs: set[str]) -> str:
    if row.get("num_rc") in recs:
        return "RESOLUCIÓN DE EJECUCIÓN COACTIVA"
    definicion = (row.get("def_doc") or "").strip()
    if not definicion:
        tipo = row.get("cod_tip_doc") or "sin tipo"
        return f"RESOLUCIÓN COACTIVA (tipo {tipo})"
    if definicion.lower().startswith(("resolución", "resolucion")):
        return definicion.upper()
    return f"RESOLUCIÓN COACTIVA – {definicion}"


def _eventos_coactiva(rows: list[dict], recs: set[str]) -> list[Evento]:
    eventos: list[Evento] = []
    for r in _dedupe(rows, ("num_rc",)):
        notificacion = parse_date(r.get("notifica"))
        emision = parse_date(r.get("fecha"))
        fecha = notificacion or emision
        eventos.append(
            Evento(
                _descripcion_coactiva(r, recs),
                r.get("num_rc") or "-",
                fecha,
                TIPO_INTERRUPTORIO_COACTIVA if notificacion else TIPO_SIN_NOTIFICACION,
                interrumpe=notificacion is not None,
            )
        )
    return eventos


def analizar_valor(
    valor: dict,
    *,
    fecha_solicitud: date,
    nro_expediente: str,
    plazo_anios: int = 4,
    fraccionamiento: list[dict] | None = None,
    coactiva: list[dict] | None = None,
) -> AnalisisValor:
    """Arma la línea de tiempo del valor y propone el resultado (PROCEDENTE / IMPROCEDENTE)."""
    a = AnalisisValor(valor=valor, plazo_anios=plazo_anios)
    a.fec_notificacion = parse_date(valor.get("fecha_notificacion"))

    recs = {valor["rec"]} if valor.get("rec") else set()
    eventos = _eventos_fraccionamiento(fraccionamiento or []) + _eventos_coactiva(coactiva or [], recs)
    # Solo cuentan los actos posteriores a la notificación y anteriores a la solicitud
    desde = a.fec_notificacion or date.min
    eventos = [e for e in eventos if e.fecha is None or desde <= e.fecha <= fecha_solicitud]
    eventos.sort(key=lambda e: (e.fecha or date.max, e.documento))

    cabecera: list[Evento] = [
        Evento("NOTIFICACIÓN DEL VALOR", valor.get("nro_valor", "-"), a.fec_notificacion),
    ]
    if a.fec_notificacion:
        a.inicio_computo = a.fec_notificacion + timedelta(days=1)
        cabecera.append(Evento("INICIO DEL CÓMPUTO DE PRESCRIPCIÓN", "-", a.inicio_computo))
    else:
        cabecera.append(Evento("INICIO DEL CÓMPUTO DE PRESCRIPCIÓN", "-", None))
        a.avisos.append(f"Valor {valor.get('nro_valor')}: la ficha no trae la fecha de notificación; no se puede calcular el plazo.")

    a.eventos = cabecera + eventos + [Evento("Solicitud de prescripción", nro_expediente or "[COMPLETAR]", fecha_solicitud)]

    if a.fec_notificacion:
        interrupciones = [e.fecha for e in eventos if e.interrumpe and e.fecha]
        a.ultimo_acto = max(interrupciones) if interrupciones else a.fec_notificacion
        a.vencimiento = add_years(a.ultimo_acto + timedelta(days=1), plazo_anios)
        a.resultado = RESULTADO_PROCEDENTE if fecha_solicitud >= a.vencimiento else RESULTADO_IMPROCEDENTE
        if a.resultado == RESULTADO_PROCEDENTE:
            a.avisos.append(
                f"Valor {valor.get('nro_valor')}: el plazo vencería el {fmt_date(a.vencimiento)}, pero no se evaluaron "
                "causales de suspensión (art. 46°: no habido, contencioso, fraccionamiento vigente). Verifíquelas antes de declarar PROCEDENTE."
            )
    return a
