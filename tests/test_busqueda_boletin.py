"""Búsqueda de palabras en PDFs de boletines (bpsearch y boletin)."""
import asyncio
import io

import fitz
import openpyxl
import pytest

from app.modulos.boletin.processor import BoletinProcessor
from app.modulos.bpsearch.processor import BPSearchProcessor


def _pdf(ruta, paginas):
    d = fitz.open()
    for texto in paginas:
        d.new_page().insert_text((72, 72), texto)
    d.save(str(ruta))


@pytest.fixture()
def carpeta(tmp_path):
    _pdf(tmp_path / "BO20240105.pdf", ["Resolución Número ley de la república", "otra ley y Ley"])
    _pdf(tmp_path / "BO20240106.pdf", ["nada aqui"])
    (tmp_path / "roto.pdf").write_bytes(b"no es pdf")
    (tmp_path / "notas.txt").write_text("x")
    sub = tmp_path / "sub"
    sub.mkdir()
    _pdf(sub / "BO20240107.pdf", ["ley ley ley"])
    return tmp_path


# ── bpsearch ────────────────────────────────────────────────────────────────
def test_normaliza_y_arma_patron():
    p = BPSearchProcessor()
    assert p._normalizar_texto("ÁÉÍÓÚ ñ") == "aeiou n"
    assert p._patron_busqueda("ley").search("la ley vigente")


def test_set_carpeta_y_lista_pdfs(carpeta):
    p = BPSearchProcessor()
    assert p.set_carpeta(str(carpeta / "no")) is False
    assert p.set_carpeta(str(carpeta)) is True
    assert len(p.obtener_pdfs()) == 3
    assert len(p.obtener_pdfs(incluir_subcarpetas=True)) == 4


def test_busqueda_completa_y_exportes(carpeta):
    p = BPSearchProcessor()
    p.set_carpeta(str(carpeta))
    eventos = list(p.buscar_palabra("ley", incluir_subcarpetas=True))
    tipos = [e["type"] for e in eventos]
    assert "found" in tipos and "error" in tipos and tipos[-1] == "complete"
    assert len(p.resultados) == 2
    estado = p.get_estado()
    assert estado["estado"] == "completed" and estado["resultados_count"] == 2
    assert "LEY" in p.exportar_txt("ley")
    wb = openpyxl.load_workbook(io.BytesIO(p.exportar_excel()))
    assert wb.active.title == "Resultados"
    assert p.exportar_pdf("ley")[:4] == b"%PDF"
    assert p._fecha_de_boletin("BO20240105.pdf") == ("05", "01", "2024")
    assert p._fecha_de_boletin("otro.pdf") == ("", "", "")


def test_historial_evita_repetir(carpeta):
    p = BPSearchProcessor()
    p.set_carpeta(str(carpeta))
    list(p.buscar_palabra("ley"))
    segunda = list(p.buscar_palabra("ley"))
    assert segunda[-1]["encontrados"] == 0
    assert p.borrar_historial("ley") is True
    assert p.borrar_historial("ley") is False


def test_cancelar_y_pausar(carpeta):
    p = BPSearchProcessor()
    p.set_carpeta(str(carpeta))
    p.pausar()
    assert p.estado == "paused"
    p.continuar()
    assert p.estado == "processing"
    gen = p.buscar_palabra("ley", ignorar_historial=True)
    next(gen)
    p.cancelar()
    assert any(e["type"] == "cancelled" for e in gen)


def test_sin_resultados_exporta_vacio():
    p = BPSearchProcessor()
    assert p.exportar_txt("x") == "" and p.exportar_excel() == b""


# ── API bpsearch ───────────────────────────────────────────────────────────
def test_api_bpsearch(client, carpeta, monkeypatch):
    from app.modulos.bpsearch import router as bp

    monkeypatch.setattr(bp, "BPSEARCH_BASE_DIR", str(carpeta))
    assert client.get("/bpsearch/status").status_code == 200
    r = client.post("/bpsearch/set-folder", json={"carpeta": ""})
    assert r.status_code == 200
    assert client.post("/bpsearch/set-folder", json={"carpeta": "../fuera"}).status_code == 400
    assert client.post("/bpsearch/set-folder", json={"carpeta": "no-existe"}).status_code == 400
    assert client.get("/bpsearch/results").status_code == 200
    assert client.get("/bpsearch/list-folders", params={"path": str(carpeta)}).status_code == 200
    for ruta in ("/bpsearch/pause", "/bpsearch/resume", "/bpsearch/cancel"):
        assert client.post(ruta).status_code == 200
    assert client.get("/bpsearch/export/txt").status_code in (200, 400)
    assert client.post("/bpsearch/clear-history", json={"palabra": "ley"}).status_code == 200


# ── boletin ────────────────────────────────────────────────────────────────
@pytest.fixture()
def boletin(tmp_path):
    return BoletinProcessor(cache_dir=str(tmp_path / "cache"))


def test_boletin_normaliza_y_nombres(boletin):
    assert boletin._normalizar_texto("Ñandú ÁÉ") == "nandu ae"
    assert boletin._limpiar_nombre("a/b:c")
    assert boletin._extraer_fechas_bo("BO20240105 y 2024-01-06") is not None
    assert boletin._leer_entero("x total: 5", "total", 0) in (0, 5)


def test_boletin_cuenta_en_pdf(boletin, carpeta):
    patron = __import__("re").compile(r"(?i)(\bley\b)")
    paginas, veces = boletin._contar_en_pdf(str(carpeta / "BO20240105.pdf"), patron)
    assert paginas == [1, 2] and veces == 3
    assert boletin._contar_en_pdf(str(carpeta / "roto.pdf"), patron) == ([], 0)


def test_boletin_busqueda_asincrona(boletin, carpeta):
    pdfs = [
        {"fecha": "2024-01-05", "titulo": "a", "url_online": "u"},
        {"fecha": "2024-01-06", "titulo": "sin", "url_online": "u"},
    ]
    rutas = {"a": str(carpeta / "BO20240105.pdf")}
    boletin.obtener_ruta_local = lambda fecha, titulo: rutas.get(titulo)

    async def sin_descarga(url, fecha, titulo):
        return None

    boletin.descargar_pdf = sin_descarga

    async def correr():
        return [e async for e in boletin.buscar_palabra_en_pdfs(pdfs, "ley")]

    eventos = asyncio.run(correr())
    assert [e["type"] for e in eventos].count("found") == 1
    assert eventos[-1]["type"] == "complete"


def test_boletin_paginas(client, monkeypatch):
    from app.modulos.boletin import router as bol

    async def sin_red(anio, mes):
        return [{"fecha": "2024-01-05", "titulo": "BO20240105", "url_online": "u"}]

    monkeypatch.setattr(bol.processor, "obtener_pdfs_mes", sin_red)
    assert client.get("/boletin/").status_code == 200
    r = client.get("/boletin/api/calendar", params={"anio": "2024", "mes": "01"})
    assert r.status_code == 200 and r.json()["data"][0]["titulo"] == "BO20240105"

    async def falla(anio, mes):
        raise RuntimeError("sin conexion")

    monkeypatch.setattr(bol.processor, "obtener_pdfs_mes", falla)
    assert client.get("/boletin/api/calendar", params={"anio": "2024", "mes": "01"}).status_code == 500
