"""Logica de negocio del inicio: registro de uso de modulos y ranking de 'Mas usadas'."""
import datetime
import re

from sqlalchemy import desc, func

from app.modulos.auth.models import User
from app.modulos.inicio.modelos import UsoModulo

# Modulos que aparecen como tarjeta en el inicio (primer segmento de su ruta).
MODULOS = frozenset(
    {
        "doccheck", "piloto", "bpsearch", "autodoc", "datamask", "scadbot", "signa", "scandoc", "seace",
        "boletin", "formexp", "qbot", "ribot", "odi", "docly", "notivalores", "mefproy", "csv2excel",
        "repositorio", "compromisos", "gradualidad", "prex",
    }
)

_RUTA_MODULO = re.compile(r"^/([a-z0-9]+)/?$")

DIAS_VENTANA = 60  # solo cuenta el uso reciente
MIN_VISITAS = 2  # una app entra al ranking con al menos estas visitas
MAX_APPS = 8
ANTIRREBOTE_MIN = 5  # recargar la misma pagina no suma visitas

# Punto de partida de "Mas usadas" segun lo que cada division indico que usa mas.
# Mientras no haya visitas reales (o para completar el listado) se usan estas; el uso real las reordena.
DESTACADAS_INICIALES = {
    "cobranza": ["odi", "seace", "compromisos"],
    "control": ["gradualidad", "ribot", "boletin"],
}
DESTACADAS_COMPARTIDAS = ["doccheck"]  # las usan las dos divisiones

# Divisiones cuyo uso cuenta para el ranking de cada una (quien trabaja en ambas suma en las dos).
_GRUPOS = {"control": ("control", "ambas"), "cobranza": ("cobranza", "ambas")}


def modulo_de_ruta(ruta: str) -> str | None:
    """'/doccheck' o '/doccheck/' -> 'doccheck'. Subrutas y APIs no cuentan."""
    m = _RUTA_MODULO.match(ruta or "")
    return m.group(1) if m and m.group(1) in MODULOS else None


def registrar_uso(db, user_id: int, ruta: str, ahora: datetime.datetime | None = None) -> bool:
    """Guarda una visita a la pagina principal de un modulo. Devuelve True si se registro."""
    modulo = modulo_de_ruta(ruta)
    if modulo is None or not user_id:
        return False
    ahora = ahora or datetime.datetime.now()
    reciente = (
        db.query(UsoModulo)
        .filter(
            UsoModulo.user_id == user_id,
            UsoModulo.modulo == modulo,
            UsoModulo.fecha >= ahora - datetime.timedelta(minutes=ANTIRREBOTE_MIN),
        )
        .order_by(desc(UsoModulo.fecha))
        .first()
    )
    if reciente:
        reciente.fecha = ahora
        db.commit()
        return False
    db.add(UsoModulo(user_id=user_id, modulo=modulo, fecha=ahora))
    db.commit()
    return True


def mas_usadas(db, division: str | None, ahora: datetime.datetime | None = None) -> list[str]:
    """Ids de los modulos mas usados por la gente de la division (todos, si no tiene division o es ambas)."""
    ahora = ahora or datetime.datetime.now()
    consulta = db.query(UsoModulo.modulo, func.count(UsoModulo.id).label("visitas")).filter(
        UsoModulo.fecha >= ahora - datetime.timedelta(days=DIAS_VENTANA)
    )
    grupo = _GRUPOS.get(division)
    if grupo:
        consulta = consulta.join(User, User.id == UsoModulo.user_id).filter(User.division.in_(grupo))
    filas = (
        consulta.group_by(UsoModulo.modulo)
        .having(func.count(UsoModulo.id) >= MIN_VISITAS)
        .order_by(desc("visitas"), UsoModulo.modulo)
        .limit(MAX_APPS)
        .all()
    )
    ids = [f.modulo for f in filas if f.modulo in MODULOS]
    return ids


def destacadas(db, division: str | None, ahora: datetime.datetime | None = None) -> list[str]:
    """Apps de 'Mas usadas': primero las de mayor uso real; se completa con las iniciales de la division."""
    if division in DESTACADAS_INICIALES:
        iniciales = DESTACADAS_INICIALES[division] + DESTACADAS_COMPARTIDAS
    else:  # ambas divisiones o apoyo: las de las dos
        iniciales = DESTACADAS_INICIALES["control"] + DESTACADAS_INICIALES["cobranza"] + DESTACADAS_COMPARTIDAS
    resultado = mas_usadas(db, division, ahora)
    for modulo in iniciales:
        if modulo not in resultado and modulo in MODULOS:
            resultado.append(modulo)
    return resultado[:MAX_APPS]


def textos_seccion(division: str | None) -> tuple[str, str]:
    """(titulo, subtitulo) de la seccion 'Mas usadas' segun la division del usuario."""
    if division == "control":
        return "Más usadas", "Lo que más usa la División de Control de la Deuda"
    if division == "cobranza":
        return "Más usadas", "Lo que más usa la División de Cobranza Coactiva"
    return "Más usadas", "Lo que más se usa en el portal"


ORDEN_PREDETERMINADO: list[str] = [
    "doccheck", "piloto", "bpsearch", "autodoc", "datamask", "scadbot", "signa", "scandoc",
    "seace", "boletin", "formexp", "qbot", "ribot", "odi", "docly", "notivalores",
    "mefproy", "csv2excel", "repositorio", "compromisos", "gradualidad", "prex",
]


def orden_personal_usuario(db, user_id: int | None) -> list[str]:
    """Orden inteligente individual: prioridad al ultimo acceso del usuario y luego frecuencia."""
    usadas: list[str] = []
    if user_id:
        filas = (
            db.query(
                UsoModulo.modulo,
                func.count(UsoModulo.id).label("visitas"),
                func.max(UsoModulo.fecha).label("ultima"),
            )
            .filter(UsoModulo.user_id == user_id)
            .group_by(UsoModulo.modulo)
            .order_by(desc("ultima"), desc("visitas"), UsoModulo.modulo)
            .all()
        )
        usadas = [f.modulo for f in filas if f.modulo in MODULOS]

    resultado = list(usadas)
    for mod in ORDEN_PREDETERMINADO:
        if mod not in resultado and mod in MODULOS:
            resultado.append(mod)
    return resultado
