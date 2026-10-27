"""Compromisos de pago: API de llamadas, resumen y exportación."""
import datetime as dt
from types import SimpleNamespace

from app.modulos.compromisos import router as comp

HOY = dt.date(2025, 1, 10)


def _fila(**kw):
    base = dict(fecha_compromiso=None, monto_compromiso=None, resultado="x", estado="Pendiente",
                estado_efectivo="Pendiente", proxima_llamada=None)
    return SimpleNamespace(**{**base, **kw})


def test_resumen():
    filas = [
        _fila(fecha_compromiso=HOY, monto_compromiso=10, resultado="Contestó"),
        _fila(fecha_compromiso=HOY, monto_compromiso=5, estado="Cumplido", estado_efectivo="Cumplido", proxima_llamada=HOY),
        _fila(fecha_compromiso=dt.date(2024, 1, 1), monto_compromiso=7, estado_efectivo="Vencido"),
        _fila(proxima_llamada=dt.date(2026, 1, 1)),
    ]
    assert comp._resumen(filas, HOY) == {
        "llamadas": 4, "contestadas": 1, "compromisos": 3, "monto_total": 22, "monto_pendiente": 10,
        "monto_vencido": 7, "monto_cumplido": 5, "vencen_hoy": 1, "por_llamar": 1,
    }


def test_resumen_vacio():
    assert comp._resumen([], HOY)["llamadas"] == 0


def test_fechas():
    assert comp._fecha("2026-03-05T10:00") == dt.date(2026, 3, 5)
    assert comp._fecha("") is None


def test_crud_de_llamadas(client):
    r = client.post("/compromisos/api/llamadas", json={"ruc": "20131312955", "fecha_compromiso": "2026-10-01", "monto_compromiso": 80})
    assert r.status_code == 200
    ident = r.json()["data"]["id"]
    lista = client.get("/compromisos/api/llamadas").json()
    assert lista["status"] == "success" and lista["resumen"]["llamadas"] >= 1
    filtrada = client.get("/compromisos/api/llamadas", params={"q": "20131312955"}).json()
    assert len(filtrada["data"]) >= 1
    up = client.put(f"/compromisos/api/llamadas/{ident}", json={"ruc": "20131312955", "estado": "Cumplido", "monto_compromiso": 80})
    assert up.status_code == 200
    assert client.get("/compromisos/api/exportar").content[:2] == b"PK"
    assert client.delete(f"/compromisos/api/llamadas/{ident}").status_code == 200
    assert client.delete(f"/compromisos/api/llamadas/{ident}").status_code == 404


def test_validaciones(client):
    assert client.post("/compromisos/api/llamadas", json={"ruc": "1"}).status_code == 400
    r = client.post("/compromisos/api/llamadas", json={"ruc": "20131312955", "fecha_compromiso": "mala"})
    assert r.status_code == 400
