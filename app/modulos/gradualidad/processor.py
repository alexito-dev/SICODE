"""Gradualidad Art. 176 num. 1 - lógica de GRADUALIDATOR pasada a Python.

Reemplaza la base MySQL `evaluacion_grad_007` (tablas + funciones f_*) por
cálculos en memoria. Flujo:
  1. Excel Chaski (RM)            -> query q_consulta_valor.sql para QueryTo
  2. consulta_valores.txt         -> 8 querys (RUCs y periodos) para QueryTo
  3. Planos + comunicaciones      -> evaluación y Excel de resultado
"""
from __future__ import annotations

import csv
import io
import os
import unicodedata
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

from .tablas import FERIADOS, UIT

PLANTILLAS = os.path.join(os.path.dirname(__file__), "plantillas")

# Regímenes (código de tributo en el vector fiscal)
REG_GENERAL = {"030301", "031201", "033101", "034101", "035101", "036101", "038101", "039101"}
REG_GENERAL_VECTOR = {"030301", "031201", "033101", "034101", "035101", "036101", "038101"}
REG_RER = "031101"
TRIB_RS355 = "030703"

# Formulario según tributo asociado (paso manual 4 de GRADUALIDATOR)
FORM_POR_TRIBUTO = {
    "010101": "0621",
    "052100": "0601", "053100": "0601", "030502": "0601", "052402": "0601",
    "030801": "0710",
    "030703": "0709",
    "030308": "0648",
}

DIA_CERO = date(1, 1, 1)  # QueryTo devuelve 01/01/0001 cuando el REC no está notificado

# Querys del paso 2: (archivo, tipo de periodo). "ingresos" = desde enero del año anterior.
QUERYS_RUC = [
    ("q_cas621_rs_078_2021_ingresos.sql", "ingresos"),
    ("q_cpe_nuevo.sql", "ingresos"),
    ("q_pagos_multas.sql", "periodo"),
    ("q_subsanacion.sql", "periodo"),
    ("q_vectorf_act.sql", None),
    ("q_vectorf_hist.sql", None),
    ("q_vencimientos.sql", "periodo"),
    ("q_ddp.sql", None),
]

# Columnas de cada plano (mismo orden que los LOAD DATA de GRADUALIDATOR)
COLS = {
    "consulta_valores": ["ruc", "nombre", "num_val", "fec_not_val", "per_doc", "cod_tri", "fec_emi",
                         "cod_tri_aso", "etp_alter", "mto_tri", "etapa", "saldo_valor", "num_exp_coa",
                         "fec_not_rec", "num_comunicacion", "form", "fec_comu", "fec_not_comu",
                         "inicio_plazo_subsana", "fin_plazo_subsana"],
    "pagos": ["ruc", "form", "doc_pago", "fec_pago", "periodo", "cod_tributo", "tri_aso", "mto_pago"],
    "cpe": ["num_ruc", "nombre", "cod_cpe", "num_serie_cpe", "num_cpe", "cod_tipo_cpe", "fec_emision",
            "mto_importe_total"],
    "subsanacion": ["ruc", "periodo", "rectificatoria", "formulario", "num_orden", "fecha_de_presenta"],
    "vector": ["ruc", "codtri", "fecdesde", "fechasta", "estado", "fec_exo_desde", "fec_exo_hasta", "fechaact"],
    "vencimientos": ["directorio", "ruc", "condicion", "estado", "tipo", "periodo", "venc_normal",
                     "venc_especial", "venc_final"],
    "cas621": ["ruc", "ddp_nombre", "t03rectifica", "formulario", "periodo", "num_orden", "fecha_de_pres",
               "cas_100", "cas_105", "cas_112", "cas_127", "cas_160", "cas_102", "cas_126", "cas_162", "cas_301"],
    "ddp": ["ruc", "nombre", "direccion", "directorio"],
}

