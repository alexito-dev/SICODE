"""Copia los datos de un dbSICODE.db (SQLite) a la base PostgreSQL de la app.

Uso dentro del contenedor:  python deploy/migrar_sqlite_a_postgres.py /tmp/dbSICODE.db [--force]
Se niega a correr si PostgreSQL ya tiene usuarios, salvo --force (que vacia las tablas antes).
"""
import os
import sys

from sqlalchemy import create_engine, func, select, text

import app.main  # noqa: F401  (registra los modelos y crea las tablas en PostgreSQL)
from app.core.database import Base, engine as destino, migrar_esquema


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    ruta, force = sys.argv[1], "--force" in sys.argv[2:]
    if destino.dialect.name != "postgresql":
        print("DATABASE_URL no apunta a PostgreSQL; nada que hacer.")
        return 2

    origen = create_engine(f"sqlite:///{ruta}")
    migrar_esquema(origen)
    tablas = list(Base.metadata.sorted_tables)  # respeta el orden de claves foraneas

    with destino.begin() as dst:
        # SQLite no validaba claves foraneas: hay filas que apuntan a usuarios borrados. Se copian tal cual.
        dst.execute(text("SET session_replication_role = replica"))
        usuarios = dst.execute(select(func.count()).select_from(Base.metadata.tables["users"])).scalar()
        if usuarios and not force:
            print(f"PostgreSQL ya tiene {usuarios} usuarios: no se toca (usa --force para reemplazar).")
            return 1
        if force:
            for t in reversed(tablas):
                dst.execute(t.delete())

        for t in tablas:
            with origen.connect() as src:
                filas = [dict(r._mapping) for r in src.execute(select(t))]
            if t.name == "repositorio_archivos":  # las rutas D:\SICODE\... se vuelven rutas del servidor
                from app.modulos.repositorio.router import REPO_DIR

                for f in filas:
                    f["file_path"] = os.path.join(REPO_DIR, f["filename_storage"])
            if filas:
                dst.execute(t.insert(), filas)
            print(f"  {t.name}: {len(filas)} filas")

        # las columnas id vienen con valores propios: hay que adelantar las secuencias
        for t in tablas:
            if "id" in t.c and t.c.id.primary_key:
                dst.execute(text(
                    f"SELECT setval(pg_get_serial_sequence('{t.name}', 'id'), COALESCE((SELECT MAX(id) FROM {t.name}), 1))"
                ))
    print("Migracion lista.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
