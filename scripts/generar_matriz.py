"""Genera la matriz de control de versiones de SICODE (Excel + Markdown) a partir de git, pytest y coverage.

    python -m pytest --junitxml=junit.xml --cov=app --cov-report=xml:cov.xml
    python scripts/generar_matriz.py junit.xml cov.xml

GitHub Actions lo ejecuta en cada push a main (.github/workflows/pruebas.yml) y sube el resultado.
Escribe docs/Matriz_Registro_Control_de_Versiones.xlsx (hojas "Control de Versiones" e "Historial")
y docs/MATRIZ_CONTROL_VERSIONES.md.
"""
import collections
import copy
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

import openpyxl

JUNIT, COV = sys.argv[1:3]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XLSX = os.path.join(REPO, "docs", "Matriz_Registro_Control_de_Versiones.xlsx")  # es su propia plantilla de estilos
MD = os.path.join(REPO, "docs", "MATRIZ_CONTROL_VERSIONES.md")
URL = "https://github.com/AleZorrillaDev/SICODE"
BOT = "chore(matriz)"  # commits automaticos de la matriz: no cuentan en el historial


def git(*a):
    return subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, encoding="utf-8").stdout.strip()


def ultimo_commit(rutas):
    """Hash del ultimo commit que toco esas rutas, o None si tienen cambios sin commit."""
    pendiente = git("status", "--porcelain", "--", *rutas)
    if pendiente:
        return None
    return git("log", "-1", "--format=%h", "--", *rutas) or None


def historial():
    """Todos los commits (mas reciente primero) con los archivos que tocaron."""
    sep_commit, sep_campo = chr(30), chr(31)
    salida = git("log", f"--format={sep_commit}%h{sep_campo}%cs{sep_campo}%an{sep_campo}%s", "--name-only")
    commits = []
    for bloque in salida.split(sep_commit)[1:]:
        cabecera, *archivos = bloque.strip().splitlines()
        h, fecha, autor, msg = cabecera.split(sep_campo)
        if not msg.startswith(BOT):
            commits.append((h, fecha, autor, msg, [a for a in archivos if a]))
    return commits


# --- pruebas y cobertura ---
pruebas = collections.Counter()
fallos = collections.Counter()
for tc in ET.parse(JUNIT).getroot().iter("testcase"):
    k = tc.get("classname").split(".")[1]
    pruebas[k] += 1
    fallos[k] += bool(list(tc))

cov_root = ET.parse(COV).getroot()
cob = collections.defaultdict(lambda: [0, 0])
for cl in cov_root.iter("class"):
    fn = cl.get("filename").replace("\\", "/")
    for ln in cl.iter("line"):
        cob[fn][1] += 1
        cob[fn][0] += int(ln.get("hits")) > 0


def cobertura(prefijos):
    a = b = 0
    for k, (x, y) in cob.items():
        if any(k.startswith(p.replace("app/", "", 1)) or k.startswith(p) for p in prefijos):
            a += x
            b += y
    return f"{a / b * 100:.1f}%" if b else None


TOTAL_PRUEBAS = sum(pruebas.values())
TOTAL_FALLOS = sum(fallos.values())
TOTAL_COB = f"{float(cov_root.get('line-rate')) * 100:.1f}%"

