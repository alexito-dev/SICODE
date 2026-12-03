"""Todas las páginas principales cargan con sesión iniciada."""
import pytest

from credenciales import CLAVE_INCORRECTA

PAGINAS = [
    "/",
    "/agregar/",
    "/autodoc/",
    "/boletin/",
    "/bpsearch/",
    "/compromisos/",
    "/csv2excel/",
    "/datamask/",
    "/doccheck/",
    "/docly/",
    "/formexp/",
    "/mefproy/",
    "/notivalores/",
    "/odi/",
    "/piloto/",
    "/prex/",
    "/repositorio/",
    "/ribot/",
    "/scadbot/",
    "/scandoc/",
    "/seace/",
    "/signa/",
]


@pytest.mark.parametrize("ruta", PAGINAS)
def test_pagina_carga(client, ruta):
    r = client.get(ruta)
    assert r.status_code == 200
    assert "<html" in r.text.lower()


def test_login_page_publica(app_modulo):
    from fastapi.testclient import TestClient

    r = TestClient(app_modulo.app).get("/login")
    assert r.status_code == 200


def test_credenciales_invalidas(app_modulo):
    from fastapi.testclient import TestClient

    r = TestClient(app_modulo.app).post("/login", data={"username": "tester", "password": CLAVE_INCORRECTA})
    assert "incorrectos" in r.text
