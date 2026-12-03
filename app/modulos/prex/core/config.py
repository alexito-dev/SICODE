"""Configuración central de PREX integrada con SICODE."""

from dataclasses import dataclass
import os
from pathlib import Path

from app.core.config import DB_DIR, modulo_dir


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    return default if raw is None else raw.strip().lower() not in ("0", "false", "no", "off")


@dataclass(frozen=True)
class Settings:
    app_name: str = "PREX"
    app_subtitle: str = "Análisis de Prescripción — Ficha del Valor"
    version: str = "0.2.0"
    demo_ruc: str = "20123456789"
    max_pdf_pages: int = 30
    max_pdf_size_bytes: int = 20 * 1024 * 1024  # 20 MB
    max_import_bytes: int = 10 * 1024 * 1024
    max_import_rows: int = 5000

    # Servicio interno de SUNAT para sacar el domicilio fiscal por RUC (igual que RIbot)
    padron_enabled: bool = _env_bool("PREX_PADRON_ENABLED", True)
    padron_url: str = os.environ.get("PREX_PADRON_URL", "http://wssunat:8080/cl-at-iaivr/ws-ivrconsultas")
    padron_timeout_seconds: float = float(os.environ.get("PREX_PADRON_TIMEOUT_SECONDS", "8"))

    @property
    def data_dir(self) -> Path:
        custom = os.environ.get("PREX_DATA_DIR")
        if custom:
            return Path(custom)
        return Path(modulo_dir("PREX"))

    @property
    def db_path(self) -> Path:
        custom = os.environ.get("PREX_DATA_DIR")
        if custom:
            return Path(custom) / "prex.db"
        return Path(DB_DIR) / "dbSICODE.db"

    @property
    def templates_dir(self) -> Path:
        return Path(modulo_dir("PREX", "PLANTILLAS"))

    @property
    def output_dir(self) -> Path:
        return Path(modulo_dir("PREX", "ARCHIVOS"))

    @property
    def bundled_templates_dir(self) -> Path:
        return Path(__file__).resolve().parents[1] / "resources" / "plantillas"


settings = Settings()
