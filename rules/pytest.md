---
paths:
  - "**/*.py"
---
# Ejecución de pytest

- Mientras iteras sobre un cambio, ejecuta solo los tests relevantes a ese cambio
  (`pytest ruta/test_x.py::test_y`, `-k <patrón>`, `--lf`). No corras la suite completa.
- La suite completa de pytest se corre una sola vez, al final, cuando los cambios
  estén terminados y validados.