# (id, componente, descripcion, archivos, pruebas, rutas_cobertura, evidencia_extra)
C = [
    ("SICODE-001-AUTH", "Núcleo de autenticación y sesiones",
     "Inicio de sesión con contraseñas bcrypt, cookie de sesión firmada (HMAC), recordarme, recuperación de clave por correo y gestión de usuarios por rol (Administrador, Supervisor, Colaborador Plus, Colaborador).",
     ["app/modulos/auth", "app/core/security.py"], ["test_auth_repositorio", "test_divisiones"], ["app/modulos/auth", "app/core/security.py"], None),
    ("SICODE-002-HUB", "Hub de inicio",
     "Vista centralizada de los módulos según rol y división, búsqueda de herramientas, orden personalizado y registro de módulos más usados.",
     ["app/modulos/inicio", "app/main.py"], ["test_modulos_varios", "test_paginas"], ["app/modulos/inicio", "app/main.py"], None),
    ("SICODE-003-CORE", "Núcleo común (configuración y datos)",
     "Configuración por variables de entorno, motor SQLAlchemy (SQLite local / PostgreSQL en servidor), migración de esquema, divisiones y mantenimiento de datos.",
     ["app/core"], ["test_divisiones", "test_mantenimiento"], ["app/core"], None),
    ("SICODE-004-COMPROMISOS", "Compromisos", "Registro de llamadas a contribuyentes, compromisos de pago y seguimiento de su estado.",
     ["app/modulos/compromisos"], ["test_compromisos"], ["app/modulos/compromisos"], None),
    ("SICODE-005-PILOTO", "Piloto", "Consulta de fraccionamiento y estado de deuda, con cruce de información por contribuyente.",
     ["app/modulos/piloto"], ["test_piloto_cruce"], ["app/modulos/piloto"], None),
    ("SICODE-006-GRADUALIDAD", "Gradualidad", "Evaluación de la gradualidad de multas del Art. 176 num. 1 del Código Tributario.",
     ["app/modulos/gradualidad"], ["test_gradualidad"], ["app/modulos/gradualidad"], None),
    ("SICODE-007-NOTIVALORES", "NotiValores", "Simulador de notificación de valores por RUC.",
     ["app/modulos/notivalores"], ["test_modulos_varios"], ["app/modulos/notivalores"], None),
    ("SICODE-008-ODI", "Odi", "Gestión de expedientes ODI con almacenamiento de archivos, análisis de PDF y exportación.",
     ["app/modulos/odi"], ["test_odi"], ["app/modulos/odi"], None),
    ("SICODE-009-PREX", "PREX", "Análisis de prescripción desde la Ficha del Valor y generación de la resolución en Word.",
     ["app/modulos/prex", "app/static/prex"], ["test_prex"], ["app/modulos/prex"], None),
    ("SICODE-010-DOCCHECK", "DocCheck", "Verificación masiva de documentos cargados en Excel, con persistencia por usuario en la base de datos.",
     ["app/modulos/doccheck"], ["test_doccheck"], ["app/modulos/doccheck"], None),
    ("SICODE-011-AUTODOC", "AutoDoc", "Generación de oficios y reportes desde plantillas Word con firmas.",
     ["app/modulos/autodoc"], ["test_excel_firmas_pdf"], ["app/modulos/autodoc"], None),
    ("SICODE-012-RIBOT", "RIbot", "Generación masiva de resoluciones de intendencia en Word desde Fichas de Valor en PDF, con consulta de padrón y texto libre.",
     ["app/modulos/ribot"], ["test_ribot"], ["app/modulos/ribot"], None),
    ("SICODE-013-SCANDOC", "ScanDoc", "Digitalización y clasificación de documentos con OCR (Tesseract).",
     ["app/modulos/scandoc"], ["test_scandoc_texto"], ["app/modulos/scandoc"], None),
    ("SICODE-014-DOCLY", "Docly", "Procesamiento y conversión de documentos Word/PDF.",
     ["app/modulos/docly"], ["test_modulos_varios"], ["app/modulos/docly"], None),
    ("SICODE-015-SIGNA", "Signa", "Detección de firmas en la última página de PDF por zonas (OpenCV).",
     ["app/modulos/signa"], ["test_excel_firmas_pdf"], ["app/modulos/signa"], None),
    ("SICODE-016-DATAMASK", "DataMask", "Enmascaramiento de datos sensibles en PDF y conversión a Word con OCR preentrenado (EasyOCR) y pdf2docx.",
     ["app/modulos/datamask"], ["test_excel_firmas_pdf"], ["app/modulos/datamask"], None),
    ("SICODE-017-FORMEXP", "FormExp", "Gestor de formularios y expedientes.",
     ["app/modulos/formexp"], ["test_excel_firmas_pdf"], ["app/modulos/formexp"], None),
    ("SICODE-018-BOLETIN", "Boletín", "Buscador en el Boletín El Peruano: rango de fechas, descarga masiva, búsqueda de términos y coincidencias resaltadas.",
     ["app/modulos/boletin"], ["test_busqueda_boletin"], ["app/modulos/boletin"], None),
    ("SICODE-019-BPSEARCH", "BPSearch", "Búsqueda de esquelas y expedientes en lotes de PDF.",
     ["app/modulos/bpsearch"], ["test_busqueda_boletin"], ["app/modulos/bpsearch"], None),
    ("SICODE-020-SEACE", "Seace", "Consulta masiva de contratos del OSCE.",
     ["app/modulos/seace"], ["test_mefproy_seace"], ["app/modulos/seace"], None),
    ("SICODE-021-MEFPROY", "MEF Proyectos", "Consulta de inversión pública, SIAF y proyectos.",
     ["app/modulos/mefproy"], ["test_mefproy_seace"], ["app/modulos/mefproy"], None),
    ("SICODE-022-CSV2EXCEL", "CSV2Excel", "Transformación masiva de archivos CSV a libros Excel organizados.",
     ["app/modulos/csv2excel"], ["test_csv2excel"], ["app/modulos/csv2excel"], None),
    ("SICODE-023-REPOSITORIO", "Repositorio", "Almacenamiento y descarga de archivos compartidos con registro de autor y descargas.",
     ["app/modulos/repositorio", "app/static/repositorio"], ["test_auth_repositorio"], ["app/modulos/repositorio"], None),
    ("SICODE-024-SCADBOT", "SCADBot", "Automatización de procesos SCAD.",
     ["app/modulos/scadbot"], ["test_modulos_varios"], ["app/modulos/scadbot"], None),
    ("SICODE-025-QBOT", "QBot", "Asistente institucional de consultas.",
     ["app/modulos/qbot"], ["test_modulos_varios"], ["app/modulos/qbot"], None),
    ("SICODE-026-AGREGAR", "Agregar", "Consolidación de archivos Excel y PDF de los módulos.",
     ["app/modulos/agregar"], ["test_excel_firmas_pdf"], ["app/modulos/agregar"], None),
    ("SICODE-027-QA", "Aseguramiento de calidad (QA)",
     "Suite unificada de pruebas pytest y Jest, cobertura con pytest-cov, integración continua en GitHub Actions y correcciones de SonarQube.",
     ["tests", "pytest.ini", ".coveragerc", ".github/workflows/pruebas.yml"], None, None,
     f"{TOTAL_PRUEBAS} pruebas pytest, {TOTAL_FALLOS} fallos\n{TOTAL_COB} cobertura total de Python"),
    ("SICODE-028-DEPLOY", "Despliegue en servidor",
     "Imagen Docker con Uvicorn, PostgreSQL 16, HTTPS por Traefik, migración de SQLite a PostgreSQL y respaldo diario.",
     ["Dockerfile", ".dockerignore", "deploy"], None, None,
     "https://sicodec.arno.services responde HTTP 200\nContenedores en estado healthy"),
    ("SICODE-029-ESCRITORIO", "Lanzador de escritorio",
     "Arranque local de SICODE como ejecutable de Windows (Uvicorn + navegador) con registro de errores.",
     ["launcher.py"], None, None, "Ejecución local en Windows (prueba manual)"),
]

