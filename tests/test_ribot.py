"""RIbot: extracción de la Ficha del Valor, redacción de resoluciones Word y API."""
import io
import os
import zipfile

import fitz
import pytest
from docx import Document

from app.modulos.ribot import padron, resolutivo, texto_libre
from app.modulos.ribot import router as rb

FICHA = """I.T.I. JUNIN Ficha del Valor
RUC 20602398871 HICOGROUP S.A.C. Notificacion
ATACO SOCIEDAD ANONIMA CERRADA
Valor 1340012345678 Orden de Pago Periodo 2023-05 Emision 10/06/2023
Inicio Interes 15/07/2023
Tributo Asociado 053100 PENREG
Tributo 010101
Formulario 710 Documento 123456
Exp. Error Material 01/02/2024 05/03/2024 7 987654 1234567
Emision de OP 5 100.00 0.00 10.00 110.00
Movimientos de Saldo
10/06/2023 10:00 Deuda por RM 100.00 20.00 120.00 120.00
11/03/2024 10:00 Ajuste por R. Error Material c Expediente (100.00) (20.00) (120.00) 0.00
12/03/2024 09:00 Pago con Boleta General 1 2 3.00 4.00 5.00 6.00
"""


@pytest.fixture()
def ficha_pdf(tmp_path):
    d = fitz.open()
    p = d.new_page()
    y = 50
    for linea in FICHA.splitlines():
        p.insert_text((40, y), linea, fontsize=7)
        y += 12
    ruta = tmp_path / "ficha.pdf"
    d.save(str(ruta))
    return str(ruta)


def test_extrae_datos_de_la_ficha(ficha_pdf):
    d = rb.extraer_datos_pdf(ficha_pdf)
    assert d["ruc"] == "20602398871"
    assert d["intendencia"].startswith("I.T.I. JUNIN")
    assert d["ciudad"] == "Huancayo"
    assert d["nro_orden_pago"] == "1340012345678"
    assert d["periodo"] == "2023-05"
    assert d["codigo_tributo"] == "010101"
    assert d["nombre_tributo"] == "Impuesto General a las Ventas"


def test_pdf_sin_datos_queda_en_completar(tmp_path):
    d = fitz.open()
    d.new_page().insert_text((40, 50), "nada util")
    ruta = tmp_path / "vacio.pdf"
    d.save(str(ruta))
    datos = rb.extraer_datos_pdf(str(ruta))
    assert datos["ruc"] == "[COMPLETAR]"
    assert rb.extraer_datos_pdf(str(tmp_path / "no_existe.pdf"))["archivo"] == "no_existe.pdf"


def test_movimientos_de_saldo():
    assert len(rb._leer_movimientos_saldo(FICHA)) >= 2
    assert rb._leer_movimientos_saldo("sin tabla") == []
    assert str(rb._dec("(1,234.50)")) == "-1234.50"
    assert rb._fmt(rb._dec("1234.5")) == "1,234.50"


def test_nombres_y_textos():
    assert rb.nombre_unico("a.docx", {"a.docx"}) == "a_2.docx"
    assert rb.nombre_unico("a.docx", set()) == "a.docx"
    assert rb.texto_para("x.pdf", "general", {"x.pdf": "propio"}) == "propio"
    assert rb.texto_para("x.pdf", "general", {}) == "general"
    assert rb._json_dict('{"a": 1}') == {"a": "1"}
    assert rb._json_dict("no json") == {}


def test_resolver_plantilla():
    carpeta = rb.obtener_directorio_plantillas()
    ruta, avisos = rb.resolver_plantilla(carpeta, None)
    assert ruta.endswith(".docx") and avisos == []
    ruta2, avisos2 = rb.resolver_plantilla(carpeta, "no-existe")
    assert avisos2 and os.path.exists(ruta2)


def _datos():
    return {
        "ruc": "20100070970", "razon_social": "ACME SAC", "domicilio": "AV. X 123", "nro_resolucion": "0123456789",
        "ciudad": "Huancayo", "fecha_resolucion": "5 de marzo de 2024", "nro_expediente": "777",
        "fecha_expediente": "01/02/2024", "nro_orden_pago": "1340012345678", "periodo": "2023-05",
        "codigo_tributo": "010101", "tributo_original": "100.00", "interes_original": "10.00", "total_original": "110.00",
        "multa": "50.00", "fundado": "FUNDADO", "tipo_valor": "Orden de Pago", "avisos_extraccion": [],
        "fecha_pago": "11/06/2023", "nro_boleta_pago": "999", "pago": "S/ 110.00", "intendencia": "I.T.I. JUNIN",
    }


def test_genera_word_con_cada_plantilla(tmp_path):
    carpeta = rb.obtener_directorio_plantillas()
    modelos = sorted(f for f in os.listdir(carpeta) if f.endswith(".docx") and not f.startswith("~$"))
    assert modelos
    for m in modelos:
        salida = tmp_path / (m + ".out.docx")
        rb.generar_word(_datos(), str(salida), m, "Redaccion\nlibre")
        assert Document(str(salida)).paragraphs


