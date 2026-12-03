# SICODE — Sistema Integrado de Control de Deuda y Cobranza Coactiva

[![Pruebas](https://github.com/alexito-dev/SICODE/actions/workflows/pruebas.yml/badge.svg)](https://github.com/alexito-dev/SICODE/actions/workflows/pruebas.yml)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![Metodología](https://img.shields.io/badge/Metodolog%C3%ADa-Scrum-1F3864)

Plataforma web modular basada en **FastAPI** que automatiza procesos documentales y administrativos de la
División de Control de Deuda y Cobranza Coactiva (SUNAT, Intendencia Regional Junín – Huancayo).
Proyecto de tesis de la Escuela Académica Profesional de Ingeniería de Sistemas e Informática,
Universidad Continental.

> Tesis: *Desarrollo e implementación de SICODE, una plataforma web modular basada en FastAPI para la
> automatización de procesos documentales y administrativos en la División de Control de Deuda y Cobranza
> Coactiva de la SUNAT, Huancayo, 2026.*

## Módulos (21)

| Familia | Módulos |
|---|---|
| Cobranza y control de deuda | Compromisos, Piloto, Gradualidad, NotiValores, Odi |
| Documentos y resoluciones | DocCheck, AutoDoc, RIbot, ScanDoc, Docly, Signa, DataMask, FormExp |
| Consulta externa y búsqueda | Boletín, BPSearch, Seace, MEFProy |
| Datos y utilitarios | CSV2Excel, Repositorio, SCADBot, QBot |

Cada módulo vive en `app/modulos/<módulo>/` con su `router.py` y sus plantillas.
Los roles del sistema son **Administrador, Supervisor, Colaborador Plus y Colaborador**, y cada usuario
pertenece a una división (control, cobranza o ambas).

## Inteligencia artificial

SICODE **no entrena modelos propios**. Su único componente de IA es el OCR preentrenado (**EasyOCR**) del
módulo **DataMask**, junto con **pdf2docx**. Los demás módulos funcionan con reglas y plantillas.
Detalle en [`docs/METODOLOGIA_IA.md`](docs/METODOLOGIA_IA.md).

## Ejecución local

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Abre <http://127.0.0.1:8000>. Los datos se guardan en la carpeta que indica la variable de entorno
`SICODE_ROOT`.

## Pruebas

```powershell
pip install pytest pytest-cov
python -m pytest -q --cov=app
```

Las pruebas corren automáticamente en **GitHub Actions** (`.github/workflows/pruebas.yml`) en cada
`push` y `pull request`. Usan una base de datos temporal y nunca tocan los datos reales.

## Despliegue

El despliegue usa **Docker** (`Dockerfile`, `deploy/docker-compose.prod.yml`) con PostgreSQL y un script
(`deploy/deploy.sh`) que sube, construye y reinicia el servicio en un VPS, detrás de un proxy inverso con
HTTPS: <https://sicodec.arno.services>. Es un servidor de pruebas externo a la red institucional. Hay un
script de respaldo (`deploy/backup.sh`) y uno de migración de SQLite a PostgreSQL.

## Metodología de desarrollo

Se aplicó **Scrum** con 6 sprints y un product backlog de 13 historias de usuario priorizadas con MoSCoW.
Las historias están como **Issues** (con un *milestone* por sprint) y en un tablero de **Projects**.
Ver [`docs/SCRUM.md`](docs/SCRUM.md) y [`CHANGELOG.md`](CHANGELOG.md).

## Documentación

- [Tablero Scrum (GitHub Projects)](https://github.com/users/alexito-dev/projects/1): historias, sprints y pendientes; se actualiza solo.
- [`docs/SCRUM.md`](docs/SCRUM.md): backlog, sprints y definición de terminado.
- [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md): capas y estructura del código.
- [`docs/METODOLOGIA_IA.md`](docs/METODOLOGIA_IA.md): componente de IA y su metodología.
- [`docs/matriz_de_datos_SICODE.xlsx`](docs/matriz_de_datos_SICODE.xlsx): matriz de datos del estudio (**datos simulados con fines del curso**).
- [`docs/MATRIZ_CONTROL_VERSIONES.md`](docs/MATRIZ_CONTROL_VERSIONES.md) y [`docs/Matriz_Registro_Control_de_Versiones.xlsx`](docs/Matriz_Registro_Control_de_Versiones.xlsx): matriz de control de versiones (componente, commit, pruebas y evidencia).
- [`CONTRIBUTING.md`](CONTRIBUTING.md): flujo de trabajo.

## Autor

Alex Jesús Zorrilla Apumayta — Universidad Continental.
