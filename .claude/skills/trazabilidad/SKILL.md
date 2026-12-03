---
name: trazabilidad
description: Flujo Issue -> prompt -> revisión -> PR de SICODE. Úsalo al construir o ajustar una historia de usuario para dejar trazabilidad entre requerimiento, prompt, cambio y prueba.
---

# Trazabilidad requerimiento → prompt → cambio → prueba

1. **Leer el requerimiento:** abre el Issue de la historia (por ejemplo HU10) con `gh issue view <n>` y toma sus criterios de aceptación.
2. **Prompt de construcción:** formula el cambio con contexto (módulo en `app/modulos/<módulo>/`), comportamiento esperado y criterios de aceptación. Anótalo en el Issue como comentario.
3. **Implementar** solo lo pedido, siguiendo la estructura del módulo.
4. **Revisión de construcción:** corre `python -m pytest -q` y revisa los hallazgos de calidad (SonarQube). Si algo falla, redacta un **prompt de ajuste** con el hallazgo y repite.
5. **Integrar:** commit con prefijo (`feat:`, `fix:`, `refactor:`, `test:`), rama `feature/HUxx-...` y pull request con `Closes #<n>`.
6. **Registrar:** deja el prompt y su ajuste como comentario del Issue (sin credenciales ni datos reales).