# Nombre de archivo -> plano (se revisa en este orden)
CLAVES_PLANO = [
    ("consulta_valor", "consulta_valores"),
    ("pagos_multas", "pagos"),
    ("cpe", "cpe"),
    ("subsanacion", "subsanacion"),
    ("vector", "vector"),
    ("vencimiento", "vencimientos"),
    ("cas621", "cas621"),
    ("ddp", "ddp"),
]
PLANOS_REQUERIDOS = ["consulta_valores", "subsanacion", "vencimientos", "vector", "cas621"]
PLANOS_OPCIONALES = ["pagos", "cpe", "ddp"]

DMY, MDY, MDY_HMS = "%d/%m/%Y", "%m/%d/%Y", "%m/%d/%Y %H:%M:%S"


class ErrorGradualidad(ValueError):
    """Error de datos de entrada que se muestra al usuario."""


# ---------------------------------------------------------------- utilidades

def _txt(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    return str(v).strip()


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", _txt(texto)).encode("ascii", "ignore").decode()
    return " ".join(t.lower().replace(".", " ").split())


def parse_fecha(v, formato: str = DMY):
    """Convierte texto o fecha de Excel a date/datetime. Devuelve None si no se puede."""
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return v
    s = _txt(v)
    if not s:
        return None
    formatos = [formato, DMY, MDY, "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", MDY_HMS, "%d/%m/%Y %H:%M:%S"]
    for f in dict.fromkeys(formatos):
        try:
            d = datetime.strptime(s, f)
        except ValueError:
            continue
        return d if "%H" in f else d.date()
    return None


def _solo_fecha(v):
    return v.date() if isinstance(v, datetime) else v


def _num(v) -> float:
    s = _txt(v).replace(",", "")
    try:
        return float(s)
    except ValueError:
        return 0.0


def _periodo(v):
    s = _txt(v)
    try:
        return int(float(s))
    except ValueError:
        return None


def _cuota(valores) -> str:
    """Lista para IN (...) en SQL, con comillas escapadas."""
    return ",\n".join("'" + _txt(v).replace("'", "''") + "'" for v in valores)


def es_no_habil(d: date, feriados=FERIADOS) -> bool:
    return d.weekday() >= 5 or d in feriados


def suma_dias_habiles(inicio, dias: int, feriados=FERIADOS):
    """Fecha del día hábil número `dias` contado desde el día siguiente a `inicio`."""
    inicio = _solo_fecha(inicio)
    if inicio is None:
        return None
    d, contados = inicio, 0
    while contados < dias:
        d += timedelta(days=1)
        if not es_no_habil(d, feriados):
            contados += 1
    return d


def redondear(x: float) -> int:
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


# ---------------------------------------------------------------- lectura

def leer_plano(contenido: bytes, columnas: list[str]) -> list[dict]:
    """Plano de QueryTo: separado por tabulador, latin1, con fila de cabecera."""
    try:
        texto = contenido.decode("utf-8")
    except UnicodeDecodeError:
        texto = contenido.decode("latin1")
    filas = list(csv.reader(io.StringIO(texto.replace("\r\n", "\n")), delimiter="\t", quoting=csv.QUOTE_NONE))
    salida = []
    for f in filas[1:]:
        if not any(c.strip() for c in f):
            continue
        f = f + [""] * (len(columnas) - len(f))
        salida.append({c: f[i].strip() for i, c in enumerate(columnas)})
    return salida


def leer_excel(contenido: bytes, nombre: str = "") -> pd.DataFrame:
    if nombre.lower().endswith((".csv", ".txt")):
        texto = contenido.decode("utf-8", errors="replace")
        sep = "\t" if "\t" in texto.split("\n", 1)[0] else ("," if texto.count(",") > texto.count(";") else ";")
        df = pd.read_csv(io.StringIO(texto), sep=sep, dtype=str)
    else:
        df = _leer_xlsx(contenido)
    return df.fillna("")


def _leer_xlsx(contenido: bytes) -> pd.DataFrame:
    """Lee la primera hoja y se detiene tras 50 filas vacías seguidas (hay hojas con 900 mil filas en blanco)."""
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    try:
        filas, vacias, cab = [], 0, None
        for fila in wb.worksheets[0].iter_rows(values_only=True):
            if not any(c is not None and str(c).strip() != "" for c in fila):
                vacias += 1
                if vacias >= 50:
                    break
                continue
            vacias = 0
            vals = ["" if c is None else (c.strftime("%d/%m/%Y") if isinstance(c, (datetime, date)) else str(c))
                    for c in fila]
            if cab is None:
                cab = [v if v else f"col{i}" for i, v in enumerate(vals)]
            else:
                filas.append(vals + [""] * (len(cab) - len(vals)))
    finally:
        wb.close()
    if cab is None:
        raise ErrorGradualidad("El Excel está vacío.")
    return pd.DataFrame([f[: len(cab)] for f in filas], columns=cab, dtype=str)


def _columna(df: pd.DataFrame, *candidatos: str):
    mapa = {_norm(c): c for c in df.columns}
    for cand in candidatos:
        if _norm(cand) in mapa:
            return mapa[_norm(cand)]
    return None


def leer_chaski(contenido: bytes, nombre: str = "") -> pd.DataFrame:
    df = leer_excel(contenido, nombre)
    col = _columna(df, "RM", "VALOR", "NUM_VAL", "NUMERO DE RM")
    if col is None:
        raise ErrorGradualidad("El Excel no tiene la columna RM (o VALOR).")
    df = df.rename(columns={col: "RM"})
    doc = _columna(df, "DOC")
    if doc is not None and (df[doc].map(_txt).str.upper() == "RM").any():
        df = df[df[doc].map(_txt).str.upper() == "RM"]
    df["RM"] = df["RM"].map(_txt)
    df = df[df["RM"] != ""]
    if df.empty:
        raise ErrorGradualidad("El Excel de Chaski no tiene RM.")
    return df


def clasificar_plano(nombre: str):
    base = os.path.basename(nombre).lower()
    for clave, tipo in CLAVES_PLANO:
        if clave in base:
            return tipo
    return None


# ---------------------------------------------------------------- paso 1 y 2

def _plantilla(nombre: str) -> str:
    with open(os.path.join(PLANTILLAS, nombre), encoding="utf-8") as f:
        return f.read()


def query_consulta_valores(chaski: pd.DataFrame) -> str:
    rms = list(dict.fromkeys(chaski["RM"]))
    return _plantilla("q_consulta_valor.sql").replace("{VALOR}", _cuota(rms))


def querys_por_ruc(consulta_valores: list[dict]) -> tuple[bytes, dict]:
    """ZIP con las 8 consultas de QueryTo armadas con los RUC y periodos."""
    rucs = list(dict.fromkeys(r["ruc"] for r in consulta_valores if r["ruc"]))
    periodos = [p for p in (_periodo(r["per_doc"]) for r in consulta_valores) if p]
    if not rucs or not periodos:
        raise ErrorGradualidad("consulta_valores no tiene RUC o periodos.")
    minp, maxp = min(periodos), max(periodos)
    minp_ingresos = (minp // 100 - 1) * 100 + 1
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for archivo, tipo in QUERYS_RUC:
            q = _plantilla(archivo).replace("{RUCS}", _cuota(rucs))
            if tipo:
                q = q.replace("{PERMIN}", str(minp_ingresos if tipo == "ingresos" else minp))
                q = q.replace("{PERMAX}", str(maxp))
            zf.writestr(archivo, q)
    return buf.getvalue(), {"rucs": len(rucs), "periodo_min": minp, "periodo_max": maxp,
                            "periodo_min_ingresos": minp_ingresos}


# ---------------------------------------------------------------- preparación

def preparar_consulta_valores(filas: list[dict]) -> list[dict]:
    fechas = {"fec_not_val": MDY, "fec_emi": DMY, "fec_not_rec": MDY, "fec_comu": DMY, "fec_not_comu": DMY,
              "inicio_plazo_subsana": DMY, "fin_plazo_subsana": DMY}
    out = []
    for r in filas:
        r = dict(r)
        for c, fmt in fechas.items():
            r[c] = parse_fecha(r[c], fmt)
        r["per_doc"] = _periodo(r["per_doc"])
        out.append(r)
    return out


def completar_formulario(cv: list[dict]) -> None:
    for r in cv:
        if not r["form"]:
            r["form"] = FORM_POR_TRIBUTO.get(r["cod_tri_aso"], "")


def _aplicar_comunicacion(r, numero, fec_emi, fec_not, ini=None, fin=None, form=None, feriados=FERIADOS):
    r["num_comunicacion"] = numero
    r["fec_comu"] = fec_emi
    r["fec_not_comu"] = fec_not
    r["inicio_plazo_subsana"] = ini if ini is not None else suma_dias_habiles(fec_not, 1, feriados)
    r["fin_plazo_subsana"] = fin if fin is not None else suma_dias_habiles(fec_not, 3, feriados)
    if form:
        r["form"] = form


def aplicar_ccuu(cv: list[dict], df: pd.DataFrame, feriados=FERIADOS) -> int:
    """Comunicaciones del sistema de infracciones de Cuenta Única (paso manual 5)."""
    c_ruc = _columna(df, "RUC del contribuyente", "RUC")
    c_per = _columna(df, "Periodo tributario", "Periodo")
    c_tri = _columna(df, "Tributo asociado")
    c_num = _columna(df, "Nro de Comunicación", "Nro Comunicacion", "Comunicacion")
    c_emi = _columna(df, "Fecha de emisión de la Comunicación")
    c_not = _columna(df, "Fecha de notificación de la Comunicación")
    if None in (c_ruc, c_per, c_tri, c_num, c_not):
        raise ErrorGradualidad("El archivo de Cuenta Única no tiene las columnas esperadas.")
    idx = {}
    for _, f in df.iterrows():
        idx.setdefault((_txt(f[c_ruc]), _periodo(f[c_per]), _txt(f[c_tri])), f)
    n = 0
    for r in cv:
        if r["num_comunicacion"]:
            continue
        f = idx.get((r["ruc"], r["per_doc"], r["cod_tri_aso"]))
        if f is not None:
            _aplicar_comunicacion(r, _txt(f[c_num]), _solo_fecha(parse_fecha(f[c_emi])) if c_emi else None,
                                  _solo_fecha(parse_fecha(f[c_not])), feriados=feriados)
            r["origen_comunicacion"] = "CCUU"
            n += 1
    return n


def aplicar_sigad(cv: list[dict], df: pd.DataFrame) -> int:
    """Comunicaciones SIGAD (paso manual 6)."""
    c = {k: _columna(df, k) for k in ("RUC", "periodo", "codtri", "comunicacion", "form", "fec_emi", "fec_not",
                                       "fec_ini_plazo", "fec_fin_plazo")}
    if None in (c["RUC"], c["periodo"], c["codtri"], c["comunicacion"], c["fec_not"]):
        raise ErrorGradualidad("El archivo SIGAD no tiene las columnas esperadas.")
    idx = {}
    for _, f in df.iterrows():
        idx.setdefault((_txt(f[c["RUC"]]), _periodo(f[c["periodo"]]), _txt(f[c["codtri"]])), f)
    n = 0
    for r in cv:
        if r["num_comunicacion"]:
            continue
        f = idx.get((r["ruc"], r["per_doc"], r["cod_tri_aso"]))
        if f is None:
            continue

        def val(k, fila=f):
            return fila[c[k]] if c[k] else ""

        r["num_comunicacion"] = _txt(val("comunicacion"))
        r["form"] = _txt(val("form")) or r["form"]
        r["fec_comu"] = _solo_fecha(parse_fecha(val("fec_emi")))
        r["fec_not_comu"] = _solo_fecha(parse_fecha(val("fec_not")))
        r["inicio_plazo_subsana"] = _solo_fecha(parse_fecha(val("fec_ini_plazo")))
        r["fin_plazo_subsana"] = _solo_fecha(parse_fecha(val("fec_fin_plazo")))
        r["origen_comunicacion"] = "SIGAD"
        n += 1
    return n


class Fuentes:
    """Índices en memoria de los planos (equivale a las tablas MySQL)."""

    def __init__(self, planos: dict[str, list[dict]]):
        # subsanacion: primera presentación por ruc, periodo, formulario
        self.subsanacion = {}
        for r in planos.get("subsanacion", []):
            fp = parse_fecha(r["fecha_de_presenta"], MDY_HMS)
            if fp is None:
                continue
            k = (r["ruc"], _periodo(r["periodo"]), r["formulario"])
            if k not in self.subsanacion or fp < self.subsanacion[k]["fecha"]:
                self.subsanacion[k] = {"formulario": r["formulario"], "num_orden": r["num_orden"], "fecha": fp}

        # vencimientos: mayor venc_final por ruc, periodo
        self.vencimientos = {}
        for r in planos.get("vencimientos", []):
            vf = parse_fecha(r["venc_final"], DMY)
            k = (r["ruc"], _periodo(r["periodo"]))
            if vf and (k not in self.vencimientos or vf > self.vencimientos[k]):
                self.vencimientos[k] = _solo_fecha(vf)

        # vector fiscal: tramos de régimen por ruc
        self.vector = defaultdict(list)
        for r in planos.get("vector", []):
            d, h = _solo_fecha(parse_fecha(r["fecdesde"], DMY)), _solo_fecha(parse_fecha(r["fechasta"], DMY))
            if d and h:
                self.vector[r["ruc"]].append((r["codtri"], d, h))

        # cas621: última presentación por ruc, formulario, periodo
        ult = {}
        for r in planos.get("cas621", []):
            fp = parse_fecha(r["fecha_de_pres"], MDY_HMS)
            if fp is None:
                continue
            k = (r["ruc"], r["formulario"], _periodo(r["periodo"]))
            if k not in ult or fp > ult[k][0]:
                ult[k] = (fp, [r])
            elif fp == ult[k][0]:
                ult[k][1].append(r)
        self.cas621 = defaultdict(list)
        for (ruc, _f, per), (fp, filas) in ult.items():
            for r in filas:
                suma = sum(_num(r[c]) for c in ("cas_100", "cas_105", "cas_112", "cas_127", "cas_160"))
                resta = sum(_num(r[c]) for c in ("cas_102", "cas_126", "cas_162"))
                self.cas621[ruc].append({"periodo": per, "fecha": fp, "neto": suma - resta,
                                         "c301": _num(r["cas_301"])})

        # cpe: ingreso por ruc y año
        self.cpe = defaultdict(float)
        for r in planos.get("cpe", []):
            fe = _solo_fecha(parse_fecha(r["fec_emision"], DMY))
            if fe:
                self.cpe[(r["num_ruc"], fe.year)] += _num(r["mto_importe_total"])

        # pagos por ruc, periodo, tributo
        self.pagos = defaultdict(list)
        for r in planos.get("pagos", []):
            self.pagos[(r["ruc"], _periodo(r["periodo"]), r["cod_tributo"])].append(r)

        self.ddp = {r["ruc"]: r for r in planos.get("ddp", [])}

    # --- funciones f_* de GRADUALIDATOR

    def fecha_infraccion(self, ruc, periodo):
        v = self.vencimientos.get((ruc, periodo))
        return v + timedelta(days=1) if v else None

    def regimen(self, ruc, fecha_infr):
        """f_trib_fec_infra: General > RER > NRUS (041*) > TABLA2."""
        if fecha_infr is None:
            return "TABLA2"
        vigentes = [c for c, d, h in self.vector.get(ruc, []) if d <= fecha_infr <= h]
        for criterio in (lambda c: c in REG_GENERAL_VECTOR, lambda c: c == REG_RER, lambda c: c.startswith("041")):
            for c in vigentes:
                if criterio(c):
                    return c
        return "TABLA2"

    def ingreso_cas(self, ruc, periodo, fec_sub):
        """Ingreso del año anterior declarado hasta la subsanación: mayor entre casillas y 301."""
        if fec_sub is None or periodo is None:
            return 0.0
        anio = periodo // 100 - 1
        filas = [x for x in self.cas621.get(ruc, [])
                 if x["periodo"] and x["periodo"] // 100 == anio and x["fecha"] <= fec_sub]
        if not filas:
            return 0.0
        neto, c301 = sum(x["neto"] for x in filas), sum(x["c301"] for x in filas)
        return neto if neto >= c301 else c301

    def ingreso_cpe(self, ruc, periodo):
        return round(self.cpe.get((ruc, periodo // 100 - 1), 0.0)) if periodo else 0


def xuit(periodo, factor):
    uit = UIT.get(periodo // 100 - 1) if periodo else None
    return uit * factor if uit else None


# ---------------------------------------------------------------- regla

def _por_plazo(fec_pres, x7mo, x120avo, pct_7mo, pct_120avo):
    if x7mo is None:
        return pct_7mo, "Sin reclamo"
    if fec_pres <= x7mo:
        return pct_7mo, "Subsanó hasta el 7mo día hábil del reclamo"
    if pct_120avo is not None and x120avo is not None and fec_pres <= x120avo:
        return pct_120avo, "Subsanó hasta el 120avo día hábil del reclamo"
    return 0, "Regulariza fuera del plazo de gradualidad"


def gradualidad_355(fec_pres, fec_not_comu, x7mo, x120avo):
    """f_gradualidad_inicial_355 (tributo asociado 030703)."""
    if fec_pres is None:
        return 0, "No regulariza"
    if fec_not_comu is None or fec_pres <= fec_not_comu:
        return 100, "Subsanó antes de la notificación de la comunicación"
    return _por_plazo(fec_pres, x7mo, x120avo, 98, 96)


def cumple_rs007(regimen, ingreso, uit150, sub_form):
    """f_cumple_RS007. Devuelve (cumple, motivos de no cumplir)."""
    motivos = []
    if regimen not in REG_GENERAL and regimen != REG_RER:
        motivos.append(f"Régimen {regimen} no es General ni RER")
    if uit150 is None:
        motivos.append("Sin UIT del año anterior")
    elif ingreso > uit150:
        motivos.append("Ingreso mayor a 150 UIT")
    if not sub_form:
        motivos.append("No subsanó")
    return not motivos, motivos


def gradualidad_007(regimen, ingreso, uit19, uit150, sub_form, fec_pres, fec_not_comu, x7mo, x120avo):
    """f_gradualidad_inicial (RS 007)."""
    ok, motivos = cumple_rs007(regimen, ingreso, uit150, sub_form)
    if not ok:
        return 0, "No cumple RS 007: " + "; ".join(motivos)
    if fec_not_comu is None or fec_pres <= fec_not_comu:
        return 100, "Subsanó antes de la notificación de la comunicación"
    if ingreso <= uit19:
        return _por_plazo(fec_pres, x7mo, x120avo, 98, 96)
    if ingreso <= uit150:
        return _por_plazo(fec_pres, x7mo, x120avo, 90, None)
    return 0, "Mayor a 150 UIT"


def plazo_reclamo(num_exp_coa, fec_not_rec, dias, fecha_corte, feriados=FERIADOS):
    """7mo / 120avo día hábil desde la notificación del REC. Sin REC: None."""
    if _txt(num_exp_coa) in ("", "0"):
        return None
    if fec_not_rec is None:
        return None
    if _solo_fecha(fec_not_rec) == DIA_CERO:
        return fecha_corte  # REC sin notificar: se usa la fecha de evaluación
    return suma_dias_habiles(fec_not_rec, dias, feriados)


def evaluar_fila(r: dict, fx: Fuentes, fecha_corte: date, feriados=FERIADOS) -> dict:
    per = r["per_doc"]
    sub = fx.subsanacion.get((r["ruc"], per, r["form"]))
    sub_form = sub["formulario"] if sub else None
    sub_fecha = sub["fecha"] if sub else None
    fec_pres = _solo_fecha(sub_fecha)

    x7mo = plazo_reclamo(r["num_exp_coa"], r["fec_not_rec"], 7, fecha_corte, feriados)
    x120 = plazo_reclamo(r["num_exp_coa"], r["fec_not_rec"], 120, fecha_corte, feriados)
    finfr = fx.fecha_infraccion(r["ruc"], per)
    reg = fx.regimen(r["ruc"], finfr)
    ing_cas = fx.ingreso_cas(r["ruc"], per, sub_fecha)
    ing_cpe = fx.ingreso_cpe(r["ruc"], per)
    u19, u150 = xuit(per, 19), xuit(per, 150)

    if r["cod_tri_aso"] == TRIB_RS355:
        norma = "RS_355"
        pct, motivo = gradualidad_355(fec_pres, r["fec_not_comu"], x7mo, x120)
        rs007 = ""
    else:
        norma = "RS_007"
        rs007 = "SI" if cumple_rs007(reg, ing_cas, u150, sub_form)[0] else "NO"
        pct, motivo = gradualidad_007(reg, ing_cas, u19, u150, sub_form, fec_pres, r["fec_not_comu"], x7mo, x120)

    pagos = fx.pagos.get((r["ruc"], per, r["cod_tri"]), [])
    fpagos = [f for f in (_solo_fecha(parse_fecha(p["fec_pago"], DMY)) for p in pagos) if f]
    mto = _num(r["mto_tri"])

    alertas = []
    if finfr is None:
        alertas.append("Sin vencimiento")
    if u150 is None:
        alertas.append("Sin UIT")
    if not r["num_comunicacion"]:
        alertas.append("Sin comunicación: verificar si se emitió con gradualidad")
    if not r["form"]:
        alertas.append("Formulario por revisar")
    if sub_form and ing_cas == 0 and norma == "RS_007":
        alertas.append("Sin declaración de ingresos del año anterior")
    if pct > 0 and not pagos:
        alertas.append("Sin pagos registrados")
    ddp = fx.ddp.get(r["ruc"])
    if ddp is None:
        alertas.append("Sin datos DDP")

    return {
        "RUC": r["ruc"], "Nombre": r["nombre"], "RM": r["num_val"], "Fec. notif. RM": r["fec_not_val"],
        "Periodo": per, "Cod. tributo": r["cod_tri"], "Fec. emisión": r["fec_emi"],
        "Tributo asociado": r["cod_tri_aso"], "Etapa alterna": r["etp_alter"], "Monto multa": mto,
        "Etapa": r["etapa"], "Saldo valor": r["saldo_valor"], "Expediente REC": r["num_exp_coa"],
        "Fec. notif. REC": r["fec_not_rec"], "Comunicación": r["num_comunicacion"],
        "Origen comunicación": r.get("origen_comunicacion", "") or ("RSIRAT" if r["num_comunicacion"] else ""),
        "Formulario": r["form"], "Fec. comunicación": r["fec_comu"], "Fec. notif. comunicación": r["fec_not_comu"],
        "Inicio plazo subsana": r["inicio_plazo_subsana"], "Fin plazo subsana": r["fin_plazo_subsana"],
        "Subs. formulario": sub_form or "", "Subs. N. orden": sub["num_orden"] if sub else "",
        "Subs. fecha": sub_fecha, "7mo día hábil": x7mo, "120avo día hábil": x120,
        "Fecha infracción": finfr, "Régimen": reg, "Ingreso CAS": ing_cas, "Ingreso CPE": ing_cpe,
        "19 UIT": u19, "150 UIT": u150,
        "Pagos": " ".join(f"[F:{p['form']}-{p['doc_pago']}-S/ {p['mto_pago']} ({p['fec_pago']})]" for p in pagos),
        "Monto pagado": round(sum(_num(p["mto_pago"]) for p in pagos), 2) if pagos else None,
        "Primer pago": min(fpagos) if fpagos else None, "Último pago": max(fpagos) if fpagos else None,
        "Norma": norma, "Cumple RS007": rs007, "Gradualidad %": pct, "Motivo": motivo,
        "Deuda con gradualidad": redondear(mto * (1 - pct / 100)),
        "Dirección": ddp["direccion"] if ddp else "",
        "Alertas": "; ".join(alertas),
    }


# ---------------------------------------------------------------- proceso completo

def cargar_planos(archivos: list[tuple[str, bytes]]) -> tuple[dict, list[str]]:
    planos, ignorados = defaultdict(list), []
    for nombre, contenido in archivos:
        tipo = clasificar_plano(nombre)
        if tipo is None:
            ignorados.append(nombre)
            continue
        planos[tipo].extend(leer_plano(contenido, COLS[tipo]))
    return dict(planos), ignorados


def evaluar(chaski: pd.DataFrame, planos: dict, ccuu: pd.DataFrame | None = None,
            sigad: pd.DataFrame | None = None, fecha_corte: date | None = None,
            feriados_extra=()) -> dict:
    faltan = [p for p in PLANOS_REQUERIDOS if not planos.get(p)]
    if faltan:
        raise ErrorGradualidad("Faltan planos: " + ", ".join(faltan))
    fecha_corte = fecha_corte or date.today()
    feriados = FERIADOS | frozenset(feriados_extra)

    cv = preparar_consulta_valores(planos["consulta_valores"])
    completar_formulario(cv)
    n_ccuu = aplicar_ccuu(cv, ccuu, feriados) if ccuu is not None else 0
    n_sigad = aplicar_sigad(cv, sigad) if sigad is not None else 0

    fx = Fuentes(planos)
    chaski_rm = chaski.drop_duplicates("RM").set_index("RM")
    c_exp = _columna(chaski, "expediente")
    c_asu = _columna(chaski, "asunto")
    c_res = _columna(chaski, "respuesta")

    filas, vistos = [], set()
    for r in cv:
        fila = evaluar_fila(r, fx, fecha_corte, feriados)
        ch = chaski_rm.loc[r["num_val"]] if r["num_val"] in chaski_rm.index else None
        fila["Expediente Chaski"] = _txt(ch[c_exp]) if ch is not None and c_exp else ""
        fila["Asunto"] = _txt(ch[c_asu]) if ch is not None and c_asu else ""
        fila["Respuesta"] = _txt(ch[c_res]) if ch is not None and c_res else ""
        if ch is None:
            fila["Alertas"] = "; ".join(x for x in (fila["Alertas"], "RM no está en el Excel de Chaski") if x)
        filas.append(fila)
        vistos.add(r["num_val"])

    no_evaluadas = [{"RM": rm, "Motivo": "RM sin datos en consulta_valores"}
                    for rm in chaski_rm.index if rm not in vistos]

    resumen = defaultdict(lambda: {"cantidad": 0, "monto": 0.0, "deuda": 0})
    for f in filas:
        g = resumen[f["Gradualidad %"]]
        g["cantidad"] += 1
        g["monto"] += f["Monto multa"]
        g["deuda"] += f["Deuda con gradualidad"]
    resumen = [{"gradualidad": k, **v, "monto": round(v["monto"], 2)}
               for k, v in sorted(resumen.items(), reverse=True)]

    return {"filas": filas, "no_evaluadas": no_evaluadas, "resumen": resumen,
            "comunicaciones": {"ccuu": n_ccuu, "sigad": n_sigad,
                               "sin_comunicacion": sum(1 for r in cv if not r["num_comunicacion"])},
            "con_alertas": sum(1 for f in filas if f["Alertas"]),
            "fecha_corte": fecha_corte.isoformat()}


def generar_excel(resultado: dict) -> bytes:
    from openpyxl.styles import Font, PatternFill

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame(resultado["filas"]).to_excel(xw, sheet_name="Evaluacion", index=False)
        pd.DataFrame(resultado["resumen"]).rename(columns={
            "gradualidad": "Gradualidad %", "cantidad": "Cantidad", "monto": "Monto multas",
            "deuda": "Deuda con gradualidad"}).to_excel(xw, sheet_name="Resumen", index=False)
        pd.DataFrame(resultado["no_evaluadas"], columns=["RM", "Motivo"]).to_excel(
            xw, sheet_name="No evaluadas", index=False)
        for ws in xw.book.worksheets:
            ws.freeze_panes = "A2"
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="1F4E78")
            for col in ws.columns:
                ancho = max(len(_txt(c.value)) for c in list(col)[:200])
                ws.column_dimensions[col[0].column_letter].width = min(max(ancho + 2, 10), 50)
            for fila in ws.iter_rows(min_row=2):
                for c in fila:
                    if isinstance(c.value, datetime):
                        c.number_format = "dd/mm/yyyy hh:mm"
                    elif isinstance(c.value, date):
                        c.number_format = "dd/mm/yyyy"
    return buf.getvalue()
