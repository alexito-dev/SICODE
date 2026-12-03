"""Auto-mantenimiento al arranque de SICODE para evitar crecimiento sin control."""

import json
import os
import shutil
import sqlite3
import time
from app.core.config import DB_DIR, LOGS_DIR, SICODE_ROOT

_LEEME_CONTENIDO = """ESTRUCTURA DE CARPETAS DE SICODE
================================

1. DB\\
   Base de datos y configuracion interna del sistema (no borrar ni mover).
   - dbSICODE.db, roles.json, session.key, agregar_config.json

2. MODULOS\\
   Una carpeta por cada modulo, todas con la misma convencion de subcarpetas:
   - ARCHIVOS\\   Documentos, subidas y archivos de trabajo del modulo
   - PLANTILLAS\\ Plantillas Word/Excel configuradas para el modulo
   - FIRMAS\\     Imagenes PNG de firmas
   - CACHE\\      Cache descargada (ej. PDFs del Boletin Oficial)
   - TEMP\\       Archivos temporales (se limpian automaticamente cada 7 dias)
   - RESPALDOS\\  Copias de seguridad automaticas (se depuran automaticamente)

3. LOGS\\
   Registros de errores y actividad (se rotan automaticamente si superan 5 MB).
"""


def asegurar_leeme(raiz: str | None = None) -> str:
    """Crea o actualiza LEEME.txt en la carpeta raiz de SICODE."""
    destino = os.path.join(raiz or SICODE_ROOT, "LEEME.txt")
    if not os.path.exists(destino):
        with open(destino, "w", encoding="utf-8") as f:
            f.write(_LEEME_CONTENIDO)
    return destino


def limpiar_temporales(dias: int = 7, modulos_dir: str | None = None) -> int:
    """Elimina archivos en MODULOS/*/TEMP con antiguedad mayor a `dias`."""
    base = modulos_dir or os.path.join(SICODE_ROOT, "MODULOS")
    if not os.path.isdir(base):
        return 0
    limite = time.time() - dias * 86400
    eliminados = 0
    for nombre in os.listdir(base):
        temp_dir = os.path.join(base, nombre, "TEMP")
        if not os.path.isdir(temp_dir):
            continue
        for root, dirs, files in os.walk(temp_dir, topdown=False):
            for fname in files:
                fpath = os.path.join(root, fname)
                try:
                    if os.path.getmtime(fpath) < limite:
                        os.remove(fpath)
                        eliminados += 1
                except OSError:
                    pass
            for dname in dirs:
                dpath = os.path.join(root, dname)
                try:
                    if not os.listdir(dpath):
                        os.rmdir(dpath)
                except OSError:
                    pass
    return eliminados


def limpiar_respaldos_odi(dias: int = 90, conservar_minimo: int = 20, respaldo_dir: str | None = None) -> int:
    """Elimina respaldos ODI antiguos (> `dias`), conservando al menos `conservar_minimo`."""
    carpeta = respaldo_dir or os.path.join(SICODE_ROOT, "MODULOS", "ODI", "RESPALDOS")
    if not os.path.isdir(carpeta):
        return 0
    archivos = []
    for fname in os.listdir(carpeta):
        fpath = os.path.join(carpeta, fname)
        if os.path.isfile(fpath):
            try:
                archivos.append((os.path.getmtime(fpath), fpath))
            except OSError:
                pass
    archivos.sort(reverse=True)  # más recientes primero
    limite = time.time() - dias * 86400
    eliminados = 0
    for mtime, fpath in archivos[conservar_minimo:]:
        if mtime < limite:
            try:
                os.remove(fpath)
                eliminados += 1
            except OSError:
                pass
    return eliminados


def rotar_logs(max_mb: float = 5.0, conservar_lineas: int = 2000, logs_dir: str | None = None) -> int:
    """Recorta archivos de log que superen `max_mb` conservando las ultimas lineas."""
    carpeta = logs_dir or LOGS_DIR
    if not os.path.isdir(carpeta):
        return 0
    max_bytes = int(max_mb * 1024 * 1024)
    rotados = 0
    for fname in os.listdir(carpeta):
        if not fname.lower().endswith((".txt", ".log")):
            continue
        fpath = os.path.join(carpeta, fname)
        try:
            if os.path.isfile(fpath) and os.path.getsize(fpath) > max_bytes:
                with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                    ultimas = f.readlines()[-conservar_lineas:]
                with open(fpath, "w", encoding="utf-8") as f:
                    f.writelines(ultimas)
                rotados += 1
        except OSError:
            pass
    return rotados


def _mover_contenido(src: str, dst: str) -> None:
    if not os.path.isdir(src):
        return
    os.makedirs(dst, exist_ok=True)
    for nombre in os.listdir(src):
        origen = os.path.join(src, nombre)
        destino = os.path.join(dst, nombre)
        if os.path.abspath(origen) == os.path.abspath(dst):
            continue
        if not os.path.exists(destino):
            shutil.move(origen, destino)
    try:
        if not os.listdir(src):
            os.rmdir(src)
    except OSError:
        pass


