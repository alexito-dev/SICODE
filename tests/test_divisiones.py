"""Division de las personas y ranking 'Mas usadas' del inicio (segun uso real, sin asociar apps a divisiones)."""
import datetime
import sqlite3

from sqlalchemy import create_engine

from app.core import divisiones
from app.core.database import SessionLocal, migrar_esquema
from app.modulos.auth.models import User
from app.modulos.inicio import servicio
from app.modulos.inicio.modelos import UsoModulo

# Fecha futura para que estas pruebas no se mezclen con visitas reales de otras pruebas.
AHORA = datetime.datetime(2100, 1, 1, 12, 0)


def test_normalizar_division():
    assert divisiones.normalizar_division(" Control ") == "control"
    assert divisiones.normalizar_division("COBRANZA") == "cobranza"
    assert divisiones.normalizar_division("ambas") == "ambas"
    assert divisiones.normalizar_division("general") is None
    assert divisiones.normalizar_division("") is None
    assert divisiones.normalizar_division(None) is None


def test_migracion_agrega_columna_sin_perder_datos(tmp_path):
    ruta = tmp_path / "vieja.db"
    con = sqlite3.connect(ruta)
    con.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, role TEXT)")
    con.execute("INSERT INTO users (username, role) VALUES ('a', 'Colaborador')")
    con.commit()
    con.close()

    eng = create_engine("sqlite:///" + str(ruta).replace("\\", "/"))
    migrar_esquema(eng)
    migrar_esquema(eng)  # idempotente

    con = sqlite3.connect(ruta)
    assert con.execute("SELECT username, division FROM users").fetchall() == [("a", None)]
    con.close()


def test_modulo_de_ruta():
    assert servicio.modulo_de_ruta("/doccheck") == "doccheck"
    assert servicio.modulo_de_ruta("/doccheck/") == "doccheck"
    assert servicio.modulo_de_ruta("/doccheck/process") is None  # subrutas y APIs no cuentan
    assert servicio.modulo_de_ruta("/login") is None
    assert servicio.modulo_de_ruta("/") is None


def _usuario(db, username, division):
    u = User(username=username, password="x", nombre=username, apellido="T", correo=f"{username}@e.test",
             role="Colaborador", division=division, is_active=True)
    db.add(u)
    db.commit()
    return u.id


def _visitas(db, user_id, modulo, veces):
    for _ in range(veces):
        db.add(UsoModulo(user_id=user_id, modulo=modulo, fecha=AHORA))
    db.commit()


def test_registrar_uso_con_antirrebote():
    db = SessionLocal()
    try:
        uid = _usuario(db, "uso_rebote", None)
        base = datetime.datetime(2099, 1, 1, 8, 0)
        assert servicio.registrar_uso(db, uid, "/piloto", base) is True
        assert servicio.registrar_uso(db, uid, "/piloto/", base + datetime.timedelta(minutes=1)) is False
        assert servicio.registrar_uso(db, uid, "/piloto", base + datetime.timedelta(minutes=10)) is True
        assert servicio.registrar_uso(db, uid, "/login", base) is False
        assert db.query(UsoModulo).filter_by(user_id=uid).count() == 2
    finally:
        db.close()


def test_mas_usadas_por_division():
    db = SessionLocal()
    try:
        ctl = _usuario(db, "uso_ctl", "control")
        cob = _usuario(db, "uso_cob", "cobranza")
        amb = _usuario(db, "uso_amb", "ambas")
        _visitas(db, ctl, "gradualidad", 5)
        _visitas(db, ctl, "seace", 3)
        _visitas(db, cob, "piloto", 6)
        _visitas(db, cob, "compromisos", 4)
        _visitas(db, cob, "seace", 1)  # por debajo del minimo
        _visitas(db, amb, "doccheck", 2)

        assert servicio.mas_usadas(db, "control", AHORA) == ["gradualidad", "seace", "doccheck"]
        assert servicio.mas_usadas(db, "cobranza", AHORA) == ["piloto", "compromisos", "doccheck"]
        # sin division o ambas: se cuenta todo el portal
        general = servicio.mas_usadas(db, None, AHORA)
        assert general[:2] == ["piloto", "gradualidad"]
        assert servicio.mas_usadas(db, "ambas", AHORA) == general
        # fuera de la ventana de 60 dias no cuenta
        assert servicio.mas_usadas(db, "control", AHORA + datetime.timedelta(days=61)) == []
    finally:
        db.close()


def test_mas_usadas_con_poca_data():
    db = SessionLocal()
    try:
        solo = _usuario(db, "uso_solo", "control")
        lejos = datetime.datetime(2200, 1, 1)
        db.add_all([UsoModulo(user_id=solo, modulo="odi", fecha=lejos) for _ in range(3)])
        db.add(UsoModulo(user_id=solo, modulo="qbot", fecha=lejos))  # 1 visita: aun no cuenta
        db.commit()
        assert servicio.mas_usadas(db, "control", lejos) == ["odi"]
        assert servicio.mas_usadas(db, "control", lejos + datetime.timedelta(days=90)) == []  # sin datos
    finally:
        db.close()


