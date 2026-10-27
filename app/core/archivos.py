"""Operaciones de archivo bloqueantes.

Se ejecutan con `run_in_threadpool` desde los endpoints async para no frenar el servidor.
"""

import os
import shutil
import tempfile


def guardar_bytes(ruta: str, datos: bytes) -> None:
    with open(ruta, "wb") as destino:
        destino.write(datos)


def guardar_bytes_en_carpeta(ruta: str, datos: bytes) -> None:
    """Igual que guardar_bytes, pero crea antes la carpeta de destino."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    guardar_bytes(ruta, datos)


def guardar_upload(ruta: str, origen) -> None:
    """Copia un archivo subido (objeto con .read) a `ruta`."""
    with open(ruta, "wb") as destino:
        shutil.copyfileobj(origen, destino)


def leer_bytes(ruta: str) -> bytes:
    with open(ruta, "rb") as origen:
        return origen.read()


def copiar_a_temporal(origen, sufijo: str) -> str:
    """Copia un archivo subido a un temporal y devuelve su ruta."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=sufijo) as tmp:
        shutil.copyfileobj(origen, tmp)
        return tmp.name


def dataframe_a_temporal(df, sufijo: str) -> str:
    """Guarda un DataFrame como Excel en un temporal y devuelve su ruta."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=sufijo) as tmp:
        ruta = tmp.name
    df.to_excel(ruta, index=False)
    return ruta