def migrar_estructura_legado(raiz: str | None = None, db_dir: str | None = None, logs_dir: str | None = None) -> None:
    """Migra carpetas antiguas y odi_data.json en equipos existentes de forma segura e idempotente."""
    r = raiz or SICODE_ROOT
    db = db_dir or DB_DIR
    lg = logs_dir or LOGS_DIR
    mod = os.path.join(r, "MODULOS")

    pares = [
        (os.path.join(r, "APPS", "AUTODOC", "FIRMAS"), os.path.join(mod, "AUTODOC", "FIRMAS")),
        (os.path.join(r, "APPS", "AUTODOC", "PLANTILLAS"), os.path.join(mod, "AUTODOC", "PLANTILLAS")),
        (os.path.join(r, "APPS", "BUSCADORBOLETIN", "cache"), os.path.join(mod, "BOLETIN", "CACHE")),
        (os.path.join(r, "APPS", "RIBOT"), os.path.join(mod, "RIBOT", "PLANTILLAS")),
        (os.path.join(r, "DATA", "BPSEARCH", "DOCS"), os.path.join(mod, "BPSEARCH", "ARCHIVOS")),
        (os.path.join(r, "DATA", "RIBOT", "DOCS"), os.path.join(mod, "RIBOT", "ARCHIVOS")),
        (os.path.join(r, "DATA", "RIBOT", "TEMP"), os.path.join(mod, "RIBOT", "TEMP")),
        (os.path.join(r, "REPOSITORIO"), os.path.join(mod, "REPOSITORIO", "ARCHIVOS")),
        (os.path.join(db, "odi_files"), os.path.join(mod, "ODI", "ARCHIVOS")),
        (os.path.join(db, "odi_backup"), os.path.join(mod, "ODI", "RESPALDOS")),
    ]
    for src, dst in pares:
        _mover_contenido(src, dst)

    # Firmas externas en D:\FIRMAS_AUXILIARES_COACTIVOS (solo en entorno real D:\SICODE)
    if os.path.normcase(r) == os.path.normcase(r"D:\SICODE") and os.path.isdir(r"D:\FIRMAS_AUXILIARES_COACTIVOS"):
        _mover_contenido(r"D:\FIRMAS_AUXILIARES_COACTIVOS", os.path.join(mod, "SIGNA", "FIRMAS"))

    # Mover logs antiguos
    for log_src in (os.path.join(db, "launcher_log.txt"), os.path.join(mod, "ODI", "RESPALDOS", "odi_log.txt")):
        if os.path.isfile(log_src):
            os.makedirs(lg, exist_ok=True)
            dst_log = os.path.join(lg, os.path.basename(log_src))
            if not os.path.exists(dst_log):
                shutil.move(log_src, dst_log)

    # Migrar odi_data.json si existe en DB o en MODULOS\ODI
    for json_cand in (os.path.join(db, "odi_data.json"), os.path.join(mod, "ODI", "odi_data.json")):
        if os.path.isfile(json_cand):
            try:
                from app.modulos.odi.odi_store import get_odi_file, save_odi_file

                with open(json_cand, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for item in data.get("files", []):
                    if item.get("id") and not get_odi_file(item["id"]):
                        save_odi_file(item)
                os.remove(json_cand)
            except Exception:
                pass

    # Actualizar rutas antiguas de repositorio_archivos en dbSICODE.db si existen
    db_file = os.path.join(db, "dbSICODE.db")
    if os.path.isfile(db_file):
        try:
            conn = sqlite3.connect(db_file, timeout=10)
            has_tbl = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='repositorio_archivos'"
            ).fetchone()
            if has_tbl:
                old_pref = os.path.join(r, "REPOSITORIO") + os.sep
                new_pref = os.path.join(mod, "REPOSITORIO", "ARCHIVOS") + os.sep
                conn.execute(
                    "UPDATE repositorio_archivos SET file_path = REPLACE(file_path, ?, ?) WHERE file_path LIKE ?",
                    (old_pref, new_pref, old_pref + "%"),
                )
                conn.commit()
            conn.close()
        except Exception:
            pass


def ejecutar_mantenimiento() -> dict[str, int]:
    """Ejecuta todas las tareas de mantenimiento de forma segura sin bloquear el arranque."""
    resumen = {"temporales": 0, "respaldos_odi": 0, "logs_rotados": 0}
    try:
        migrar_estructura_legado()
    except Exception:
        pass
    try:
        asegurar_leeme()
    except Exception:
        pass
    try:
        resumen["temporales"] = limpiar_temporales()
    except Exception:
        pass
    try:
        resumen["respaldos_odi"] = limpiar_respaldos_odi()
    except Exception:
        pass
    try:
        resumen["logs_rotados"] = rotar_logs()
    except Exception:
        pass
    return resumen
