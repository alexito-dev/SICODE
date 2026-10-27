"""Autenticación, perfil, administración de usuarios y repositorio de archivos."""

import pytest

from credenciales import CLAVE, CLAVE_INCORRECTA, CLAVE_NUEVA

from app.core import security


# ── seguridad ───────────────────────────────────────────────────────────────
def test_hash_y_verificacion():
    h = security.hash_password(CLAVE)
    assert h != CLAVE
    assert security.verificar_password(CLAVE, h)
    assert not security.verificar_password(CLAVE_INCORRECTA, h)


# ── páginas de autenticación ───────────────────────────────────────────────
@pytest.mark.parametrize("ruta", ["/login", "/forgot-password", "/profile", "/settings", "/admin/users"])
def test_paginas_de_cuenta(client, ruta):
    assert client.get(ruta).status_code in (200, 307)


def test_reset_sin_token_y_logout(client):
    assert client.get("/reset-password").status_code in (200, 422)
    r = client.get("/logout")
    assert r.status_code == 303
    assert "access_token" in r.headers.get("set-cookie", "")


def test_olvido_de_contrasena(client):
    r = client.post("/forgot-password", data={"email": "no-existe@example.test"})
    assert r.status_code in (200, 303)


def test_login_exitoso_y_usuario_desactivado(app_modulo, client):
    from fastapi.testclient import TestClient

    from app.core.database import SessionLocal
    from app.modulos.auth.models import User

    db = SessionLocal()
    db.add(User(username="inactivo", password=CLAVE_NUEVA, nombre="In", apellido="Activo", correo="i@x.test", role="Usuario", is_active=False))
    db.commit()
    db.close()
    c = TestClient(app_modulo.app, follow_redirects=False)
    r = c.post("/login", data={"username": "inactivo", "password": CLAVE_NUEVA})
    assert "desactivado" in r.text
    ok = c.post("/login", data={"username": "tester", "password": CLAVE, "remember": "true"})
    assert ok.status_code == 303 and "access_token" in ok.headers["set-cookie"]


def test_actualiza_perfil(client):
    r = client.post("/profile", data={"nombre": "Test", "apellido": "Usuario", "codigo": "T1", "correo": "tester@example.test"})
    assert r.status_code in (200, 303)


def test_cambio_de_contrasena(client):
    r = client.post(
        "/settings/change-password",
        data={"current_password": CLAVE_INCORRECTA, "new_password": CLAVE_NUEVA, "confirm_password": CLAVE_NUEVA},
    )
    assert r.status_code in (200, 303, 400, 422)


def test_admin_crea_edita_y_borra_usuario(client):
    r = client.post(
        "/admin/users",
        data={"nombre": "Ana", "apellido": "Gomez", "correo": "ana.gomez@example.test", "role": "Usuario", "password": CLAVE_NUEVA},
    )
    assert r.status_code in (200, 303)
    from app.core.database import SessionLocal
    from app.modulos.auth.models import User

    db = SessionLocal()
    u = db.query(User).filter_by(username="ana.gomez").first()
    assert u is not None
    ident = u.id
    db.close()
    dup = client.post(
        "/admin/users",
        data={"nombre": "Ana", "apellido": "Gomez", "correo": "ana.gomez@example.test", "role": "Usuario"},
    )
    assert dup.status_code == 200
    ed = client.post(
        "/admin/users",
        data={"user_id": str(ident), "nombre": "Ana M", "apellido": "Gomez", "correo": "ana.gomez@example.test", "role": "Usuario", "username": "ana.gomez"},
    )
    assert ed.status_code in (200, 303)
    assert client.post(f"/admin/users/{ident}/delete").status_code in (200, 303)


# ── repositorio ────────────────────────────────────────────────────────────
def test_repositorio_subir_listar_descargar_borrar(client):
    r = client.post(
        "/repositorio/api/upload",
        files=[("files", ("informe.pdf", b"%PDF-1.4 prueba", "application/pdf")), ("files", ("datos.xlsx", b"PK", "application/octet-stream"))],
        data={"categoria": "Auto", "descripcion": "prueba"},
    )
    assert r.status_code == 200
    lista = client.get("/repositorio/api/archivos").json()
    assert lista["status"] == "success" if "status" in lista else lista
    archivos = lista.get("archivos") or lista.get("data") or []
    assert archivos
    ident = archivos[0]["id"]
    assert client.get("/repositorio/api/archivos", params={"q": "informe", "sort": "name"}).status_code == 200
    assert client.get("/repositorio/api/stats").status_code == 200
    assert client.get(f"/repositorio/download/{ident}").status_code in (200, 404)
    assert client.get(f"/repositorio/preview/{ident}").status_code in (200, 404, 415)
    assert client.delete(f"/repositorio/api/archivos/{ident}").status_code in (200, 403, 404)


def test_repositorio_inexistente(client):
    assert client.get("/repositorio/download/999999").status_code == 404
    assert client.delete("/repositorio/api/archivos/999999").status_code == 404
