# Cómo contribuir

1. **Issue primero:** toda tarea nace como un Issue (plantilla *Historia de usuario* o *Error*) y se asigna a un
   milestone (sprint).
2. **Rama:** `feature/HU10-ribot-resoluciones`, `fix/descripcion-corta` o `docs/tema`.
3. **Commits:** mensajes cortos que empiezan con el ID del componente de la
   [matriz de control de versiones](docs/MATRIZ_CONTROL_VERSIONES.md), por ejemplo
   `SICODE-006-GRADUALIDAD: corrige el tope de la multa`. Si no aplica a un componente, usa `docs:`, `chore:` o `ci:`.
   La matriz y su historial se actualizan solos en cada push a `main`.
   Para cerrar una tarea desde el commit, agrega `Closes #n` al mensaje: el Issue se cierra y pasa a **Done** en el
   [tablero](https://github.com/users/alexito-dev/projects/1).
4. **Pull request:** enlaza el Issue (`Closes #n`), completa la lista de verificación y espera a que las pruebas
   de GitHub Actions pasen.
5. **Pruebas:** toda historia nueva incluye pruebas (`python -m pytest -q`).
6. **Datos sensibles:** nunca subas credenciales, `.env`, bases de datos ni documentos reales de la institución.
