"""ODI: análisis de Excel, exportaciones y API."""
import io

import openpyxl
import pytest

from app.modulos.odi import odi_export, odi_service
from app.modulos.odi.router import _group_rows_by_sheet, rebuild_excel_from_data


def _xlsx(filas, hoja="Datos"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = hoja
    for f in filas:
        ws.append(f)
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


EXCEL = _xlsx([["RUC", "Nombre", "Monto"], ["20100070970", "ACME SAC", 10], ["20131312955", "Beta SA", 20], ["12345678", "Juan Perez", 5]])


@pytest.mark.parametrize(
    "fila,esperado",
    [
        (["20100070970"], {"20100070970"}),
        (["12345678"], {"12345678"}),
        (["2024-01-05"], set()),
        ([20100070970.0], {"20100070970"}),
        ([20100070970.5], set()),
        (["Juan Perez 20100070970"], {"20100070970", "JUAN PEREZ 20100070970"}),
        (["TOTAL", None, ""], set()),
        (["1234567"], {"1234567"}),
    ],
)
def test_claves_de_fila(fila, esperado):
    assert set(odi_service._extract_keys_from_row(fila)) == esperado


def test_analiza_excel():
    r = odi_service.analyze_excel(EXCEL)
    assert r["total_rucs"] >= 3
    assert r["sheets"][0]["name"] == "Datos"
    assert "20100070970" in r["ruc_map"]
    assert r["ruc_map"]["20100070970"][0]["rows"][0]["Nombre"] == "ACME SAC"


def test_primera_fila_de_datos_y_hoja_vacia():
    r = odi_service.analyze_excel(_xlsx([["20100070970", "ACME"], ["12345678", "Juan"]], hoja="SinCab"))
    assert r["sheets"][0]["headers"] == ["Columna 1", "Columna 2"]
    vacio = odi_service.analyze_excel(_xlsx([], hoja="Vacia"))
    assert vacio["sheets"][0]["ruc_count"] == 0


def test_encabezados_unicos():
    assert odi_service._unique_headers(["A", "A", None, ""]) == ["A", "A_2", "Columna 3", "Columna 4"]


RESULTADOS = [
    {"ruc": "20100070970", "status": "ENCONTRADO", "files": ["a.xlsx"], "sheets": ["H1"], "matches_count": 2,
     "matches": [{"file_name": "BD uno.xlsx", "sheet": "H1", "rows": [{"NOMBRE": "X", "MONTO": 5}, {"NOMBRE": "Y"}]}]},
    {"ruc": "20100070971", "status": "NO ENCONTRADO"},
    {"ruc": "123", "status": "RUC INVALIDO"},
]


def test_exporta_excel():
    wb = openpyxl.load_workbook(io.BytesIO(odi_export.generate_excel_export(RESULTADOS, "Ana").getvalue()))
    assert wb.sheetnames[0].startswith("Resumen")
    assert len(wb.sheetnames) == 2
    assert wb["Resumen Clasificación"]["A4"].value.startswith("Total Consultados")


def test_exporta_pdf():
    pdf = odi_export.generate_pdf_export(RESULTADOS, "Ana")
    assert pdf[:4] == b"%PDF"
    assert odi_export.generate_pdf_export([], "Ana")[:4] == b"%PDF"


def test_limpia_texto_pdf():
    assert odi_export.clean_pdf_text("a—b “x” …") == 'a-b "x" ...'
    assert odi_export.clean_pdf_text(None) == ""


def test_reconstruye_excel():
    info = {"sheets": [{"name": "H1"}], "ruc_map": {"1": [{"sheet": "H1", "rows": [{"A": "1"}]}]}}
    wb = openpyxl.load_workbook(rebuild_excel_from_data(info))
    assert [c.value for c in wb["H1"][1]] == ["RUC", "A"]
    assert _group_rows_by_sheet(info["ruc_map"])["H1"][0][0] == "1"


def test_api_subir_clasificar_y_exportar(client):
    r = client.post("/odi/api/upload", files=[("files", ("prueba.xlsx", EXCEL, "application/octet-stream"))])
    assert r.status_code == 200
    assert r.json()["processed_count"] == 1
    assert client.get("/odi/api/data").status_code == 200
    ex = client.post("/odi/api/export/excel", json={"results": RESULTADOS})
    assert ex.status_code == 200 and ex.content[:2] == b"PK"
    pdf = client.post("/odi/api/export/pdf", json={"results": RESULTADOS})
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


def test_api_rechaza_archivos_invalidos(client):
    r = client.post("/odi/api/upload", files=[("files", ("x.txt", b"hola", "text/plain"))])
    assert r.status_code == 200
    assert r.json()["processed_count"] == 0
