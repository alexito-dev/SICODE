"""MEF Proyectos y SEACE: consultas externas simuladas."""
import asyncio
import io
import json
from types import SimpleNamespace

import openpyxl
import pandas as pd
import pytest

from app.modulos.mefproy import service as mef
from app.modulos.seace import seace_service as seace


def _proc(stdout="", stderr="", rc=0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=rc)


# ── MEF: servicio ───────────────────────────────────────────────────────────
GRID_EJEC = {"d": {"rows": [
    {"id": "1", "cell": ["123", "S1", "COLEGIO NUEVO", "1000.5", "500", "250", "x", "300"]},
    {"id": "2", "cell": ["", "S2", "Hospital", "", "", "", "", ""]},
    {"id": "3", "cell": ["corto"]},
    {"id": "4", "cell": ["1", "2", "3", "abc", "1", "1", "1", "1"]},
], "records": 4, "total": 1, "page": 1}}


@pytest.fixture()
def svc(monkeypatch):
    s = mef.MEFProyService()
    return s


def test_mef_detecta_sector():
    assert mef.detectar_sector("Mejoramiento de colegio primario")
    assert isinstance(mef.detectar_sector("xyz"), dict)


def test_mef_celdas_y_urls():
    assert mef._num("") == pytest.approx(0.0) and mef._num("3.5") == pytest.approx(3.5)
    assert mef._ficha_url("123", "") .endswith("123")
    assert mef._ficha_url("", "") is None


def test_mef_parsea_filas_incompletas():
    filas = mef._parsear_filas(GRID_EJEC["d"]["rows"], 8, mef._fila_ejecucion)
    assert len(filas) == 2 and filas[0]["avance_porcentaje"] == pytest.approx(50.0)


