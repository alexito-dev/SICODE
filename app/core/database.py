from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

# SQLite en el equipo del usuario (.exe); PostgreSQL en el servidor (DATABASE_URL=postgresql+psycopg2://...)
if settings.DATABASE_URL.startswith("sqlite"):
    # check_same_thread=False es necesario solo para SQLite
    engine = create_engine(settings.DATABASE_URL, connect_args={"check_same_thread": False, "timeout": 15})
else:
    engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=10)

# Crear una clase SessionLocal configurada
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Clase base para nuestros modelos
Base = declarative_base()


def migrar_esquema(eng=None):
    """Agrega columnas nuevas a tablas existentes (create_all no altera tablas ya creadas)."""
    from sqlalchemy import inspect, text

    eng = eng or engine
    insp = inspect(eng)
    if "users" in insp.get_table_names():
        columnas = {c["name"] for c in insp.get_columns("users")}
        if "division" not in columnas:
            with eng.begin() as conn:
                conn.execute(text("ALTER TABLE users ADD COLUMN division VARCHAR"))


def get_db():
    """
    Generador de dependencias para obtener una sesión de base de datos.
    Asegura que la sesión se cierre después de cada petición.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
 