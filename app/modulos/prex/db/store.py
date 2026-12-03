"""Base de datos SQLite de PREX: fichas cargadas y resultados importados de las consultas.

Tablas:
    fichas        una por PDF cargado (se reconoce por su huella, así volver a cargarlo no pierde lo importado)
    datasets      resultado importado de cada consulta (estado: completado | vacio)
    dataset_filas filas del resultado (JSON por fila)
    resoluciones  historial de Word generados

Una consulta sin registro en `datasets` está "pendiente" (no completada).
"""
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from typing import Iterator

ESTADO_COMPLETADO = "completado"
ESTADO_VACIO = "vacio"
ESTADO_PENDIENTE = "pendiente"  # no se guarda: es la ausencia de registro

_SCHEMA = """
CREATE TABLE IF NOT EXISTS fichas (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    huella       TEXT NOT NULL UNIQUE,
    archivo      TEXT NOT NULL,
    ruc          TEXT,
    razon_social TEXT,
    domicilio    TEXT,
    datos_json   TEXT NOT NULL,
    creado       TEXT NOT NULL,
    actualizado  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS datasets (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ficha_id  INTEGER NOT NULL REFERENCES fichas(id) ON DELETE CASCADE,
    clave     TEXT NOT NULL,
    estado    TEXT NOT NULL CHECK (estado IN ('completado', 'vacio')),
    filas     INTEGER NOT NULL DEFAULT 0,
    origen    TEXT NOT NULL DEFAULT '',
    importado TEXT NOT NULL,
    UNIQUE (ficha_id, clave)
);
CREATE TABLE IF NOT EXISTS dataset_filas (
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    nro        INTEGER NOT NULL,
    fila_json  TEXT NOT NULL,
    PRIMARY KEY (dataset_id, nro)
);
CREATE TABLE IF NOT EXISTS resoluciones (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ficha_id   INTEGER NOT NULL REFERENCES fichas(id) ON DELETE CASCADE,
    archivo    TEXT NOT NULL,
    nro_res    TEXT,
    parametros TEXT NOT NULL,
    creado     TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._memory_conn: sqlite3.Connection | None = None
        with self._conn() as conn:
            conn.executescript(_SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        """Una conexión por operación (así no se comparte entre hilos de FastAPI)."""
        if self.path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._memory_conn.row_factory = sqlite3.Row
            conn = self._memory_conn
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            return
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ── Fichas ────────────────────────────────────────────────────────────────────────────

    def save_ficha(self, huella: str, archivo: str, datos: dict) -> int:
        """Guarda la ficha (o actualiza la que ya existe con la misma huella) y devuelve su id."""
        now = _now()
        with self._conn() as conn:
            row = conn.execute("SELECT id, domicilio FROM fichas WHERE huella = ?", (huella,)).fetchone()
            if row:
                conn.execute(
                    "UPDATE fichas SET archivo=?, ruc=?, razon_social=?, datos_json=?, actualizado=? WHERE id=?",
                    (archivo, datos.get("ruc"), datos.get("razon_social"), json.dumps(datos, ensure_ascii=False), now, row["id"]),
                )
                return int(row["id"])
            cur = conn.execute(
                "INSERT INTO fichas (huella, archivo, ruc, razon_social, datos_json, creado, actualizado) VALUES (?,?,?,?,?,?,?)",
                (huella, archivo, datos.get("ruc"), datos.get("razon_social"), json.dumps(datos, ensure_ascii=False), now, now),
            )
            return int(cur.lastrowid)

    def get_ficha(self, ficha_id: int) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM fichas WHERE id = ?", (ficha_id,)).fetchone()
        if not row:
            return None
        ficha = dict(row)
        ficha["datos"] = json.loads(ficha.pop("datos_json"))
        return ficha

    def list_fichas(self, limit: int = 20) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, archivo, ruc, razon_social, actualizado FROM fichas ORDER BY actualizado DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def set_domicilio(self, ficha_id: int, domicilio: str) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE fichas SET domicilio = ? WHERE id = ?", (domicilio, ficha_id))

    def delete_ficha(self, ficha_id: int) -> bool:
        with self._conn() as conn:
            return conn.execute("DELETE FROM fichas WHERE id = ?", (ficha_id,)).rowcount > 0

    # ── Resultados importados de las consultas ────────────────────────────────────────────

    def save_dataset(self, ficha_id: int, clave: str, filas: list[dict], origen: str = "") -> dict:
        """Guarda (reemplazando) el resultado de una consulta. Sin filas queda en estado "vacio"."""
        estado = ESTADO_COMPLETADO if filas else ESTADO_VACIO
        now = _now()
        with self._conn() as conn:
            conn.execute("DELETE FROM datasets WHERE ficha_id = ? AND clave = ?", (ficha_id, clave))
            cur = conn.execute(
                "INSERT INTO datasets (ficha_id, clave, estado, filas, origen, importado) VALUES (?,?,?,?,?,?)",
                (ficha_id, clave, estado, len(filas), origen, now),
            )
            dataset_id = cur.lastrowid
            conn.executemany(
                "INSERT INTO dataset_filas (dataset_id, nro, fila_json) VALUES (?,?,?)",
                [(dataset_id, i, json.dumps(f, ensure_ascii=False)) for i, f in enumerate(filas, start=1)],
            )
        return {"clave": clave, "estado": estado, "filas": len(filas), "origen": origen, "importado": now}

    def delete_dataset(self, ficha_id: int, clave: str) -> bool:
        with self._conn() as conn:
            return conn.execute("DELETE FROM datasets WHERE ficha_id = ? AND clave = ?", (ficha_id, clave)).rowcount > 0

    def get_datasets(self, ficha_id: int) -> dict[str, dict]:
        """Estado de cada consulta importada de la ficha, por clave."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT clave, estado, filas, origen, importado FROM datasets WHERE ficha_id = ?", (ficha_id,)
            ).fetchall()
        return {r["clave"]: dict(r) for r in rows}

    def get_rows(self, ficha_id: int, clave: str) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT f.fila_json FROM dataset_filas f JOIN datasets d ON d.id = f.dataset_id "
                "WHERE d.ficha_id = ? AND d.clave = ? ORDER BY f.nro",
                (ficha_id, clave),
            ).fetchall()
        return [json.loads(r["fila_json"]) for r in rows]

    # ── Historial de resoluciones ─────────────────────────────────────────────────────────

    def log_resolucion(self, ficha_id: int, archivo: str, nro_res: str, parametros: dict) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO resoluciones (ficha_id, archivo, nro_res, parametros, creado) VALUES (?,?,?,?,?)",
                (ficha_id, archivo, nro_res, json.dumps(parametros, ensure_ascii=False), _now()),
            )
            return int(cur.lastrowid)
