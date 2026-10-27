"""Conversión de CSV a Excel con formato."""
import io
import zipfile

import openpyxl
import pytest

from app.modulos.csv2excel.processor import THEMES, CSV2ExcelProcessor

CSV = "RUC;Monto;Fecha;Nombre\n20100070970;1,234.50;01/01/2020;Ana\n01234567;S/ 20;02/02/2020;Luis\n".encode()


@pytest.fixture()
def proc():
    return CSV2ExcelProcessor()


@pytest.mark.parametrize(
    "nombre,muestras,esperado",
    [
        ("RUC", ["1"], "text_id"),
        ("x", ["001"], "text_id"),
        ("monto total", ["1"], "currency"),
        ("x", ["S/ 20"], "currency"),
        ("Fecha", ["x"], "date"),
        ("x", ["10/01/2020"], "date"),
        ("Edad", ["1", "2,5"], "number"),
        ("Nombre", ["Ana"], "text"),
        ("Nombre", [""], "text"),
    ],
)
def test_tipo_de_columna(proc, nombre, muestras, esperado):
    assert proc._infer_column_type(nombre, muestras) == esperado


def test_detecta_codificacion_y_delimitador(proc):
    enc, delim = proc.detect_encoding_and_delimiter(CSV)
    assert delim == ";"
    assert enc


def test_parse_csv(proc):
    info = proc.parse_csv_file(CSV, filename="datos.csv")
    assert info["filename"] == "datos.csv"
    assert list(info["df"].columns) == ["RUC", "Monto", "Fecha", "Nombre"]
    assert len(info["df"]) == 2


@pytest.mark.parametrize("modo", ["multi_sheet", "merged_single", "individual_zip"])
def test_genera_libro(proc, modo):
    archivos = [proc.parse_csv_file(CSV, filename="a.csv"), proc.parse_csv_file(CSV, filename="b.csv")]
    datos, nombre, media = proc.generate_excel_workbook(
        files_data=archivos, output_mode=modo, theme_key=list(THEMES)[0]
    )
    assert datos and nombre
    if modo == "individual_zip":
        assert zipfile.ZipFile(io.BytesIO(datos)).namelist()
    else:
        wb = openpyxl.load_workbook(io.BytesIO(datos))
        assert wb.sheetnames


def test_formato_de_hoja(proc):
    info = proc.parse_csv_file(CSV, filename="a.csv")
    wb = openpyxl.Workbook()
    ws = wb.active
    assert proc._format_worksheet(ws, info["df"], THEMES[list(THEMES)[0]]) is True
    assert ws["A1"].value == "RUC"
    assert ws.freeze_panes == "A2"


def test_endpoint_convierte(client):
    r = client.post(
        "/csv2excel/api/convert",
        files=[("files", ("a.csv", CSV, "text/csv"))],
        data={"output_mode": "multi_sheet", "theme_key": list(THEMES)[0]},
    )
    assert r.status_code == 200
    assert openpyxl.load_workbook(io.BytesIO(r.content)).sheetnames


def test_endpoint_sin_archivos_validos(client):
    r = client.post("/csv2excel/api/convert", files=[("files", ("a.zip", b"no zip", "application/zip"))])
    assert r.status_code == 400