def test_mef_ejecucion_banco_ranking_detalle(svc, monkeypatch):
    monkeypatch.setattr(svc, "_call_webmethod", lambda *a, **k: GRID_EJEC)
    ej = svc.obtener_ejecucion("818", "2026")
    assert ej["status"] == "success" and ej["totales_pagina"]["pim_total"] == pytest.approx(500.0)
    banco = svc.obtener_banco_proyectos("818", "2026")
    assert banco["total_records"] == 4
    monkeypatch.setattr(svc, "_call_webmethod", lambda *a, **k: {"d": [{"dgpp": "1", "snip": "2", "nombre": "Colegio", "pim": "10"}]})
    assert svc.obtener_ranking()[0]["pim"] == pytest.approx(10.0)
    monkeypatch.setattr(svc, "_call_webmethod", lambda *a, **k: {"d": {"rows": [{"cell": ["2024", "1", "2", "3", "4", "5", "6", "7"]}]}})
    assert svc.obtener_detalle_proyecto("818", "P1")[0]["trim4"] == pytest.approx(5.0)
    monkeypatch.setattr(svc, "_call_webmethod", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    assert svc.obtener_ranking() == []


def test_mef_periodos_y_presets(svc):
    assert svc.obtener_presets_ue()
    assert isinstance(svc.obtener_periodos("Ejecucion"), list)


def test_mef_excel_de_ejecucion_y_banco(svc):
    proyectos = [{"cod_dgpp": "1", "cod_snip": "S", "nom_proyecto": "Proy", "costo_proyecto": 10, "pim": 5, "devengado": 2,
                  "devengado_acumulado": 3, "fecha_registro": "01/01/2020", "fecha_viabilidad": "02/02/2020", "monto_viabilidad": 9}]
    for vista in ("ejecucion", "banco"):
        datos = svc.generar_excel_xlsx(proyectos, "818", "2026", vista)
        wb = openpyxl.load_workbook(io.BytesIO(datos))
        assert wb.active["A1"].value.startswith("SISTEMA")
    vacio = svc.generar_excel_xlsx([], "9999", "2026", "ejecucion")
    assert vacio[:2] == b"PK"


def test_mef_motores_de_consulta(svc, monkeypatch):
    monkeypatch.setattr(mef.subprocess, "run", lambda *a, **k: _proc(stdout=json.dumps({"d": "ok"})))
    assert svc._call_webmethod_curl("GetX", {"a": 1})["d"] == "ok"
    assert svc._call_webmethod_powershell("GetX", {"a": 1})["d"] == "ok"
    monkeypatch.setattr(mef.subprocess, "run", lambda *a, **k: _proc(stderr="mal", rc=1))
    with pytest.raises(Exception, match="falló"):
        svc._call_webmethod_curl("GetX", {})
    with pytest.raises(Exception, match="falló"):
        svc._call_webmethod_powershell("GetX", {})
    monkeypatch.setattr(mef.subprocess, "run", lambda *a, **k: _proc(stdout="no json", rc=0))
    with pytest.raises(Exception):
        svc._call_webmethod_curl("GetX", {})


def test_mef_conmuta_de_motor(svc, monkeypatch):
    monkeypatch.setattr(svc, "_call_webmethod_curl", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("curl")))
    monkeypatch.setattr(mef.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("red")))
    monkeypatch.setattr(svc, "_call_webmethod_powershell", lambda *a, **k: {"d": "ps"})
    assert svc._call_webmethod("GetX", {})["d"] == "ps"
    monkeypatch.setattr(svc, "_call_webmethod_powershell", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ps")))
    monkeypatch.setattr(mef.time if hasattr(mef, "time") else __import__("time"), "sleep", lambda s: None)
    with pytest.raises(TimeoutError):
        svc._call_webmethod("GetX", {})


# ── MEF: API ────────────────────────────────────────────────────────────────
def test_mef_api(client, monkeypatch):
    from app.modulos.mefproy import router as r

    monkeypatch.setattr(r.service, "_call_webmethod", lambda *a, **k: GRID_EJEC)
    assert client.get("/mefproy/").status_code == 200
    assert client.get("/mefproy/api/presets").status_code == 200
    assert client.get("/mefproy/api/periodos").status_code == 200
    assert client.get("/mefproy/api/ejecucion", params={"q": "colegio"}).status_code == 200
    assert client.get("/mefproy/api/banco").status_code == 200
    assert client.get("/mefproy/api/ranking").status_code == 200
    assert client.get("/mefproy/api/detalle", params={"id_ue": "818", "cod_proyecto": "P1"}).status_code == 200
    exp = client.post("/mefproy/api/exportar", json={"proyectos": [], "id_ue": "818", "periodo": "2026", "tipo_vista": "ejecucion"})
    assert exp.status_code in (200, 422)


# ── SEACE: servicio ─────────────────────────────────────────────────────────
CONTRATOS = [
    {"fecha_prevista_de_fin_de_contrato": "05/03/2026", "monto_del_contrato_original": 1234.5, "miembros_consorcio": "A|B|C", "_ruc_prov": "1", "_nom_prov": "P"},
    {"fecha_prevista_de_fin_de_contrato": "2026-01-02T10:00:00", "monto_del_contrato_original": "abc"},
    {"fecha_prevista_de_fin_de_contrato": "01/01/2020"},
    {"fecha_prevista_de_fin_de_contrato": "basura"},
    {},
]


def test_seace_filtra_contratos_por_fecha():
    r = seace.process_contracts([dict(c) for c in CONTRATOS], None)
    assert len(r) == 2 and r[0]["MONTO"] == "S/. 1,234.50" and r[0]["MIEMBROS CONSORCIO"] == "A|B"
    assert seace.process_contracts([dict(c) for c in CONTRATOS], "2026-02-01")[0]["PROVEEDOR"] == "P"
    assert seace.process_contracts([dict(c) for c in CONTRATOS], "mala fecha") == r


def test_seace_utilidades():
    assert seace._formatear_monto(None) == "" and seace._formatear_monto("x") == "x"
    assert seace._limpiar_miembros("A|B") == "A" and seace._limpiar_miembros("") == ""
    assert seace._fecha_contrato(None) is None and seace._fecha_contrato("2026-01-02T00:00:00")


def test_seace_excel_y_dataframes():
    datos, fallidos, simple = seace.generate_excel_bytes(seace.process_contracts([dict(c) for c in CONTRATOS]), [{"ruc": "1", "reason": "x"}])
    assert list(fallidos.columns) == ["RUC", "Motivo"] and "MONTO" in simple.columns
    assert seace.generate_excel_bytes([], None)[0].empty


def test_seace_fetch_y_procesamiento(monkeypatch):
    paginas = iter([
        {"proveedorE02": {"ruc_proveedor": "20", "razon_social_proveedor": "X"}, "contratosE01": [{"fecha_prevista_de_fin_de_contrato": "05/03/2026"}], "searchInfo": {"pageTotal": 2}},
        {"contratosE01": [{"fecha_prevista_de_fin_de_contrato": "06/03/2026"}], "searchInfo": {"pageTotal": 2}},
    ])

    async def fake_ps(url):
        return next(paginas)

    async def sin_pausa(_):
        return None

    monkeypatch.setattr(seace, "fetch_with_powershell", fake_ps)
    monkeypatch.setattr(seace.asyncio, "sleep", sin_pausa)
    contratos = asyncio.run(seace.fetch_contracts_for_ruc("20100070970"))
    assert len(contratos) == 2 and contratos[0]["_nom_prov"] == "X"

    async def con_error(url):
        return {"error": "boom"}

    monkeypatch.setattr(seace, "fetch_with_powershell", con_error)
    with pytest.raises(Exception, match="boom"):
        asyncio.run(seace.fetch_contracts_for_ruc("20100070970"))

    async def lista(ruc):
        return [{"fecha_prevista_de_fin_de_contrato": "05/03/2026"}] if ruc == "20100070970" else []

    monkeypatch.setattr(seace, "fetch_contracts_for_ruc", lista)
    r = asyncio.run(seace.process_rucs(["20100070970", "20100070971", "abc"]))
    assert r["success_rucs"] == ["20100070970"] and len(r["failed_rucs"]) == 2


def test_seace_powershell(monkeypatch):
    monkeypatch.setattr(seace.subprocess, "run", lambda *a, **k: _proc(stdout='{"a": 1}'))
    assert asyncio.run(seace.fetch_with_powershell("https://x")) == {"a": 1}
    monkeypatch.setattr(seace.subprocess, "run", lambda *a, **k: _proc(stderr="mal", rc=1))
    assert "error" in asyncio.run(seace.fetch_with_powershell("https://x"))
    monkeypatch.setattr(seace.subprocess, "run", lambda *a, **k: _proc(stdout=""))
    assert asyncio.run(seace.fetch_with_powershell("https://x")) is None
    monkeypatch.setattr(seace.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("x")))
    assert "error" in asyncio.run(seace.fetch_with_powershell("https://x"))


