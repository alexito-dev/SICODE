"""Gradualidad - evaluación de gradualidad de multas Art. 176 num. 1 (ex GRADUALIDATOR)."""
import base64
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.templating import Jinja2Templates

from app.core.config import settings
from app.modulos.auth.dependencies import login_required

from . import processor as gp

router = APIRouter(prefix="/gradualidad", tags=["gradualidad"], dependencies=[Depends(login_required)])

templates = Jinja2Templates(directory=[
    settings.get_template_path("app/modulos/gradualidad/templates"),
    settings.get_template_path("app/modulos/inicio/templates"),
])


def _error(e: Exception):
    raise HTTPException(status_code=400, detail=str(e)) from e


async def _chaski(archivo: UploadFile):
    try:
        return gp.leer_chaski(await archivo.read(), archivo.filename or "")
    except gp.ErrorGradualidad as e:
        _error(e)
    except Exception as e:
        _error(ValueError(f"No se pudo leer el Excel de Chaski: {e}"))


@router.get("/")
async def gradualidad_home(request: Request):
    return templates.TemplateResponse("gradualidad/index.html", {"request": request})


@router.post("/api/query-valores")
async def query_valores(chaski: UploadFile = File(...)):
    """Paso 1: query de consulta de valores con las RM del Excel de Chaski."""
    df = await _chaski(chaski)
    sql = gp.query_consulta_valores(df)
    return Response(
        content=sql.encode("utf-8"),
        media_type="application/sql",
        headers={"Content-Disposition": 'attachment; filename="q_consulta_valor.sql"',
                 "X-Total-RM": str(df["RM"].nunique())},
    )


@router.post("/api/querys")
async def querys(consulta_valores: UploadFile = File(...)):
    """Paso 2: las 8 consultas por RUC a partir de consulta_valores.txt."""
    filas = gp.leer_plano(await consulta_valores.read(), gp.COLS["consulta_valores"])
    try:
        contenido, info = gp.querys_por_ruc(filas)
    except gp.ErrorGradualidad as e:
        _error(e)
    return Response(
        content=contenido,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="querys_gradualidad.zip"',
                 "X-Rucs": str(info["rucs"]),
                 "X-Periodos": f"{info['periodo_min']}-{info['periodo_max']}"},
    )


def _feriados(texto: str):
    fechas = []
    for parte in (texto or "").replace(";", ",").replace("\n", ",").split(","):
        parte = parte.strip()
        if parte:
            d = gp.parse_fecha(parte)
            if d is None:
                _error(ValueError(f"Feriado no válido: {parte}"))
            fechas.append(gp._solo_fecha(d))
    return fechas


async def _tabla_opcional(archivo: Optional[UploadFile]):
    if archivo is None or not archivo.filename:
        return None
    try:
        return gp.leer_excel(await archivo.read(), archivo.filename)
    except Exception as e:
        _error(ValueError(f"No se pudo leer {archivo.filename}: {e}"))


@router.post("/api/evaluar")
async def evaluar(
    chaski: UploadFile = File(...),
    planos: List[UploadFile] = File(...),
    ccuu: Optional[UploadFile] = File(None),
    sigad: Optional[UploadFile] = File(None),
    fecha_corte: str = Form(""),
    feriados_extra: str = Form(""),
):
    """Paso 3: evalúa la gradualidad y devuelve resumen, filas y Excel (base64)."""
    df = await _chaski(chaski)
    datos, ignorados = gp.cargar_planos([(p.filename or "", await p.read()) for p in planos])
    corte = None
    if fecha_corte:
        try:
            corte = date.fromisoformat(fecha_corte)
        except ValueError as e:
            _error(e)
    try:
        res = gp.evaluar(df, datos, ccuu=await _tabla_opcional(ccuu), sigad=await _tabla_opcional(sigad),
                         fecha_corte=corte, feriados_extra=_feriados(feriados_extra))
    except gp.ErrorGradualidad as e:
        _error(e)

    excel = gp.generar_excel(res)
    columnas = ["RUC", "Nombre", "RM", "Periodo", "Norma", "Régimen", "Monto multa", "Gradualidad %",
                "Deuda con gradualidad", "Motivo", "Alertas"]
    return {
        "status": "success",
        "planos": {k: len(v) for k, v in datos.items()},
        "faltan_opcionales": [p for p in gp.PLANOS_OPCIONALES if not datos.get(p)],
        "ignorados": ignorados,
        "resumen": res["resumen"],
        "comunicaciones": res["comunicaciones"],
        "con_alertas": res["con_alertas"],
        "no_evaluadas": res["no_evaluadas"],
        "fecha_corte": res["fecha_corte"],
        "total": len(res["filas"]),
        "filas": [{c: f[c] for c in columnas} for f in res["filas"]],
        "excel": base64.b64encode(excel).decode(),
        "excel_nombre": f"EVALUACION_GRADUALIDAD_{date.today():%Y%m%d}.xlsx",
    }
