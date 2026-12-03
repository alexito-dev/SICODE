import os
import sys
from pydantic_settings import BaseSettings

# Textos repetidos
_FROZEN = "frozen"


# --- Carpeta raíz de datos persistentes con fallback seguro ---
# Todo lo que genera SICODE se guarda aquí (no junto al .exe):
#   D:\SICODE\DB      -> base de datos y configuración del sistema
#   D:\SICODE\MODULOS -> una carpeta por módulo (plantillas, firmas, archivos, caché)
#   D:\SICODE\LOGS    -> registros de errores y actividad
def _resolve_sicode_root() -> str:
    forzada = os.environ.get("SICODE_ROOT")  # permite aislar los datos (por ejemplo, en pruebas)
    if forzada:
        os.makedirs(forzada, exist_ok=True)
        return forzada

    try:
        candidate_d = r"D:\SICODE"
        if os.path.exists("D:\\"):
            os.makedirs(candidate_d, exist_ok=True)
            return candidate_d
    except Exception:
        pass

    try:
        candidate_c = r"C:\SICODE"
        os.makedirs(candidate_c, exist_ok=True)
        return candidate_c
    except Exception:
        pass

    candidate_user = os.path.join(os.path.expanduser("~"), ".sicode")
    os.makedirs(candidate_user, exist_ok=True)
    return candidate_user


SICODE_ROOT = _resolve_sicode_root()


def sicode_dir(*parts: str) -> str:
    """Retorna (y crea si no existe) una subcarpeta dentro de SICODE_ROOT."""
    path = os.path.join(SICODE_ROOT, *parts)
    os.makedirs(path, exist_ok=True)
    return path


def modulo_dir(nombre: str, *parts: str) -> str:
    """Retorna (y crea si no existe) la carpeta de un módulo dentro de SICODE_ROOT/MODULOS."""
    return sicode_dir("MODULOS", nombre.upper(), *parts)


DB_DIR = sicode_dir("DB")
LOGS_DIR = sicode_dir("LOGS")


class Settings(BaseSettings):
    """
    Configuración global de la aplicación.
    Utiliza Pydantic para validación y lectura de variables de entorno.
    """

    PROJECT_NAME: str = "Portal Corporativo CDAPP"
    PROJECT_VERSION: str = "1.0.0"
    DB_DIR: str = DB_DIR

    # Configuración de Base de Datos
    DATABASE_URL: str = rf"sqlite:///{DB_DIR}\dbSICODE.db"

    # Configuración de Correo (SMTP)
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""  # Configurar en .env
    SMTP_PASSWORD: str = ""  # Configurar en .env (App Password)
    SMTP_FROM: str = "Portal SICODE <no-reply@sicode.com>"

    # --- Lógica de Rutas Dinámicas (Dev vs Exe) ---

    def get_app_root(self) -> str:
        """Retorna el directorio base persistente (donde está el .exe o el script)."""
        if getattr(sys, _FROZEN, False):
            return os.path.dirname(sys.executable)
        return os.path.abspath(".")

    def get_static_dir(self) -> str:
        """Retorna la ruta de archivos estáticos (soporta PyInstaller _MEIPASS)."""
        if getattr(sys, _FROZEN, False):
            # En modo .exe, los archivos estáticos están en la carpeta temporal
            base_path = sys._MEIPASS
            return os.path.join(base_path, "app", "static")
        # En modo normal, están en el directorio de trabajo actual
        return os.path.join(os.path.abspath("."), "app", "static")

    def get_template_path(self, relative_path: str) -> str:
        """
        Retorna la ruta absoluta correcta para una carpeta de templates.
        Ejemplo: relative_path = "app/modulos/inicio/templates"
        """
        root = self.get_app_root()

        # En modo .exe (frozen), templates están dentro de _MEIPASS
        if getattr(sys, _FROZEN, False):
            root = sys._MEIPASS

        return os.path.join(root, relative_path)

    @property
    def static_dir(self) -> str:
        return self.get_static_dir()

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
