# Scrum en SICODE

## Equipo y artefactos
- **Product Owner / Scrum Master / Developer:** el investigador (proyecto individual de tesis).
- **Stakeholders:** responsables y colaboradores de la División de Control de Deuda y Cobranza Coactiva.
- **Artefactos:** product backlog (Issues), sprint backlog (Milestones), incremento (módulos entregados) y
  tablero (GitHub Projects): [https://github.com/users/alexito-dev/projects/1](https://github.com/users/alexito-dev/projects/1).

### Tablero automático
| Evento | Qué pasa en el tablero |
|---|---|
| Se crea un Issue con la plantilla | Entra al tablero en **Todo** |
| Se enlaza un pull request al Issue | La tarea queda vinculada a su cambio |
| Se cierra el Issue (o un commit con `Closes #n` llega a `main`) | Pasa a **Done** |
| Se hace merge del pull request | Su tarea pasa a **Done** |
| Se mueve una tarea a **Done** | Su Issue se cierra solo |

## Product backlog
Priorización **MoSCoW**. Las historias están también en [`../backlog_issues.csv`](../backlog_issues.csv) y como Issues.

| ID | Épica | Historia | Prioridad | Puntos | Sprint |
|---|---|---|---|---|---|
| HU01 | Núcleo | Acceso al sistema mediante autenticación | Must | 3 | 1 |
| HU02 | Hub | Visualización centralizada de los módulos disponibles | Must | 3 | 1 |
| HU07 | Hub | Búsqueda de herramientas dentro del hub | Must | 2 | 1 |
| HU03 | Boletín | Selección de rango de fechas de consulta | Must | 2 | 2 |
| HU08 | Boletín | Descarga masiva de boletines del periodo | Must | 5 | 2 |
| HU04 | Boletín | Búsqueda de término dentro del conjunto de boletines | Must | 5 | 2 |
| HU05 | Boletín | Visualización del documento con coincidencias resaltadas | Must | 3 | 2 |
| HU09 | DocCheck | Verificación masiva de documentos cargados | Should | 5 | 3 |
| HU10 | RIbot | Generación masiva de resoluciones en Word desde Fichas de Valor en PDF | Should | 5 | 4 |
| HU06 | AutoDoc | Generación de oficios y reportes desde plantillas | Should | 5 | 5 |
| HU11 | Compromisos | Registro y consulta de gestión de llamadas | Could | 3 | 6 |
| HU12 | Piloto | Consulta de fraccionamiento y estado de deuda | Could | 3 | 6 |
| HU13 | Hub | Personalización del orden de las aplicaciones | Could | 2 | 6 |

## Sprints
| Sprint | Alcance | Historias | Puntos |
|---|---|---|---|
| 1 | Núcleo del sistema y hub de aplicaciones | HU01, HU02, HU07 | 8 |
| 2 | Módulo Boletín | HU03, HU04, HU05, HU08 | 15 |
| 3 | Módulo DocCheck | HU09 | 5 |
| 4 | Módulo RIbot | HU10 | 5 |
| 5 | Módulo AutoDoc | HU06 | 5 |
| 6 | Compromisos, Piloto y personalización del hub | HU11, HU12, HU13 | 8 |

## Definición de terminado (DoD)
- La historia cumple sus criterios de aceptación.
- Tiene pruebas automatizadas y la suite completa pasa en GitHub Actions.
- Se integró a `main` mediante *pull request* y se documentó en el `CHANGELOG`.
- Se cerró el Issue correspondiente.
