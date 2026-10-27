"""Credenciales de prueba generadas en cada ejecución (no hay secretos en el código)."""
import secrets

CLAVE = secrets.token_urlsafe(12)
CLAVE_NUEVA = secrets.token_urlsafe(12)
CLAVE_INCORRECTA = secrets.token_urlsafe(12)