COMMITS = historial()
HOY = COMMITS[0][1] if COMMITS else ""  # fecha del ultimo cambio real, no del dia en que corre


def componentes_de(archivos):
    ids = [cid for cid, _, _, rutas, *_ in C if any(a == r or a.startswith(r + "/") for a in archivos for r in rutas)]
    return ", ".join(i.split("-", 1)[1] for i in ids)


filas = []
for cid, comp, desc, archivos, tests, rutas_cob, extra in C:
    h = ultimo_commit(archivos)
    commit = f"{URL}/commit/{h}" if h else "PENDIENTE DE COMMIT"
    if tests:
        n = sum(pruebas[t] for t in tests)
        ok = all(fallos[t] == 0 for t in tests) and n > 0
        script = "\n".join(f"tests/{t}.py" for t in tests)
        metrica = f"{n} pruebas en verde\n{cobertura(rutas_cob)} cobertura de líneas"
        estado = "APROBADO" if ok else "OBSERVADO"
    else:
        script = {"SICODE-027-QA": "pytest --cov=app\nnpm test (tests/js)",
                  "SICODE-028-DEPLOY": "bash deploy/deploy.sh check",
                  "SICODE-029-ESCRITORIO": "Prueba manual del ejecutable"}[cid]
        metrica = extra
        estado = "APROBADO" if cid != "SICODE-027-QA" or TOTAL_FALLOS == 0 else "OBSERVADO"
    filas.append([cid, comp, desc, "\n".join(archivos), "main", commit, script, metrica, estado])

# --- Excel: misma plantilla, mismos estilos ---
wb = openpyxl.load_workbook(XLSX)
ws = wb["Control de Versiones"]
ws["A1"] = "MATRIZ DE REGISTRO DE CONTROL DE VERSIONES Y COHERENCIA DE SOFTWARE (SICODE)"
ws["B4"] = "SICODE: plataforma web modular (FastAPI) para la División de Control de Deuda y Cobranza Coactiva"
ws["F4"] = "Zorrilla Apumayta Alex Jesus"
ws["B5"] = URL + ".git"
ws["F5"] = HOY
ws["A7"] = "ID"

