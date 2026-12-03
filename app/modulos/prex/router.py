"""Router de PREX integrado en SICODE (página principal + API REST)."""

from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from app.core.config import settings as sicode_settings
from app.modulos.auth.dependencies import login_required
from app.modulos.prex.core.config import settings
from app.modulos.prex.db.store import Store
from app.modulos.prex.services.analisis import AnalisisValor
from app.modulos.prex.services.importer import ImportDataError
from app.modulos.prex.services.padron import PadronClient
from app.modulos.prex.services.prescripcion import FichaNotFoundError, PrexService, QueryNotFoundError
from app.modulos.prex.services.word import ResolucionParams, TemplateNotFoundError
from app.modulos.prex.utils.dates import fmt_date, parse_date

router = APIRouter(prefix="/prex", tags=["prex"], dependencies=[Depends(login_required)])

templates_dir = sicode_settings.get_template_path("app/modulos/prex/templates")
templates_base = sicode_settings.get_template_path("app/modulos/inicio/templates")
templates_global = sicode_settings.get_template_path("app/templates")
templates = Jinja2Templates(directory=[templates_dir, templates_base, templates_global])

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

_service_cache: dict[Path, PrexService] = {}


def get_service() -> PrexService:
    db_path = settings.db_path
    if db_path not in _service_cache:
        padron = PadronClient(
            settings.padron_url,
            timeout=settings.padron_timeout_seconds,
            enabled=settings.padron_enabled,
        )
        _service_cache[db_path] = PrexService(settings, Store(db_path), padron)
    return _service_cache[db_path]


class ResolucionIn(BaseModel):
    nro_resolucion: str = Field(default="", max_length=40)
    nro_expediente: str = Field(default="", max_length=60)
    fecha_expediente: str = Field(description="Fecha de la solicitud (dd/mm/aaaa o aaaa-mm-dd)")
    fecha_resolucion: str | None = Field(default=None, description="Por defecto, hoy")
    plazo_anios: int = Field(default=4, ge=1, le=10)
    resultado: str | None = Field(default=None, description="PROCEDENTE o IMPROCEDENTE para forzar el resultado")


class DomicilioIn(BaseModel):
    domicilio: str = Field(max_length=300)


def _params(body: ResolucionIn) -> ResolucionParams:
    fecha_exp = parse_date(body.fecha_expediente)
    if fecha_exp is None:
        raise HTTPException(status_code=400, detail="La fecha del expediente no es válida (use dd/mm/aaaa).")
    fecha_res = parse_date(body.fecha_resolucion) if body.fecha_resolucion else date.today()
    if fecha_res is None:
        raise HTTPException(status_code=400, detail="La fecha de la resolución no es válida (use dd/mm/aaaa).")
    resultado = (body.resultado or "").strip().upper() or None
    if resultado not in (None, "PROCEDENTE", "IMPROCEDENTE"):
        raise HTTPException(status_code=400, detail="El resultado debe ser PROCEDENTE o IMPROCEDENTE.")
    return ResolucionParams(
        nro_resolucion=body.nro_resolucion.strip(),
        nro_expediente=body.nro_expediente.strip(),
        fecha_expediente=fecha_exp,
        fecha_resolucion=fecha_res,
        plazo_anios=body.plazo_anios,
        resultado=resultado,
    )


def _analisis_json(items: list[AnalisisValor], forzado: str | None) -> list[dict]:
    return [
        {
            "nro_valor": a.valor.get("nro_valor"),
            "fec_notificacion": fmt_date(a.fec_notificacion),
            "inicio_computo": fmt_date(a.inicio_computo),
            "ultimo_acto": fmt_date(a.ultimo_acto),
            "vencimiento": fmt_date(a.vencimiento),
            "plazo_anios": a.plazo_anios,
            "resultado_propuesto": a.resultado,
            "resultado": forzado or a.resultado,
            "eventos": [
                {"descripcion": e.descripcion, "documento": e.documento, "fecha": e.fecha_texto, "tipo": e.tipo}
                for e in a.eventos
            ],
        }
        for a in items
    ]


@router.get("/", response_class=HTMLResponse)
async def prex_home(request: Request):
    return templates.TemplateResponse("prex/index.html", {"request": request})


@router.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name, "version": settings.version}


