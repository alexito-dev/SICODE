"""Extracción de datos de texto OCR de documentos de cobranza coactiva."""
from app.modulos.scandoc import service as sc

TEXTO = """Expediente 123-ABC-2024-456-7 RESOLUCION COACTIVA N° 1330012345678
EXPEDIENTE NUMERO: 1330000123456
Deudor: EMPRESA SAC
RUC 20100070970 USUARIO: RUC 20131312955 MINISTERIO DE ALGO PROC: x
(1,234.50) 05 SET 2024 fecha 12/03/2024 15/04/2024 lunes, 5 de enero de 2025 Banco BBVA"""


def test_extrae_campos_principales():
    d = sc.extract_data_from_text(TEXTO)
    assert d["exp_sigad"] == "123-ABC-2024-456-7"
    assert d["res_coactiva"] == "1330012345678"
    assert d["expediente_rc"] == "1330000123456"
    assert d["ruc_contribuyente"] == "20100070970"
    assert d["ruc_tercero"] == "20131312955"
    assert d["nombre_contribuyente"] == "EMPRESA SAC"
    assert d["nombre_tercero"] == "MINISTERIO DE ALGO"
    assert d["banco_cheque"] == "BBVA"


def test_fechas_y_monto():
    d = sc.extract_data_from_text(TEXTO)
    assert d["fecha_recepcion"] == "STAMP:05/09/2024"
    assert d["fecha_rc"] == "05/01/2025"


def test_monto_entre_parentesis():
    assert sc.extract_data_from_text("total (1234.50)")["monto"] == "S/. 1,234.50"


def test_monto_en_soles_sin_parentesis():
    d = sc.extract_data_from_text("suma de S/. 900.00 20131312955")
    assert d["monto"] == "S/. 900.00"


def test_texto_vacio_y_sin_datos():
    assert sc.extract_data_from_text("") == {}
    assert "ruc_contribuyente" not in sc.extract_data_from_text("nada que ver")


def test_numero_ocr_y_ruc():
    assert sc.clean_ocr_number("1O2l") == "1021"
    assert sc.validate_ruc("20100070970")
    assert not sc.validate_ruc("12345")


def test_score_y_merge():
    assert sc._score_ocr_data({"exp_sigad": "x", "ruc_contribuyente": "y"}) == 9 + 2
    merged = sc._empty_fields()
    sc._merge_field(merged, "monto", "S/. 1")
    sc._merge_field(merged, "monto", "S/. 100.00")
    sc._merge_field(merged, "fecha_recepcion", "NUMERIC:01/01/2024")
    sc._merge_field(merged, "fecha_recepcion", "STAMP:02/02/2024")
    assert merged["monto"] == "S/. 100.00"
    assert merged["fecha_recepcion"] == "STAMP:02/02/2024"


def test_qr_en_base64():
    assert len(sc.generate_qr_base64("https://example.test")) > 100
