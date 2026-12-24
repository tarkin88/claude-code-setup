---
paths:
  - "**/*.sql"
---
# Scripts SQL

- Valores que cambian entre ejecuciones (CURP, ids, fechas, montos) van como variables de psql al inicio (`\set curp 'XXXX'`) y se usan como `:'curp'`. Nunca los dejes hardcodeados en el cuerpo.
- Resuelve las llaves una sola vez (p. ej. el `person_id` a partir de la CURP) en un CTE o un `\gset` y falla rápido si no existe.
- Todo script que escribe va dentro de una transacción que termina en `ROLLBACK;`, con un `SELECT` de verificación justo antes. El `COMMIT;` va comentado al lado, para activarlo después de revisar el resultado.
- Nunca `UPDATE` ni `DELETE` sin `WHERE`. Antes de un `UPDATE`/`DELETE` incluye el `SELECT` equivalente comentado para previsualizar las filas afectadas.
- Para datos de prueba, que el script sea re-ejecutable: limpia o evita duplicar lo que él mismo creó (marca los registros con un prefijo o una referencia identificable).
- Toma nombres de tablas y columnas del schema real (modelos, migraciones o el MCP de base de datos), no los supongas.
