"""Pruebas de integración del módulo PREX dentro de SICODE."""


def test_prex_pagina_y_assets_estaticos(client):
    r = client.get("/prex/")
    assert r.status_code == 200
    assert "PREX" in r.text
    assert "/static/prex/prex.js" in r.text

    js = client.get("/static/prex/prex.js")
    css = client.get("/static/prex/prex.css")
    assert js.status_code == 200
    assert css.status_code == 200


def test_prex_health_y_fichas(client):
    h = client.get("/prex/api/health")
    assert h.status_code == 200
    assert h.json()["app"] == "PREX"

    fichas = client.get("/prex/api/fichas")
    assert fichas.status_code == 200
    assert isinstance(fichas.json(), list)


def test_prex_process_pdf_validaciones(client):
    bad_ext = client.post(
        "/prex/api/process-pdf",
        files={"file": ("nota.txt", b"hola", "text/plain")},
    )
    assert bad_ext.status_code == 400

    not_pdf = client.post(
        "/prex/api/process-pdf",
        files={"file": ("ficha.pdf", b"no es pdf", "application/pdf")},
    )
    assert not_pdf.status_code == 400


def test_prex_ficha_inexistente(client):
    r = client.get("/prex/api/fichas/999999")
    assert r.status_code == 404


def test_prex_genera_queries_pagos_y_no_habido():
    from app.modulos.prex.pdf.extractor import ExtractedPdfData, FichaValor
    from app.modulos.prex.sql.generator import generate_queries

    extracted = ExtractedPdfData(
        filename="ficha.pdf",
        ruc="20100070970",
        ruc_is_valid=True,
        valores=[FichaValor(nro_valor="0230010001234", codigo_tributo="030301", periodo="2024-05")],
    )
    res = generate_queries(extracted)
    por_id = {q.id: q for q in res.queries}

    assert "pagos" in por_id
    assert por_id["pagos"].applies is True
    assert "FROM\tpag_tri" in por_id["pagos"].sql
    assert "num_doc_imp IN ('0230010001234')" in por_id["pagos"].sql

    assert "no_habido" in por_id
    assert por_id["no_habido"].applies is True
    assert "FROM\tt1283nohab" in por_id["no_habido"].sql
    assert "num_ruc='20100070970'" in por_id["no_habido"].sql


def test_prex_parse_etapas_incluye_emitido_y_notificado():
    from app.modulos.prex.pdf.extractor import _parse_etapas

    texto = """
    Etapas
    Descripción Inicio Fin Días Doc.Inicio Doc.Fin
    Emitido 10/03/2020 10/03/2020
    Notificado 15/03/2020
    Exigible Coactivamente 16/03/2020 20/03/2020 4 0230010001234
    Eventos
    """
    etapas = _parse_etapas(texto)
    descs = [e.descripcion for e in etapas]
    assert "Emitido" in descs
    assert "Notificado" in descs
    assert "Exigible Coactivamente" in descs


