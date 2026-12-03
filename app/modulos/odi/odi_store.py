"""Almacenamiento SQLite de ODI en dbSICODE.db (reemplaza odi_data.json)."""

from contextlib import contextmanager
import json
import os
import sqlite3
from typing import Iterator

from app.core.config import DB_DIR, settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS odi_archivos (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    size_kb REAL NOT NULL DEFAULT 0,
    uploaded_at TEXT NOT NULL,
    uploaded_by TEXT NOT NULL,
    uploader_id TEXT NOT NULL,
    uploader_role TEXT NOT NULL,
    sheets_json TEXT NOT NULL,
    total_rucs INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS odi_entradas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id TEXT NOT NULL REFERENCES odi_archivos(id) ON DELETE CASCADE,
    ruc TEXT NOT NULL,
    ruc_upper TEXT NOT NULL,
    sheet TEXT NOT NULL,
    rows_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_odi_entradas_ruc_upper ON odi_entradas(ruc_upper);
CREATE INDEX IF NOT EXISTS idx_odi_entradas_file_id ON odi_entradas(file_id);
"""


def get_odi_db_path() -> str:
    db_dir = getattr(settings, "DB_DIR", None) or DB_DIR
    os.makedirs(db_dir, exist_ok=True)
    return os.path.join(db_dir, "dbSICODE.db")


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(get_odi_db_path(), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_SCHEMA)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _row_to_file_dict(row: sqlite3.Row, ruc_map: dict | None = None) -> dict:
    d = {
        "id": row["id"],
        "filename": row["filename"],
        "size_kb": row["size_kb"],
        "uploaded_at": row["uploaded_at"],
        "uploaded_by": row["uploaded_by"],
        "uploader_id": row["uploader_id"],
        "uploader_role": row["uploader_role"],
        "sheets": json.loads(row["sheets_json"]),
        "total_rucs": row["total_rucs"],
    }
    if ruc_map is not None:
        d["ruc_map"] = ruc_map
    return d


def _load_ruc_map(conn: sqlite3.Connection, file_id: str) -> dict[str, list[dict]]:
    ruc_map: dict[str, list[dict]] = {}
    rows = conn.execute(
        "SELECT ruc, sheet, rows_json FROM odi_entradas WHERE file_id = ?",
        (file_id,),
    ).fetchall()
    for r in rows:
        ruc_map.setdefault(r["ruc"], []).append(
            {"sheet": r["sheet"], "rows": json.loads(r["rows_json"])}
        )
    return ruc_map


def get_odi_file(file_id: str, with_entries: bool = False) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM odi_archivos WHERE id = ?", (file_id,)).fetchone()
        if not row:
            return None
        ruc_map = _load_ruc_map(conn, file_id) if with_entries else None
        return _row_to_file_dict(row, ruc_map)


def find_replaced_file(uploader_id, filename: str) -> dict | None:
    uid = str(uploader_id)
    fname_lower = filename.lower()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM odi_archivos WHERE uploader_id = ?",
            (uid,),
        ).fetchall()
        for row in rows:
            if row["filename"].lower() == fname_lower:
                return _row_to_file_dict(row, _load_ruc_map(conn, row["id"]))
    return None


def save_odi_file(payload: dict) -> None:
    fid = payload["id"]
    ruc_map = payload.get("ruc_map", {})
    entries = []
    for ruc, items in ruc_map.items():
        ruc_str = str(ruc)
        ruc_up = ruc_str.upper()
        for item in items:
            entries.append(
                (
                    fid,
                    ruc_str,
                    ruc_up,
                    item.get("sheet", "Hoja1"),
                    json.dumps(item.get("rows", []), ensure_ascii=False),
                )
            )
    with _conn() as conn:
        conn.execute("DELETE FROM odi_archivos WHERE id = ?", (fid,))
        conn.execute(
            """
            INSERT INTO odi_archivos
                (id, filename, size_kb, uploaded_at, uploaded_by, uploader_id, uploader_role, sheets_json, total_rucs)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fid,
                payload["filename"],
                float(payload.get("size_kb", 0)),
                payload.get("uploaded_at", "—"),
                payload.get("uploaded_by", "—"),
                str(payload.get("uploader_id", "")),
                payload.get("uploader_role", "Colaborador"),
                json.dumps(payload.get("sheets", []), ensure_ascii=False),
                int(payload.get("total_rucs", 0)),
            ),
        )
        if entries:
            conn.executemany(
                "INSERT INTO odi_entradas (file_id, ruc, ruc_upper, sheet, rows_json) VALUES (?, ?, ?, ?, ?)",
                entries,
            )


