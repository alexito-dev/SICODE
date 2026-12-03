# Metodología aplicada al componente de inteligencia artificial de SICODE

SICODE **no entrena ningún modelo propio**. Su único componente de IA es el reconocimiento óptico de
caracteres (OCR) del módulo **DataMask**, que usa el modelo preentrenado **EasyOCR** (`easyocr==1.7.2`)
junto con la librería **pdf2docx** (`pdf2docx==0.5.12`) para convertir PDF —incluidos los digitalizados—
en documentos Word editables. Los demás módulos (RIbot, Boletín, DocCheck, AutoDoc, Compromisos, Piloto…)
funcionan con reglas y plantillas, sin IA.

![Mapa conceptual de la IA en SICODE](mapa_conceptual_ia.png)

Se siguió una adaptación de las fases de **CRISP-DM**, donde la fase de modelado se reemplaza por la
*selección e integración* de un modelo preentrenado.

| Fase | Qué se hizo en SICODE | Dónde está en el código |
|---|---|---|
| 1. Comprensión del problema | Convertir PDF (digitalizados o no) en Word editable para revisión y reutilización | `app/modulos/datamask/` |
| 2. Comprensión y preparación de los datos | Se distingue el PDF de texto nativo del PDF escaneado; cada uno requiere un tratamiento distinto | `datamask/router.py` |
| 3. Selección del modelo | EasyOCR preentrenado (español/inglés, ejecución local, sin GPU); pdf2docx para texto nativo; no se entrena nada | `requirements.txt` |
| 4. Integración | El usuario carga el PDF; DataMask aplica la conversión según el tipo de archivo y entrega el Word. Si el OCR falla, usa pdf2docx como respaldo | `datamask/router.py` |
| 5. Evaluación | Criterio: fidelidad del texto convertido respecto del original, medida por comparación manual sobre una muestra por tipo de documento | Tesis, apartado 8.3 y Tabla 25 |
| 6. Despliegue y monitoreo | Opera dentro de SICODE; límites conocidos: menor fidelidad en escaneos de baja resolución y sellos | Tesis, apartado 8.4 |

## Datos del estudio

La matriz de datos del estudio (filas = 30 colaboradores, columnas = variables; **datos simulados con
fines del curso**) está en [`matriz_de_datos_SICODE.xlsx`](matriz_de_datos_SICODE.xlsx), con hojas de
resumen estadístico (t pareada, d de Cohen, correlaciones), prueba piloto y diccionario de variables.
