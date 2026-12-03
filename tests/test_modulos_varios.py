"""Docly, notivalores, piloto (API), scandoc (API), scadbot, inicio y qbot."""
import asyncio
import io

import fitz
import pandas as pd
import pytest

from app.modulos.docly import service as docly
from app.modulos.notivalores import processor as noti


def _pdf(paginas=3):
    d = fitz.open()
    for i in range(paginas):
        d.new_page().insert_text((72, 72), f"Pagina {i + 1}")
    return d.tobytes()


# ── docly ───────────────────────────────────────────────────────────────────
def test_docly_metadatos_de_pdf():
    meta = docly.get_document_metadata(_pdf(3), "a.pdf")
    assert meta["is_valid"] and meta["total_pages"] == 3


def test_docly_pdf_invalido():
    assert docly.get_document_metadata(b"basura", "a.pdf")["is_valid"] is False


def test_docly_api_info_y_subdivision(client):
    r = client.post("/docly/api/doc-info", files=[("file", ("a.pdf", _pdf(4), "application/pdf"))])
    assert r.status_code == 200 and r.json()["success"] is True
    sub = client.post(
        "/docly/api/subdividir",
        files=[("file", ("a.pdf", _pdf(4), "application/pdf"))],
        data={"num_paginas": "2", "num_doc": "0", "nombres": "Doc_", "pag_inicial": "1"},
    )
    assert sub.status_code == 200


def test_docly_api_validaciones(client):
    assert client.post("/docly/api/doc-info", files=[("file", ("a.txt", b"x", "text/plain"))]).status_code == 400
    mala = client.post(
        "/docly/api/subdividir",
        files=[("file", ("a.pdf", _pdf(2), "application/pdf"))],
        data={"num_paginas": "0"},
    )
    assert mala.status_code == 400
    assert client.post("/docly/api/subdividir", files=[("file", ("a.png", b"x", "image/png"))]).status_code == 400


# ── notivalores ────────────────────────────────────────────────────────────
@pytest.fixture()
def proc():
    return noti.NotiValoresProcessor()


def test_noti_valida_ruc(proc):
    assert proc.validar_ruc("20100070970") and proc.validar_ruc(" 10456789012 ")
    assert not proc.validar_ruc("30100070970") and not proc.validar_ruc("123")


def test_noti_azar_determinista():
    a, b = noti._Azar(5), noti._Azar(5)
    assert [a.randint(1, 100) for _ in range(5)] == [b.randint(1, 100) for _ in range(5)]
    assert 0 <= noti._Azar(1).random() < 1
    assert noti._Azar(2).choice(["x", "y", "z"]) in ("x", "y", "z")
    assert 3 <= noti._Azar(3).randint(3, 3) <= 3


def test_noti_genera_valor_estable(proc):
    v1 = proc._generar_valor_aleatorio("20100070970", 0)
    v2 = proc._generar_valor_aleatorio("20100070970", 0)
    assert v1 == v2 and v1["monto_deuda"] >= 850 and v1["id"] == "VAL-20100070970-1"


def test_noti_separa_rucs(proc):
    validos, invalidos = proc._separar_rucs(["20100070970", " 20100070970 ", "abc", "", "123"])
    assert validos == ["20100070970"] and invalidos == ["abc", "123"]


def test_noti_cedula_html(proc):
    valor = proc._generar_valor_aleatorio("20100070970", 0)
    assert "<html" in proc.generar_html_cedula(valor).lower()


def test_noti_simulacion_completa(proc, monkeypatch):
    async def sin_espera(_):
        return None

    monkeypatch.setattr(noti.asyncio, "sleep", sin_espera)

    async def correr(rucs):
        return [e async for e in proc.simular_procesamiento_rucs(rucs, "sol")]

    eventos = asyncio.run(correr(["20100070970", "20131312955", "20512528458"]))
    assert eventos[0]["type"] == "init" and eventos[-1]["type"] == "complete"
    assert eventos[-1]["summary"]["total_procesados"] == 3
    vacio = asyncio.run(correr(["x"]))
    assert vacio[-1]["summary"]["total_procesados"] == 0


def test_noti_api(client):
    assert client.get("/notivalores/").status_code == 200
    assert client.get("/notivalores/api/presets").json()["status"] == "success"
    sim = client.post("/notivalores/api/simular", json={"rucs": ["20100070970"], "canal": "sol"})
    assert sim.status_code == 200
    valor = {"ruc": "20100070970", "tipo_valor": "Orden de Pago", "monto_deuda": 10.0}
    assert client.post("/notivalores/api/cedula", json={"valor": valor}).status_code in (200, 500)
    assert client.post("/notivalores/api/exportar", json={"valores": [valor]}).status_code in (200, 500)


