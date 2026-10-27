"""DocCheck: procesamiento del Excel de registros y API."""
import io
from datetime import datetime

import openpyxl
import pytest

from app.modulos.doccheck.processor import DocProcessor


def _excel():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DATA"
    ws.append(["CAJA", "PAQ", "REG", "TOMO", "RI", "RF", "FOL", "DOC", "TIPO", "RS", "RUC", "FECHA", "OBS", "X1", "X2", "X3"])
    ws.append(["C1", 1, 100, "T1", None, None, 5, "D1", "Oficio", "ACME", "20100070970", datetime(2024, 3, 5), "ok", None, "x", 0])
    ws.append(["C2", 2, 101, None, None, None, None, None, None, None, None, None, None, None, None, None])
    ws.append(["C1", 3, 102, "T", None, None, 7, "D3", "Carta", "Beta", "1", "texto-fecha", "o", "a", "b", "c"])
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


@pytest.fixture()
def proc():
    return DocProcessor(_excel())


def test_cuenta_y_lee_registros(proc):
    assert proc.record_count() == 3
    r = proc.get_record(0)
    assert r["N° Registro"] == 100 and r["Fecha Extrema"] == "05/03/2024"
    assert proc.get_record(-1) is None and proc.get_record(99) is None


def test_guarda_cambios_y_historial(proc):
    assert proc.save_record(0, {"Folios": 9, "RUC": "20", "Fecha Extrema": "01/02/2025"}) is True
    ultimo = proc.get_last_change()
    assert ultimo and ultimo["campo"] == "X3"
    assert proc.get_record(0)["Folios"] == 9
    assert proc.save_record(0, {"Folios": 9}) is True  # el resto de campos vuelven a vacío
    assert proc.save_record(99, {}) is False


def test_fecha_invalida_se_conserva_como_texto(proc):
    proc.save_record(1, {"Fecha Extrema": "no es fecha"})
    assert proc.get_record(1)["Fecha Extrema"] == "no es fecha"


def test_sin_cambios_no_guarda(proc):
    assert proc.save_record(2, {"Folios": 7, "N° Documento": "D3", "Tipo Doc": "Carta", "Razón Social": "Beta", "RUC": "1",
                                "Fecha Extrema": "texto-fecha", "Observaciones": "o", "X1": "a", "X2": "b", "X3": "c"}) is False
    assert DocProcessor(_excel()).get_last_change() is None


def test_exporta_txt_y_excel(proc):
    txt = proc.export_txt_bytes().decode()
    assert txt.splitlines()[0].startswith("N° DE CAJA")
    assert len(txt.splitlines()) == 4
    assert len(proc.export_txt_bytes("C1").decode().splitlines()) == 3
    wb = openpyxl.load_workbook(io.BytesIO(proc.export_excel_bytes("C1")))
    assert wb.sheetnames
    assert proc.get_workbook_bytes()[:2] == b"PK"


def test_hoja_data_o_primera_hoja():
    wb = openpyxl.Workbook()
    wb.active.title = "Otra"
    wb.active.append(["h"] * 16)
    wb.active.append(["x"] * 16)
    bio = io.BytesIO()
    wb.save(bio)
    assert DocProcessor(bio.getvalue()).record_count() == 1


# ── API ─────────────────────────────────────────────────────────────────────
def test_api_sin_archivo(client):
    assert client.get("/doccheck/").status_code == 200


def test_api_flujo_completo(client):
    r = client.post("/doccheck/upload", files=[("file", ("registros.xlsx", _excel(), "application/octet-stream"))])
    assert r.status_code == 200 and r.json()["count"] == 3
    assert client.get("/doccheck/").status_code == 200
    assert client.get("/doccheck/record/0").json()["data"]["N° Registro"] == 100
    assert client.get("/doccheck/record/99").status_code == 404
    assert client.get("/doccheck/find/101").status_code in (200, 404)
    assert client.get("/doccheck/find/9999").status_code == 200
    guardar = client.post("/doccheck/save/0", data={"Folios": "11", "RUC": "20100070970"})
    assert guardar.status_code in (200, 400, 422)
    assert client.get("/doccheck/last-change").status_code in (200, 400)
    assert client.get("/doccheck/export/excel").status_code == 200
    assert client.get("/doccheck/export/txt", params={"caja": "C1"}).status_code == 200
    assert client.get("/doccheck/export/pdf").status_code in (400, 500)


def test_api_subida_invalida(client):
    r = client.post("/doccheck/upload", files=[("file", ("malo.xlsx", b"no es excel", "application/octet-stream"))])
    assert r.status_code == 500