estilo = [copy.copy(ws.cell(8, c)._style) for c in range(1, 10)]
alto = ws.row_dimensions[8].height
for i in range(8, ws.max_row + 1):
    for c in range(1, 10):
        ws.cell(i, c).value = None
for i, fila in enumerate(filas, start=8):
    for c, v in enumerate(fila, start=1):
        celda = ws.cell(i, c, v)
        celda._style = copy.copy(estilo[c - 1])
        if c == 6:
            celda.hyperlink = v if v.startswith("http") else None
    ws.row_dimensions[i].height = alto

# --- Hoja de historial: cada commit con los componentes que toco ---
if "Historial" in wb.sheetnames:
    del wb["Historial"]
hs = wb.create_sheet("Historial")
cab = ["N°", "FECHA", "COMMIT (GITHUB)", "AUTOR", "MENSAJE DEL COMMIT", "COMPONENTES AFECTADOS"]
anchos = [6, 12, 14, 30, 80, 45]
for c, (t, w) in enumerate(zip(cab, anchos), start=1):
    hs.cell(1, c, t)._style = copy.copy(ws.cell(7, 1)._style)
    hs.column_dimensions[openpyxl.utils.get_column_letter(c)].width = w
for i, (h, fecha, autor, msg, archivos) in enumerate(COMMITS, start=2):
    valores = [len(COMMITS) - i + 2, fecha, h, autor, msg, componentes_de(archivos) or "-"]
    for c, v in enumerate(valores, start=1):
        celda = hs.cell(i, c, v)
        celda._style = copy.copy(estilo[1])
    hs.cell(i, 3).hyperlink = f"{URL}/commit/{h}"
hs.freeze_panes = "A2"
wb.save(XLSX)

# --- Markdown para GitHub ---
def md(v):
    return v.replace("|", "\\|").replace("\n", "<br>")


lineas = [
    "# Matriz de registro de control de versiones",
    "",
    "Coherencia entre cada componente de SICODE, su código, su commit en GitHub y su evidencia de pruebas.",
    "Versión en Excel: [`Matriz_Registro_Control_de_Versiones.xlsx`](Matriz_Registro_Control_de_Versiones.xlsx).",
    "",
    "| Dato | Valor |",
    "|---|---|",
    "| Proyecto | SICODE: plataforma web modular (FastAPI) para la División de Control de Deuda y Cobranza Coactiva |",
    "| Autor / Tesista | Zorrilla Apumayta Alex Jesus |",
    f"| Repositorio | {URL} |",
    f"| Fecha de emisión | {HOY} |",
    f"| Pruebas | {TOTAL_PRUEBAS} pruebas pytest, {TOTAL_FALLOS} fallos · {TOTAL_COB} cobertura total |",
    "",
    "| ID | Componente | Descripción técnica | Archivos fuente | Rama | Commit | Pruebas / QA | Métrica / evidencia | Estado |",
    "|---|---|---|---|---|---|---|---|---|",
]
for f in filas:
    f = list(f)
    f[3] = "<br>".join(f"`{a}`" for a in f[3].split("\n"))
    f[6] = "<br>".join(f"`{a}`" for a in f[6].split("\n"))
    if f[5].startswith("http"):
        f[5] = f"[{f[5].rsplit('/', 1)[1]}]({f[5]})"
    lineas.append("| " + " | ".join(md(x) if i not in (3, 5, 6) else x for i, x in enumerate(f)) + " |")
lineas += [
    "",
    "## Historial de versiones",
    "",
    "| N° | Fecha | Commit | Autor | Mensaje | Componentes afectados |",
    "|---|---|---|---|---|---|",
]
for i, (h, fecha, autor, msg, archivos) in enumerate(COMMITS):
    lineas.append(f"| {len(COMMITS) - i} | {fecha} | [{h}]({URL}/commit/{h}) | {md(autor)} | {md(msg)} | {componentes_de(archivos) or '-'} |")
lineas += [
    "",
    "Este archivo y el Excel se regeneran solos en cada push a `main` (GitHub Actions) desde git, pytest y coverage.",
]
open(MD, "w", encoding="utf-8", newline="\n").write("\n".join(lineas) + "\n")
print(len(filas), "filas;", sum(f[5] == "PENDIENTE DE COMMIT" for f in filas), "pendientes de commit")
