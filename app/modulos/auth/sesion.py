"""Cookie de sesion firmada: cada equipo tiene su propia sesion y nadie puede fabricar la de otro."""
import hashlib
import hmac
import os
import secrets

from app.core.config import settings

_PREFIJO = "user:"
_clave_cache: bytes | None = None


def _clave() -> bytes:
    """Clave secreta del servidor: variable SICODE_SECRET o archivo session.key junto a la BD (se crea sola)."""
    global _clave_cache
    if _clave_cache is None:
        env = os.environ.get("SICODE_SECRET")
        if env:
            _clave_cache = env.encode("utf-8")
        else:
            ruta = os.path.join(settings.DB_DIR, "session.key")
            if not os.path.exists(ruta):
                with open(ruta, "w", encoding="utf-8") as f:
                    f.write(secrets.token_hex(32))
            with open(ruta, encoding="utf-8") as f:
                _clave_cache = f.read().strip().encode("utf-8")
    return _clave_cache


def _firma(username: str) -> str:
    return hmac.new(_clave(), username.encode("utf-8"), hashlib.sha256).hexdigest()


def crear_token(username: str) -> str:
    return f"{_PREFIJO}{username}:{_firma(username)}"


def usuario_de_token(token: str | None) -> str | None:
    """Devuelve el username si el token es valido y esta bien firmado; si no, None."""
    if not token or not token.startswith(_PREFIJO):
        return None
    cuerpo = token[len(_PREFIJO):]
    username, sep, firma = cuerpo.rpartition(":")
    if not sep or not username:
        return None
    return username if hmac.compare_digest(firma, _firma(username)) else None