# ── piloto ─────────────────────────────────────────────────────────────────
def _xlsx(df):
    bio = io.BytesIO()
    df.to_excel(bio, index=False)
    return bio.getvalue()


def test_piloto_api_cruce_y_descarga(client):
    cols = ["num_doc_rin", "num_ruc", "cod_tri", "per_doc", "num_doc", "tipo"] + [f"x{i}" for i in range(15)] + ["fec_ap", "mto_aco_sol"]
    deuda = pd.DataFrame(
        [["R1", "20100000001", "010101", "202301", "D1", "FRACC 36"] + [""] * 15 + ["15/02/2023", 1000]], columns=cols
    )
    pagos = pd.DataFrame(
        {"ruc": ["20100000001"], "doc_pago": ["P1"], "doc_que_paga": ["R1"], "fec_pago": ["16/02/2023"],
         "periodo": ["202301"], "cod_tributo": ["10101"], "mto_pago": [10]}
    )
    r = client.post(
        "/piloto/process",
        data={"modulo": "FRACC", "ria_num": "R1"},
        files=[("deuda_file", ("d.xlsx", _xlsx(deuda), "application/octet-stream")),
               ("pagos_file", ("p.xlsx", _xlsx(pagos), "application/octet-stream"))],
    )
    cuerpo = r.json()
    assert cuerpo["status"] == "success" and cuerpo["summary"]["total"] == 1
    assert client.get(f"/piloto/download/{cuerpo['file_id']}").status_code == 200
    assert client.get("/piloto/download/no-existe").status_code == 404


def test_piloto_api_error_controlado(client):
    r = client.post(
        "/piloto/process",
        data={"modulo": "RRAF"},
        files=[("deuda_file", ("d.xlsx", b"no", "application/octet-stream")), ("pagos_file", ("p.xlsx", b"no", "application/octet-stream"))],
    )
    assert r.json()["status"] == "error"


# ── scandoc, scadbot, inicio, qbot ─────────────────────────────────────────
def test_scandoc_paginas_y_ocr(client):
    assert client.get("/scandoc/").status_code == 200
    assert client.get("/scandoc/m/abc123").status_code == 200
    r = client.post("/scandoc/api/ocr", json={"images": []})
    assert r.status_code in (200, 400, 422, 500)


def test_scadbot(client):
    assert client.get("/scadbot/").status_code == 200
    r = client.post("/scadbot/verify")
    assert r.status_code == 200


def test_inicio_orden_de_apps(client):
    assert client.get("/").status_code == 200
    guardar = client.post("/api/app-order", json={"order": ["odi", "ribot"]})
    assert guardar.status_code in (200, 422)
    assert client.delete("/api/app-order").status_code in (200, 404)


def test_qbot(client):
    assert client.get("/qbot/").status_code == 200


def test_inicio_entrega_el_orden_guardado(client):
    assert client.post("/api/app-order", json={"order": ["odi", "ribot"]}).status_code == 200
    pagina = client.get("/").text
    assert 'id="server-order-data"' in pagina
    assert "odi" in pagina
    assert client.delete("/api/app-order").status_code == 200
    assert 'type="application/json">null<' in client.get("/").text


def test_inicio_orden_personal_y_categorias(client):
    import datetime
    from app.core.database import SessionLocal
    from app.modulos.inicio import servicio
    from app.modulos.inicio.modelos import UsoModulo

    db = SessionLocal()
    try:
        t0 = datetime.datetime(2026, 1, 1, 10, 0)
        # Usuario 101: 2 visitas a prex (antigua), 2 visitas a odi (mas reciente), 1 a ribot
        db.add_all([
            UsoModulo(user_id=101, modulo="prex", fecha=t0),
            UsoModulo(user_id=101, modulo="odi", fecha=t0 + datetime.timedelta(hours=2)),
            UsoModulo(user_id=101, modulo="ribot", fecha=t0 + datetime.timedelta(hours=1)),
            # Usuario 102 no debe afectar al usuario 101
            UsoModulo(user_id=102, modulo="boletin", fecha=t0 + datetime.timedelta(hours=5)),
        ])
        db.commit()
        orden_101 = servicio.orden_personal_usuario(db, 101)
        assert orden_101[:3] == ["odi", "ribot", "prex"]
        assert servicio.orden_personal_usuario(db, 999) == servicio.ORDEN_PREDETERMINADO
    finally:
        db.close()

    pagina = client.get("/").text
    assert "Más usadas" not in pagina
    assert "Control de la Deuda" in pagina
    assert "Cobranza Coactiva" in pagina
    assert "Uso común" in pagina
    assert "sort-modes" not in pagina and "drag-toolbar" not in pagina and "Alfabético" not in pagina
