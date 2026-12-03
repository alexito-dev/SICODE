"""Pruebas para el auto-mantenimiento de carpetas en SICODE."""

import os
import time
from app.core import mantenimiento as mt


def _antiguedad(path: str, dias: int) -> None:
    ts = time.time() - dias * 86400
    os.utime(path, (ts, ts))


def test_asegurar_leeme_crea_archivo(tmp_path):
    ruta = mt.asegurar_leeme(str(tmp_path))
    assert os.path.isfile(ruta)
    contenido = open(ruta, encoding="utf-8").read()
    assert "MODULOS" in contenido and "DB" in contenido and "LOGS" in contenido


def test_limpiar_temporales_solo_antiguos(tmp_path):
    temp = tmp_path / "RIBOT" / "TEMP"
    temp.mkdir(parents=True)
    viejo = temp / "viejo.pdf"
    nuevo = temp / "nuevo.pdf"
    viejo.write_text("x")
    nuevo.write_text("y")
    _antiguedad(str(viejo), 10)

    eliminados = mt.limpiar_temporales(dias=7, modulos_dir=str(tmp_path))
    assert eliminados == 1
    assert not viejo.exists()
    assert nuevo.exists()


def test_limpiar_respaldos_odi_conserva_minimo(tmp_path):
    resp = tmp_path / "RESPALDOS"
    resp.mkdir()
    for i in range(5):
        f = resp / f"backup_{i}.json"
        f.write_text("{}")
        _antiguedad(str(f), 120 + i)

    eliminados = mt.limpiar_respaldos_odi(dias=90, conservar_minimo=3, respaldo_dir=str(resp))
    assert eliminados == 2
    assert len(list(resp.iterdir())) == 3


def test_rotar_logs_recorta_archivo_grande(tmp_path):
    log = tmp_path / "app.log"
    log.write_text("\n".join(f"linea {i}" for i in range(500)) + "\n", encoding="utf-8")

    rotados = mt.rotar_logs(max_mb=0.001, conservar_lineas=50, logs_dir=str(tmp_path))
    assert rotados == 1
    lineas = log.read_text(encoding="utf-8").splitlines()
    assert len(lineas) == 50
    assert lineas[-1] == "linea 499"


def test_migrar_estructura_legado_y_odi_json(tmp_path, monkeypatch):
    import json
    from app.core import config
    from app.modulos.odi import odi_store

    raiz = tmp_path / "SICODE"
    db_dir = raiz / "DB"
    logs_dir = raiz / "LOGS"
    (raiz / "APPS" / "RIBOT").mkdir(parents=True)
    (raiz / "APPS" / "RIBOT" / "MODELO.docx").write_text("doc")
    (raiz / "REPOSITORIO").mkdir(parents=True)
    (raiz / "REPOSITORIO" / "archivo.pdf").write_text("pdf")
    db_dir.mkdir(parents=True)
    (db_dir / "odi_files").mkdir()
    (db_dir / "odi_files" / "f1.xlsx").write_text("xlsx")
    (db_dir / "odi_data.json").write_text(
        json.dumps({
            "files": [{
                "id": "f1",
                "filename": "base.xlsx",
                "size_kb": 1.0,
                "uploaded_at": "01/01/2026",
                "uploaded_by": "Tester",
                "uploader_id": "1",
                "uploader_role": "Administrador",
                "sheets": [{"name": "H1", "ruc_count": 1}],
                "ruc_map": {"20100070970": [{"sheet": "H1", "rows": [{"col": "val"}]}]},
                "total_rucs": 1,
            }]
        }),
        encoding="utf-8",
    )

    monkeypatch.setattr(odi_store.settings, "DB_DIR", str(db_dir), raising=False)
    mt.migrar_estructura_legado(raiz=str(raiz), db_dir=str(db_dir), logs_dir=str(logs_dir))

    assert (raiz / "MODULOS" / "RIBOT" / "PLANTILLAS" / "MODELO.docx").is_file()
    assert (raiz / "MODULOS" / "REPOSITORIO" / "ARCHIVOS" / "archivo.pdf").is_file()
    assert (raiz / "MODULOS" / "ODI" / "ARCHIVOS" / "f1.xlsx").is_file()
    assert not (db_dir / "odi_data.json").exists()
    assert odi_store.get_odi_file("f1", with_entries=True)["filename"] == "base.xlsx"

