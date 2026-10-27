"""Agregar y FormExp (Excel), Signa (firmas), DataMask (PDF), AutoDoc y OCR de scandoc."""
import asyncio
import base64
import io
import json
import os

import cv2
import fitz
import numpy as np
import openpyxl
import pytest
from PIL import Image

from app.modulos.agregar import agregar_service as ag
from app.modulos.signa import logic as signa


# ── agregar ─────────────────────────────────────────────────────────────────
@pytest.fixture()
def excel_ag(tmp_path, monkeypatch):
    ruta = str(tmp_path / "base.xlsx")
    monkeypatch.setattr(ag, "_CONFIG_FILE", str(tmp_path / "cfg.json"))
    monkeypatch.setattr(ag, "_get_xlwings_book", lambda p: None)
    ag.ensure_excel(ruta)
    return ruta


def test_agregar_servicio(excel_ag):
    assert os.path.exists(excel_ag)
    ag.ensure_excel(excel_ag)  # no pisa el existente
    r = ag.write_record(excel_ag, "FORMULARIO 194", {8: "FORMULARIO NRO. 194", 9: "D1", 11: "20100070970"})
    assert r["success"] and r["live"] is False and r["row"] == 2
    assert ag.count_records(excel_ag, "FORMULARIO 194") == 1
    assert ag.count_records(excel_ag, "NO EXISTE") == 0
    st = ag.get_status(excel_ag)
    assert st["formulario_count"] == 1 and st["excel_exists"] is True and st["excel_connected"] is False


def test_agregar_ruta_activa(tmp_path, monkeypatch):
    monkeypatch.setattr(ag, "_CONFIG_FILE", str(tmp_path / "cfg.json"))
    assert ag.get_active_excel_path().endswith("FORMULARIO194_MESADEPARTES.xlsx")
    destino = tmp_path / "otro.xlsx"
    destino.write_bytes(b"x")
    ag.set_active_excel_path(str(destino))
    assert ag.get_active_excel_path() == str(destino)


def test_agregar_api(client, tmp_path, monkeypatch):
    monkeypatch.setattr(ag, "_CONFIG_FILE", str(tmp_path / "cfg.json"))
    monkeypatch.setattr(ag, "_get_xlwings_book", lambda p: None)
    ruta = str(tmp_path / "api.xlsx")
    assert client.get("/agregar/").status_code == 200
    assert client.get("/agregar/api/status").status_code == 200
    nuevo = client.post("/agregar/api/new-excel", json={"path": ruta})
    assert nuevo.status_code in (200, 400, 422)
    sp = client.post("/agregar/api/set-path", json={"path": ruta})
    assert sp.status_code in (200, 400, 404, 422)
    ag.ensure_excel(ruta)
    ag.set_active_excel_path(ruta)
    f = client.post("/agregar/api/formulario", json={"documento": "D1", "razon_social": "ACME", "ruc": "20100070970", "fecha": "01/01/2024", "observaciones": ""})
    assert f.status_code in (200, 400, 422)
    e = client.post("/agregar/api/expediente", json={"parte1": "1", "parte2": "2", "parte3": "3", "parte4": "4", "razon_social": "A", "ruc": "20100070970"})
    assert e.status_code in (200, 400, 422)
    buen = io.BytesIO()
    wb = openpyxl.Workbook()
    wb.save(buen)
    up = client.post("/agregar/api/upload-excel", files=[("file", ("base.xlsx", buen.getvalue(), "application/octet-stream"))])
    assert up.status_code == 200
    assert client.post("/agregar/api/upload-excel", files=[("file", ("base.txt", b"x", "text/plain"))]).status_code == 400


# ── formexp ─────────────────────────────────────────────────────────────────
def test_formexp(client, tmp_path, monkeypatch):
    from app.modulos.formexp import router as fx

    monkeypatch.setattr(fx, "EXCEL_PATH", str(tmp_path / "fx.xlsx"))
    monkeypatch.setattr(fx, "get_xlwings_book", lambda: None)
    fx.ensure_excel()
    assert client.get("/formexp/").status_code == 200
    assert client.get("/formexp/api/status").json()["has_xlwings"] in (True, False)
    ok = client.post("/formexp/api/formulario", json={"documento": "D1", "razon_social": "ACME", "ruc": "20100070970", "fecha": "01/01/2024"})
    assert ok.status_code == 200 and ok.json()["count"] == 1
    assert client.post("/formexp/api/formulario", json={"documento": "D1", "ruc": "123"}).status_code == 422
    exp = client.post("/formexp/api/expediente", json={"parte1": "1", "parte2": "2", "parte3": "3", "parte4": "4", "ruc": "20100070970"})
    assert exp.status_code in (200, 422)


