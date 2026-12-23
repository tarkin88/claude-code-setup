---
paths:
  - "**/migrations/*.py"
---
# Migraciones de Django

- Prohibido modificar, renombrar o borrar una migración que ya está en la rama base o aplicada en un entorno compartido. Para corregirla, crea una nueva. Compruébalo con `git log <rama base> -- <archivo>`; si no puedes confirmar que es nueva, trátala como aplicada y pregunta.
- Una migración nueva de la rama actual sí se puede ajustar. Si ya se aplicó en local, avisa que hay que revertirla antes de editarla.
- Al crear o ajustar una migración, indica siempre que se debe revisar su SQL con `python manage.py sqlmigrate <app> <número>` (con el prefijo del proyecto, p. ej. `uv run`) y señala qué locks toma.
- Nunca corras `migrate` contra una base compartida, de staging o de producción.

Advierte de forma explícita, antes de escribirla, si la migración incluye una operación bloqueante o destructiva en PostgreSQL:

- **Índices** en tablas con datos: `AddIndexConcurrently` / `RemoveIndexConcurrently` con `atomic = False`, en su propia migración. `AddIndex`, `db_index=True` y `unique=True` bloquean escrituras.
- **Columna `NOT NULL`** nueva: sin valor por defecto falla si la tabla tiene filas, y con uno volátil reescribe la tabla. Hazlo en pasos: agregar como nullable, rellenar por lotes y después restringir.
- **`null=True` → `null=False`**: recorre toda la tabla con un lock exclusivo y falla si quedan nulos.
- **Cambio de tipo de columna**: puede reescribir la tabla y sus índices con un lock exclusivo.
- **FK y `CHECK`** en tablas grandes: agrégalos con `NOT VALID` y valida en otra migración (`AddConstraintNotValid` y `ValidateConstraint` para `CHECK`).
- **`RemoveField`, `DeleteModel` y renombres**: pierden datos o rompen las instancias que aún corren el código anterior. Primero se despliega el código que deja de usarlos.
- **`RunPython` y `RunSQL`**: con reversa, por lotes, usando `apps.get_model` y sin mezclarse con cambios de esquema.
