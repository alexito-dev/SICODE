"""Configuración de pruebas: base de datos temporal y cliente con sesión iniciada."""
import os
import sys
import tempfile

import pytest

from credenciales import CLAVE

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

_RAIZ_DATOS = tempfile.mkdtemp(prefix="sicode_test_")
os.environ["SICODE_ROOT"] = _RAIZ_DATOS  # los datos de las pruebas nunca tocan la carpeta real de SICODE
_DB = os.path.join(_RAIZ_DATOS, "test.db")
os.environ["DATABASE_URL"] = "sqlite:///" + _DB.replace(chr(92), "/")


@pytest.fixture(scope="session")
def app_modulo():
    from app.core.database import Base, SessionLocal, engine
    import app.main as main
    from app.modulos.auth.models import User

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    if not db.query(User).filter_by(username="tester").first():
        db.add(
            User(
                username="tester",
                password=CLAVE,
                codigo="T1",
                nombre="Test",
                apellido="Usuario",
                correo="tester@example.test",
                role="Administrador",
                is_active=True,
            )
        )
        db.commit()
    db.close()
    return main


@pytest.fixture()
def client(app_modulo):  # una sesion nueva por prueba (algunas cierran sesion)
    from fastapi.testclient import TestClient

    c = TestClient(app_modulo.app, follow_redirects=False)
    r = c.post("/login", data={"username": "tester", "password": CLAVE})
    assert r.status_code == 303
    return c
