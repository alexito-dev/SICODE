# Arquitectura de SICODE

Aplicación web monolítica y modular en **Python + FastAPI**, con plantillas HTML en el servidor.

```
app/
├── main.py            # crea la aplicación y registra los módulos
├── core/              # configuración, base de datos, seguridad, modelos y utilidades comunes
├── modulos/           # un paquete por módulo (router.py + templates/ + lógica propia)
├── static/            # estilos, scripts y recursos
├── db/ · data/        # esquema y datos de apoyo
tests/                 # pruebas con pytest (y pruebas de JavaScript en tests/js)
deploy/                # Docker Compose de producción, despliegue, respaldo y migración a PostgreSQL
```

## Capas
1. **Presentación:** plantillas HTML y recursos estáticos; el hub lista los módulos según el rol del usuario.
2. **Aplicación:** un *router* de FastAPI por módulo, con la lógica de cada proceso.
3. **Núcleo común (`app/core`):** autenticación y sesiones, roles, divisiones, acceso a datos y archivos.
4. **Datos:** SQLite en uso local y PostgreSQL en el despliegue con Docker.

## Seguridad
Autenticación con sesión por cookie, roles (Administrador, Supervisor, Colaborador Plus, Colaborador) y
visibilidad de módulos por división. Las claves y credenciales se leen de variables de entorno.

## Despliegue
Imagen Docker (`Dockerfile`) servida con Uvicorn detrás de un proxy inverso con HTTPS; datos persistentes en
un volumen y respaldo con `deploy/backup.sh`.
