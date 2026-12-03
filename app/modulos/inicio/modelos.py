"""Tablas de la base de datos del módulo Inicio (SQLAlchemy)."""
import datetime

from sqlalchemy import Column, DateTime, Integer, String

from app.core.database import Base


class UsoModulo(Base):
    """Una visita de un usuario a la pagina principal de un modulo (base del ranking 'Mas usadas')."""

    __tablename__ = "uso_modulos"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True, nullable=False)
    modulo = Column(String, index=True, nullable=False)
    fecha = Column(DateTime, default=datetime.datetime.now, index=True, nullable=False)