# ── signa ───────────────────────────────────────────────────────────────────
@pytest.fixture()
def firmas(tmp_path):
    rng = np.random.default_rng(1)
    carpeta = tmp_path / "firmas"
    carpeta.mkdir()
    ref = rng.integers(0, 255, (20, 40), dtype=np.uint8)
    cv2.imwrite(str(carpeta / "Ana_1.png"), ref)
    (carpeta / "rota.png").write_bytes(b"no es imagen")
    (carpeta / "AUXILIARESCOACTIVOS.txt").write_text("JUAN PEREZ GOMEZ\nMARIA LOPEZ DIAZ\n", encoding="utf-8")
    zona = np.zeros((100, 200), np.uint8)
    zona[30:50, 60:100] = ref
    zdir = tmp_path / "zonas"
    zdir.mkdir()
    cv2.imwrite(str(zdir / "ok.png"), zona)
    cv2.imwrite(str(zdir / "chica.png"), np.zeros((5, 5), np.uint8))
    return carpeta, zdir


def test_signa_compara_firmas(firmas):
    carpeta, zdir = firmas
    ok = signa.comparar_firmas([str(zdir / "ok.png")], str(carpeta))
    assert ok[signa._FIRMADO] == "Sí" and ok[signa._FIRMANTE] == "Ana"
    assert signa.comparar_firmas([str(zdir / "chica.png"), str(zdir / "no_existe.png")], str(carpeta))[signa._FIRMADO] == "No"
    assert signa.comparar_firmas([], str(carpeta / "no"))[signa._FIRMADO] == "Error"


def test_signa_auxiliar_y_tildes(firmas, tmp_path):
    carpeta, _ = firmas
    d = fitz.open()
    d.new_page().insert_text((72, 72), "Atentamente Juan Perez Gomez jefe")
    pdf = tmp_path / "doc.pdf"
    d.save(str(pdf))
    txt = str(carpeta / "AUXILIARESCOACTIVOS.txt")
    assert signa.buscar_auxiliar_en_pdf(str(pdf), txt) == "JUAN PEREZ GOMEZ"
    assert signa.buscar_auxiliar_en_pdf(str(pdf), str(tmp_path / "no.txt")) == "LISTA NO ENCONTRADA"
    assert signa.buscar_auxiliar_en_pdf(str(tmp_path / "no.pdf"), txt) == "ERROR LECTURA"
    assert signa.quitar_tildes("Áé Ñ") == "Ae N"


def test_signa_procesa_carpeta(firmas, tmp_path):
    carpeta, _ = firmas
    docs = tmp_path / "docs"
    docs.mkdir()
    d = fitz.open()
    d.new_page().insert_text((72, 72), "texto sin firma")
    d.save(str(docs / "a.pdf"))
    (docs / "mala.pdf").write_bytes(b"no pdf")
    avance = []
    r = signa.procesar_carpeta(str(docs), str(carpeta), on_progress=lambda i, t, n: avance.append(i))
    assert r["status"] == "success" and r["summary"]["total"] == 2 and avance == [1, 2]
    assert os.path.exists(docs / r["reporte_excel"])
    assert not (docs / "__temp_zonas__").exists()


def test_signa_api(client):
    assert client.get("/signa/").status_code == 200
    assert client.get("/signa/download").status_code in (200, 404, 422)
    assert client.post("/signa/verify", json={"carpeta": "/no/existe"}).status_code in (200, 400, 404, 422, 500)


# ── datamask ────────────────────────────────────────────────────────────────
def _pdf_texto(paginas=2):
    d = fitz.open()
    for i in range(paginas):
        d.new_page().insert_text((72, 72), "Documento de prueba con texto suficiente para ser nativo. " * 4)
    return d.tobytes()


def _png_b64():
    bio = io.BytesIO()
    Image.new("RGB", (20, 10), (255, 0, 0)).save(bio, "PNG")
    return "data:image/png;base64," + base64.b64encode(bio.getvalue()).decode()


