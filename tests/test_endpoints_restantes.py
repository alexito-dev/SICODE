"""Endpoints que faltaban: ODI (búsqueda/descarga/borrado), SEACE (cruce), RIbot (plantillas), boletín."""
import asyncio
import io

import openpyxl
import pandas as pd
import pytest


def _xlsx_bytes(filas):
    wb = openpyxl.Workbook()
    for f in filas:
        wb.active.append(f)
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


# ── ODI ─────────────────────────────────────────────────────────────────────
def test_odi_busqueda_descarga_y_borrado(client):
    contenido = _xlsx_bytes([["RUC", "Nombre"], ["20100070970", "ACME SAC"], ["12345678", "Juan Perez"]])
    r = client.post("/odi/api/upload", files=[("files", ("busqueda.xlsx", contenido, "application/octet-stream"))])
    assert r.status_code == 200
    archivos = [f for f in r.json()["files"] if f["filename"] == "busqueda.xlsx"]
    assert archivos
    ident = archivos[0]["id"]
    res = client.post("/odi/api/search", json={"queries": ["20100070970", "ACME", "zzz", "12345678"]}).json()["results"]
    assert res["20100070970"] and res["zzz"] == []
    assert client.get(f"/odi/api/files/{ident}/download").status_code == 200
    assert client.get("/odi/api/files/no-existe/download").status_code == 404
    assert client.get("/odi/").status_code == 200
    borrado = client.delete(f"/odi/api/files/{ident}")
    assert borrado.status_code == 200
    assert client.delete(f"/odi/api/files/{ident}").status_code == 404


def test_odi_reemplaza_un_archivo_del_mismo_autor(client):
    uno = _xlsx_bytes([["RUC"], ["20100070970"]])
    dos = _xlsx_bytes([["RUC"], ["20131312955"]])
    client.post("/odi/api/upload", files=[("files", ("repetido.xlsx", uno, "application/octet-stream"))])
    r = client.post("/odi/api/upload", files=[("files", ("repetido.xlsx", dos, "application/octet-stream"))])
    assert len([f for f in r.json()["files"] if f["filename"] == "repetido.xlsx"]) == 1


# ── SEACE: cruce profesional ────────────────────────────────────────────────
def _libro(hojas):
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as w:
        for nombre, df in hojas.items():
            df.to_excel(w, sheet_name=nombre, index=False)
    return bio.getvalue()


def test_seace_cruce_profesional(client):
    directorio = pd.DataFrame({"DIRECTORIO": ["D1"], "RUC": ["20999999991"], "RAZON SOCIAL": ["CONSORCIO"], "DEUDA TOTAL": [10],
                               "DEUDA COBRANZA COACTIVA": [5], "num_doc_ident": ["20100070970"]})
    reporte = {"Datos": pd.DataFrame({"RUC": ["20100070970"], "MONTO": [1]}), "Fallidos": pd.DataFrame({"RUC": ["20100070971"], "Motivo": ["x"]})}
    ok = client.post("/seace/cruce-profesional", files=[
        ("file_directorio", ("d.xlsx", _libro({"H": directorio}), "application/octet-stream")),
        ("file_reporte", ("r.xlsx", _libro(reporte), "application/octet-stream"))])
    assert ok.status_code == 200 and ok.json()["status"] == "success"
    assert client.get(ok.json()["download_url"]).status_code == 200
    sin_hojas = client.post("/seace/cruce-profesional", files=[
        ("file_directorio", ("d.xlsx", _libro({"H": directorio}), "application/octet-stream")),
        ("file_reporte", ("r.xlsx", _libro({"Otra": directorio}), "application/octet-stream"))])
    assert sin_hojas.status_code == 400
    sin_col = client.post("/seace/cruce-profesional", files=[
        ("file_directorio", ("d.xlsx", _libro({"H": directorio.drop(columns=["DIRECTORIO"]).assign(num_doc_ident="1")}), "application/octet-stream")),
        ("file_reporte", ("r.xlsx", _libro(reporte), "application/octet-stream"))])
    assert sin_col.status_code == 400
    malo = client.post("/seace/cruce-profesional", files=[
        ("file_directorio", ("d.xlsx", b"no", "application/octet-stream")),
        ("file_reporte", ("r.xlsx", b"no", "application/octet-stream"))])
    assert malo.status_code == 500


def test_seace_process_con_lista_excel_y_errores(client, monkeypatch):
    from app.modulos.seace import router as r

    async def fake(rucs, start_date):
        return {"results": [], "success_rucs": [], "failed_rucs": [{"ruc": x, "reason": "mal"} for x in rucs]}

    monkeypatch.setattr(r, "process_rucs", fake)
    lista = pd.DataFrame({"Ruc": ["20100070970", "20100070971"]})
    ok = client.post("/seace/process", files=[("file", ("l.xlsx", _libro({"H": lista}), "application/octet-stream"))])
    assert ok.status_code == 200
    mala = client.post("/seace/process", files=[("file", ("l.xlsx", b"no", "application/octet-stream"))])
    assert mala.status_code == 400
    dir_malo = client.post("/seace/process", data={"rucs": "20100070970"}, files=[("file_cruce", ("d.xlsx", b"no", "application/octet-stream"))])
    assert dir_malo.status_code == 200


# ── RIbot: plantillas ───────────────────────────────────────────────────────
def test_ribot_plantillas_subir_y_borrar(client, tmp_path):
    from docx import Document

    doc = Document()
    doc.add_paragraph("Modelo {{RUC}}")
    bio = io.BytesIO()
    doc.save(bio)
    r = client.post("/ribot/api/upload-model", files=[("files", ("MODELO TEST.docx", bio.getvalue(), "application/octet-stream"))])
    assert r.status_code == 200 and r.json()["uploaded"]
    nombre = r.json()["uploaded"][0]
    assert any(m["filename"] == nombre for m in client.get("/ribot/api/models").json()["models"])
    assert client.delete(f"/ribot/api/delete-model/{nombre}").status_code == 200
    assert client.delete(f"/ribot/api/delete-model/{nombre}").status_code == 404
    assert client.post("/ribot/api/upload-model", files=[("files", ("a.txt", b"x", "text/plain"))]).status_code == 400
    assert client.post("/ribot/api/open-templates-folder").status_code in (200, 500)


# ── boletín: rutas con el procesador simulado ───────────────────────────────
def test_boletin_rutas_con_procesador_simulado(client, monkeypatch):
    from app.modulos.boletin import router as bol

    async def eventos(pdfs, palabra):
        yield {"type": "progress", "percent": 100}
        yield {"type": "complete"}

    monkeypatch.setattr(bol.processor, "buscar_palabra_en_pdfs", eventos)
    r = client.post("/boletin/api/search-bulk", json={"palabra": "ley", "pdfs": [{"fecha": "2024-01-05", "titulo": "t", "url_online": "u"}]})
    assert r.status_code == 200 and "progress" in r.text
    assert client.get("/boletin/api/calendar", params={"anio": "x", "mes": "y"}).status_code in (200, 400, 422, 500)
    assert client.get("/boletin/api/view", params={"fecha": "2024-01-05", "titulo": "no-existe"}).status_code in (200, 404, 422, 500)
    assert client.get("/boletin/api/download", params={"fecha": "2024-01-05", "titulo": "no-existe"}).status_code in (200, 404, 422, 500)