def test_destacadas_iniciales_sin_datos():
    db = SessionLocal()
    try:
        lejos = datetime.datetime(2300, 1, 1)
        assert servicio.destacadas(db, "cobranza", lejos) == ["odi", "seace", "compromisos", "doccheck"]
        assert servicio.destacadas(db, "control", lejos) == ["gradualidad", "ribot", "boletin", "doccheck"]
        # ambas divisiones o apoyo: las de las dos
        union = ["gradualidad", "ribot", "boletin", "odi", "seace", "compromisos", "doccheck"]
        assert servicio.destacadas(db, "ambas", lejos) == union
        assert servicio.destacadas(db, None, lejos) == union
    finally:
        db.close()


def test_destacadas_el_uso_real_va_primero():
    db = SessionLocal()
    try:
        u = _usuario(db, "uso_real", "cobranza")
        futuro = datetime.datetime(2400, 1, 1)
        db.add_all([UsoModulo(user_id=u, modulo="piloto", fecha=futuro) for _ in range(5)])
        db.commit()
        # piloto (uso real) primero, luego las iniciales de cobranza sin repetir
        assert servicio.destacadas(db, "cobranza", futuro) == ["piloto", "odi", "seace", "compromisos", "doccheck"]
    finally:
        db.close()


def test_textos_seccion():
    assert "Control de la Deuda" in servicio.textos_seccion("control")[1]
    assert "Cobranza Coactiva" in servicio.textos_seccion("cobranza")[1]
    assert servicio.textos_seccion(None)[1] == "Lo que más se usa en el portal"


def test_inicio_y_registro_de_visitas(app_modulo):
    from fastapi.testclient import TestClient

    from credenciales import CLAVE

    client = TestClient(app_modulo.app, follow_redirects=False)  # sesion propia (otras pruebas cierran la compartida)
    assert client.post("/login", data={"username": "tester", "password": CLAVE}).status_code == 303
    r = client.get("/")
    assert r.status_code == 200
    assert 'id="smart-order-data"' in r.text and 'id="modulesContainer"' in r.text
    assert "division-panel" not in r.text  # sin paneles por division

    db = SessionLocal()
    try:
        tester = db.query(User).filter_by(username="tester").first().id
        antes = db.query(UsoModulo).filter_by(user_id=tester, modulo="csv2excel").count()
    finally:
        db.close()
    assert client.get("/csv2excel/").status_code == 200
    db = SessionLocal()
    try:
        assert db.query(UsoModulo).filter_by(user_id=tester, modulo="csv2excel").count() == antes + 1
    finally:
        db.close()


def test_asignar_division_a_usuario(client):
    datos = {
        "nombre": "Div",
        "apellido": "Prueba",
        "correo": "divprueba@example.test",
        "username": "divprueba",
        "role": "Colaborador",
        "division": "cobranza",
    }
    assert client.post("/admin/users", data=datos).status_code == 303

    db = SessionLocal()
    try:
        u = db.query(User).filter_by(username="divprueba").first()
        assert u.division == "cobranza"
        ident = u.id
    finally:
        db.close()

    datos.update(user_id=str(ident), division="invalida")
    assert client.post("/admin/users", data=datos).status_code == 303
    db = SessionLocal()
    try:
        assert db.query(User).filter_by(id=ident).first().division is None
    finally:
        db.close()
    assert client.post(f"/admin/users/{ident}/delete").status_code in (200, 303)


# --- Sesion: cada equipo tiene la suya y la cookie no se puede fabricar ---


def test_sin_cookie_no_hay_sesion_automatica(app_modulo):
    from fastapi.testclient import TestClient

    anonimo = TestClient(app_modulo.app, follow_redirects=False)
    r = anonimo.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_cookie_fabricada_a_mano_no_sirve(app_modulo):
    from fastapi.testclient import TestClient

    c = TestClient(app_modulo.app, follow_redirects=False)
    for falsa in ("user:tester", "user:tester:abc123", "user:tester:", "tester"):
        c.cookies.set("access_token", falsa)
        assert c.get("/").status_code == 303


def test_sesiones_independientes_por_equipo(app_modulo):
    from fastapi.testclient import TestClient

    from credenciales import CLAVE

    equipo_a = TestClient(app_modulo.app, follow_redirects=False)
    equipo_b = TestClient(app_modulo.app, follow_redirects=False)
    assert equipo_a.post("/login", data={"username": "tester", "password": CLAVE}).status_code == 303
    assert equipo_a.get("/").status_code == 200
    assert equipo_b.get("/").status_code == 303  # B no ve la sesion de A


def test_token_firmado():
    from app.modulos.auth.sesion import crear_token, usuario_de_token

    t = crear_token("ana")
    assert usuario_de_token(t) == "ana"
    assert usuario_de_token(t[:-1] + ("0" if t[-1] != "0" else "1")) is None  # firma alterada
    assert usuario_de_token(t.replace("ana", "luis", 1)) is None  # usuario cambiado
    assert usuario_de_token(None) is None


def test_usuario_desactivado_pierde_la_sesion(app_modulo):
    from fastapi.testclient import TestClient

    from credenciales import CLAVE

    db = SessionLocal()
    try:
        _usuario(db, "inactivo_x", None)
        u = db.query(User).filter_by(username="inactivo_x").first()
        u.password = CLAVE
        db.commit()
    finally:
        db.close()
    c = TestClient(app_modulo.app, follow_redirects=False)
    assert c.post("/login", data={"username": "inactivo_x", "password": CLAVE}).status_code == 303
    assert c.get("/").status_code == 200
    db = SessionLocal()
    try:
        db.query(User).filter_by(username="inactivo_x").first().is_active = False
        db.commit()
    finally:
        db.close()
    assert c.get("/").status_code == 303