# ── SEACE: API ──────────────────────────────────────────────────────────────
def test_seace_api(client, monkeypatch):
    from app.modulos.seace import router as r

    async def fake_rucs(rucs, start_date):
        return {"results": [{"RUC": x} for x in rucs[:1]], "success_rucs": rucs[:1], "failed_rucs": [{"ruc": x, "reason": "mal"} for x in rucs[1:]]}

    def fake_gen(results, failed):
        return (pd.DataFrame({"RUC": [x["RUC"] for x in results], "X": 1}),
                pd.DataFrame({"RUC": [f["ruc"] for f in failed], "Motivo": [f["reason"] for f in failed]}),
                pd.DataFrame({"RUC": [x["RUC"] for x in results], "Y": 2}))

    monkeypatch.setattr(r, "process_rucs", fake_rucs)
    monkeypatch.setattr(r, "generate_excel_bytes", fake_gen)
    assert client.get("/seace/").status_code == 200
    ok = client.post("/seace/process", data={"rucs": "20100070970\n20100070971"})
    assert ok.status_code == 200 and ok.json()["status"] == "success"
    assert client.get(ok.json()["download_url"]).status_code == 200
    assert client.post("/seace/process", data={"rucs": "abc"}).status_code == 400
    lista = client.post("/seace/process", files=[("file", ("l.txt", b"20100070970\n", "text/plain"))])
    assert lista.status_code == 200
    directorio = pd.DataFrame({"DIRECTORIO": ["D1"], "RUC": ["20999999991"], "RAZON SOCIAL": ["C"], "DEUDA TOTAL": [1],
                               "DEUDA COBRANZA COACTIVA": [1], "num_doc_ident": ["20100070970"]})
    bio = io.BytesIO()
    directorio.to_excel(bio, index=False)
    cruce = client.post("/seace/process", data={"rucs": "20100070970"}, files=[("file_cruce", ("d.xlsx", bio.getvalue(), "application/octet-stream"))])
    assert cruce.status_code == 200 and "cruce_url" in cruce.json()
    assert client.get("/seace/download/no-existe.xlsx").status_code in (404, 200)
