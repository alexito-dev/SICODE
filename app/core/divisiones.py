"""Divisiones a las que pertenece una persona del portal.

Los modulos NO se asocian a una division: el inicio destaca solo, segun el uso real,
las apps que mas usa la gente de cada division (ver app/modulos/inicio/servicio.py).
"""

CONTROL = "control"
COBRANZA = "cobranza"
AMBAS = "ambas"

# Valores que puede tener un usuario. Sin valor (None) = apoyo: no pertenece a una division.
DIVISIONES_USUARIO = {
    CONTROL: "División de Control de la Deuda",
    COBRANZA: "División de Cobranza Coactiva",
    AMBAS: "Control de la Deuda y Cobranza Coactiva",
}


def normalizar_division(valor) -> str | None:
    """Devuelve 'control', 'cobranza', 'ambas' o None (sin division)."""
    v = (valor or "").strip().lower()
    return v if v in DIVISIONES_USUARIO else None