@router.post("/api/process-pdf")
async def process_pdf(file: UploadFile = File(...), service: PrexService = Depends(get_service)) -> dict:
    filename = file.filename or "documento.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="El archivo debe tener extensión .pdf.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo PDF está vacío.")
    if len(content) > settings.max_pdf_size_bytes:
        raise HTTPException(status_code=413, detail="El archivo supera el límite máximo permitido (20 MB).")
    if not content.lstrip().startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="El archivo no parece ser un PDF válido.")

    ficha_id, domicilio_msg = service.process_pdf(content, filename)
    return service.view(ficha_id, domicilio_msg)


@router.get("/api/fichas")
def list_fichas(service: PrexService = Depends(get_service)) -> list[dict]:
    return service.list_fichas()


@router.get("/api/fichas/{ficha_id}")
def get_ficha(ficha_id: int, service: PrexService = Depends(get_service)) -> dict:
    try:
        return service.view(ficha_id)
    except FichaNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/api/fichas/{ficha_id}", status_code=204)
def delete_ficha(ficha_id: int, service: PrexService = Depends(get_service)) -> None:
    try:
        service.delete_ficha(ficha_id)
    except FichaNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/fichas/{ficha_id}/domicilio/consultar")
def consultar_domicilio(ficha_id: int, service: PrexService = Depends(get_service)) -> dict:
    try:
        mensaje = service.completar_domicilio(ficha_id, force=True)
        return service.view(ficha_id, mensaje)
    except FichaNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/api/fichas/{ficha_id}/domicilio")
def set_domicilio(ficha_id: int, body: DomicilioIn, service: PrexService = Depends(get_service)) -> dict:
    try:
        service.set_domicilio(ficha_id, body.domicilio)
        return service.view(ficha_id)
    except FichaNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/fichas/{ficha_id}/datasets/{clave}")
async def import_dataset(
    ficha_id: int,
    clave: str,
    file: UploadFile | None = File(default=None),
    texto: str = Form(default=""),
    vacio: bool = Form(default=False),
    service: PrexService = Depends(get_service),
) -> dict:
    content, filename = b"", ""
    if file is not None:
        content = await file.read(settings.max_import_bytes + 1)
        filename = file.filename or ""
        if len(content) > settings.max_import_bytes:
            raise HTTPException(status_code=413, detail="El archivo supera el límite de 10 MB.")
    elif texto.strip():
        content = texto.encode("utf-8")
    elif not vacio:
        raise HTTPException(status_code=400, detail="Adjunte un archivo, pegue el resultado o marque «sin resultados».")

    try:
        service.import_dataset(ficha_id, clave, content=content, filename=filename, empty=vacio)
        return service.view(ficha_id)
    except (FichaNotFoundError, QueryNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ImportDataError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/api/fichas/{ficha_id}/datasets/{clave}")
def clear_dataset(ficha_id: int, clave: str, service: PrexService = Depends(get_service)) -> dict:
    try:
        service.clear_dataset(ficha_id, clave)
        return service.view(ficha_id)
    except (FichaNotFoundError, QueryNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/fichas/{ficha_id}/analisis")
def analisis(ficha_id: int, body: ResolucionIn, service: PrexService = Depends(get_service)) -> dict:
    params = _params(body)
    try:
        items, avisos = service.analizar(ficha_id, params)
    except FichaNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"avisos": avisos + [x for a in items for x in a.avisos], "valores": _analisis_json(items, params.resultado)}


@router.post("/api/fichas/{ficha_id}/resolucion")
def generar_resolucion(ficha_id: int, body: ResolucionIn, service: PrexService = Depends(get_service)) -> dict:
    params = _params(body)
    try:
        out = service.generar(ficha_id, params)
    except FichaNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "archivo": out.path.name,
        "download_url": f"/prex/api/fichas/{ficha_id}/resolucion/{out.path.name}",
        "avisos": out.avisos,
        "valores": _analisis_json(out.analisis, params.resultado),
    }


@router.get("/api/fichas/{ficha_id}/resolucion/{filename}")
def descargar_resolucion(ficha_id: int, filename: str, service: PrexService = Depends(get_service)) -> FileResponse:
    path = service.settings.output_dir / str(ficha_id) / Path(filename).name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="El archivo ya no existe: genere la resolución de nuevo.")
    return FileResponse(path, media_type=DOCX_MIME, filename=path.name)