def delete_odi_file(file_id: str) -> None:
    with _conn() as conn:
        conn.execute("DELETE FROM odi_archivos WHERE id = ?", (file_id,))


def list_odi_summary(current_user=None) -> dict:
    curr_uid = getattr(current_user, "id", None) if current_user else None
    with _conn() as conn:
        archivos = conn.execute("SELECT * FROM odi_archivos").fetchall()
        total_rucs = conn.execute("SELECT COUNT(DISTINCT ruc) FROM odi_entradas").fetchone()[0]

    files_summary = []
    all_sheets = []
    for row in archivos:
        fid = row["id"]
        fname = row["filename"]
        uploader_id = row["uploader_id"]
        uploader_name = row["uploaded_by"] or "—"
        is_mine = bool(curr_uid is not None and str(uploader_id) == str(curr_uid))
        sheets = json.loads(row["sheets_json"])

        files_summary.append(
            {
                "id": fid,
                "filename": fname,
                "size_kb": row["size_kb"],
                "uploaded_at": row["uploaded_at"],
                "uploaded_by": uploader_name,
                "uploader_id": uploader_id,
                "uploader_role": row["uploader_role"],
                "total_rucs": row["total_rucs"],
                "sheets_count": len(sheets),
                "is_mine": is_mine,
                "can_delete": True,
            }
        )
        for sheet in sheets:
            all_sheets.append(
                {
                    "file_id": fid,
                    "file_name": fname,
                    "name": sheet.get("name"),
                    "ruc_count": sheet.get("ruc_count", 0),
                    "is_mine": is_mine,
                    "uploader_name": uploader_name,
                }
            )

    return {
        "success": True,
        "has_data": len(files_summary) > 0,
        "total_files": len(files_summary),
        "total_rucs": total_rucs,
        "current_user_id": curr_uid,
        "files": files_summary,
        "all_sheets": all_sheets,
    }


def search_odi_queries(queries: list[str]) -> dict[str, list[dict]]:
    results: dict[str, list[dict]] = {}
    with _conn() as conn:
        for raw_q in queries:
            q = raw_q.strip()
            if len(q) < 2:
                results[raw_q] = []
                continue
            upper_q = q.upper()
            rows = conn.execute(
                """
                SELECT e.file_id, a.filename AS file_name, a.uploader_id, a.uploaded_by AS uploader_name,
                       e.sheet, e.rows_json
                FROM odi_entradas e
                JOIN odi_archivos a ON a.id = e.file_id
                WHERE e.ruc_upper = ?
                """,
                (upper_q,),
            ).fetchall()
            if not rows:
                digits = "".join(ch for ch in q if ch.isdigit())
                clauses = []
                params = []
                if len(upper_q) >= 3:
                    clauses.append("e.ruc_upper LIKE ?")
                    params.append(f"%{upper_q}%")
                if len(digits) >= 7:
                    clauses.append("e.ruc LIKE ?")
                    params.append(f"%{digits}%")
                if clauses:
                    sql = f"""
                        SELECT e.file_id, a.filename AS file_name, a.uploader_id, a.uploaded_by AS uploader_name,
                               e.sheet, e.rows_json
                        FROM odi_entradas e
                        JOIN odi_archivos a ON a.id = e.file_id
                        WHERE {' OR '.join(clauses)}
                    """
                    rows = conn.execute(sql, params).fetchall()
            results[raw_q] = [
                {
                    "file_id": r["file_id"],
                    "file_name": r["file_name"],
                    "uploader_id": r["uploader_id"],
                    "uploader_name": r["uploader_name"],
                    "sheet": r["sheet"],
                    "rows": json.loads(r["rows_json"]),
                }
                for r in rows
            ]
    return results