def test_mapeo_de_etiquetas():
    mapeo = rb.construir_mapeo(_datos(), "MODELO INC B.docx")
    assert mapeo["{{RUC}}"] == "20100070970"
    otro = rb.construir_mapeo(_datos(), "MODELO DJR.docx")
    assert otro["{{FECHA_RECTI}}"].startswith("[")


def test_reemplazo_en_parrafo():
    doc = Document()
    p = doc.add_paragraph()
    p.add_run("Hola {{RU")
    p.add_run("C}} fin {{NOEXISTE}}")
    rb.reemplazar_en_parrafo(p, {"{{RUC}}": "123"})
    assert p.text == "Hola 123 fin {{NOEXISTE}}"


def test_quita_en_parte():
    doc = Document()
    p = doc.add_paragraph()
    p.add_run("declarar FUNDADO")
    p.add_run(" EN PARTE la solicitud")
    assert rb.quitar_en_parte(p) is True
    assert p.text == "declarar FUNDADO la solicitud"
    assert rb.quitar_en_parte(p) is False


def test_resolutivo_verbo_y_tipo():
    assert resolutivo.verbo_para("FUNDADO") == "revocar"
    assert resolutivo.verbo_para("FUNDADO EN PARTE") == "modificar"
    assert resolutivo.verbo_para("otro") is None
    doc = Document()
    p = doc.add_paragraph("Se debe modificar la orden de pago indicada")
    habia, _aplicado = resolutivo.adapt_resolutivo([p], "FUNDADO", "Resolución de Multa")
    assert habia is True


def test_texto_libre():
    assert texto_libre.normalize_lines("  \n\nSolo\r\nDos\n\n") == ["Solo", "Dos"]
    assert texto_libre.normalize_lines(None) == []
    doc = Document()
    doc.add_paragraph(texto_libre.MARKER)
    doc.add_paragraph("Antes " + texto_libre.MARKER + " despues")
    assert texto_libre.apply_texto_libre(list(doc.paragraphs), "L1\nL2") is True
    textos = [p.text for p in doc.paragraphs]
    assert "L1" in textos and "L2" in textos
    assert texto_libre.apply_texto_libre([doc.add_paragraph("sin marcador")], "x") is False


def test_padron_parse_y_formato():
    soap = "<m:result><m:razonSocial> ACME  SAC </m:razonSocial><m:domicilio>JR. X</m:domicilio></m:result>"
    campos = padron.parse_registro(soap)
    assert campos["razonSocial"] == "ACME SAC"
    assert campos["domicilio"] == "JR. X"
    assert padron.formato_domicilio("JR. MIGUEL GRAU DE LA CRUZ") == "Jr. Miguel Grau de la Cruz"
    assert padron._clean("  -  ") is None


def test_api_modelos_y_carpetas(client, tmp_path):
    r = client.get("/ribot/api/models")
    assert r.status_code == 200 and r.json()["models"]
    carpetas = client.get("/ribot/api/list-folders", params={"path": str(tmp_path)}).json()
    assert "folders" in carpetas
    assert "error" in client.get("/ribot/api/list-folders", params={"path": str(tmp_path / "no")}).json()


def test_api_procesa_pdf_y_descarga(client, ficha_pdf):
    with open(ficha_pdf, "rb") as f:
        r = client.post(
            "/ribot/api/process-upload",
            files=[("files", ("ficha.pdf", f.read(), "application/pdf"))],
            data={"texto_libre": "Texto", "file_models": "{}", "file_textos": "{}", "model_name": "", "destination_path": ""},
        )
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["status"] == "success" and cuerpo["type"] == "single"
    descarga = client.get(cuerpo["download_url"])
    assert descarga.status_code == 200 and descarga.content[:2] == b"PK"
    assert client.get("/ribot/api/download/xx/no.docx").status_code == 404


def test_api_rechaza_no_pdf_y_texto_largo(client):
    r = client.post("/ribot/api/process-upload", files=[("files", ("a.txt", b"x", "text/plain"))])
    assert r.status_code == 400
    larga = client.post(
        "/ribot/api/process-upload",
        files=[("files", ("a.pdf", b"%PDF", "application/pdf"))],
        data={"texto_libre": "x" * 6000},
    )
    assert larga.status_code == 422


def test_api_procesa_carpeta(client, ficha_pdf, tmp_path):
    carpeta = os.path.dirname(ficha_pdf)
    r = client.post("/ribot/api/process-folder", json={"carpeta": carpeta, "destination_path": str(tmp_path / "salida")})
    assert r.status_code == 200
    assert r.json()["type"] == "massive"
    contenido = client.get(r.json()["download_url"]).content
    assert zipfile.ZipFile(io.BytesIO(contenido)).namelist()


def test_api_carpeta_inexistente(client, tmp_path):
    assert client.post("/ribot/api/process-folder", json={"carpeta": str(tmp_path / "no")}).status_code == 400