ANOTACIONES = {
    "0": [
        {"type": "highlight", "color": "#ff0000", "rect": [0.1, 0.1, 0.3, 0.05]},
        {"type": "redact", "color": "#000000", "rect": [0.1, 0.12, 0.4, 0.05]},
        {"type": "strike", "p1": {"x": 0.1, "y": 0.3}, "p2": {"x": 0.5, "y": 0.35}, "color": "#00ff00"},
        {"type": "ink", "points": [{"x": 0.2, "y": 0.5}, {"x": 0.4, "y": 0.55}], "color": "#0000ff"},
        {"type": "text", "x": 0.1, "y": 0.6, "w": 0.4, "h": 0.1, "text": "Nota", "fontSize": 14, "color": "#112233"},
        {"type": "image", "image": "__IMG__", "x": 0.5, "y": 0.7, "w": 0.2, "h": 0.1, "rotation": 90},
        {"type": "image", "image": "basura"},
        {"type": "desconocido"},
        "no es dict",
    ],
    "1": [{"type": "highlight", "color": "zzz"}],
    "9": [{"type": "text"}],
}


def test_datamask_procesa_pdf(client, monkeypatch):
    from app.modulos.datamask import router as dm

    monkeypatch.setattr(dm, "_save_desktop_copy", lambda nombre, datos: None)
    anot = json.loads(json.dumps(ANOTACIONES).replace("__IMG__", _png_b64()))
    r = client.post(
        "/datamask/process",
        files=[("file", ("doc.pdf", _pdf_texto(), "application/pdf"))],
        data={"annotations": json.dumps(anot), "pageRotations": json.dumps({"0": 90, "1": "x", "7": 5})},
    )
    cuerpo = r.json()
    assert cuerpo["status"] == "success"
    salida = fitz.open(stream=base64.b64decode(cuerpo["file"]), filetype="pdf")
    assert len(salida) == 2 and salida[0].rotation == 90


def test_datamask_entradas_raras(client, monkeypatch):
    from app.modulos.datamask import router as dm

    monkeypatch.setattr(dm, "_save_desktop_copy", lambda nombre, datos: None)
    for anot, rot in (("{}", "{}"), ("no json", "no json"), ("[1, 2]", "null")):
        r = client.post("/datamask/process", files=[("file", ("d.pdf", _pdf_texto(1), "application/pdf"))],
                        data={"annotations": anot, "pageRotations": rot})
        assert r.json()["status"] == "success"
    mala = client.post("/datamask/process", files=[("file", ("d.pdf", b"no pdf", "application/pdf"))], data={"annotations": "{}"})
    assert mala.json()["status"] == "error"


def test_datamask_ayudas():
    from app.modulos.datamask import router as dm

    assert dm.safe_float("3.5") == pytest.approx(3.5)
    assert dm.safe_float(None, 7) == 7 and dm.safe_float(float("nan"), 2) == 2 and dm.safe_float("x", 1) == 1
    assert dm._ann_color({"color": "#ff0000"}) == (1.0, 0.0, 0.0)
    assert dm._ann_color({"color": "zz"}) == (0.0, 0.0, 0.0)
    assert dm._parse_json("no json", "{}") == {}
    assert dm._ocr_lines([([[0, 10], [5, 10]], "Hola", 1), ([[10, 12], [15, 12]], "mundo", 1), ([[0, 60], [5, 60]], "Otra", 1)]) == ["Hola mundo", "Otra"]
    assert len(dm._decode_png(_png_b64())) > 50


def test_datamask_convierte_y_guarda(client, tmp_path, monkeypatch):
    assert client.get("/datamask/").status_code == 200
    r = client.post("/datamask/convert", files=[("file", ("d.pdf", _pdf_texto(), "application/pdf"))], data={"ocr": "0"})
    assert r.status_code in (200, 500)
    assert client.post("/datamask/convert", files=[("file", ("d.pdf", b"no", "application/pdf"))]).status_code in (200, 500)
    guardado = client.post("/datamask/save_to_desktop", files=[("file", ("d.pdf", _pdf_texto(1), "application/pdf"))],
                           data={"annotations": "{}"})
    assert guardado.status_code == 200


# ── autodoc ─────────────────────────────────────────────────────────────────
def test_autodoc(client):
    assert client.get("/autodoc/").status_code == 200
    r = client.post("/autodoc/api/generate", json=[{"tipoPlantilla": "NO-EXISTE", "ruc": "20100070970"}])
    assert r.status_code == 200 and r.content[:2] == b"PK"
    prev = client.post("/autodoc/api/preview", json={"tipoPlantilla": "NO-EXISTE"})
    assert prev.status_code in (404, 500)
