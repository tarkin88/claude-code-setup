# Línea de estado

[English](statusline.md) · **Español**

Muestra al pie de Claude Code el directorio, la rama de git, el modelo y su esfuerzo, el contexto, el uso de 5 h y la duración de la sesión. Es opcional: el [instalador](../README.es.md#2-corre-el-instalador) pregunta si la quieres.

![Línea de estado: directorio, rama, modelo, esfuerzo, contexto, uso de 5 h y duración, y una segunda línea con el avance de las tareas](images/statusline.png)

- Junto a la rama, `*` indica cambios sin commitear y `(W)` que estás en un worktree.
- Las barras de contexto y de uso de 5 h pasan a amarillo desde 70% y a rojo desde 90%.
- Los colores salen del tema de tu terminal, así que pueden variar respecto a la imagen.

## Tareas

Si la rama tiene tareas de `/kickoff`, una segunda línea muestra el avance con la última hecha, la actual y la siguiente. Salen de `.scratch/tasks/<rama>.md`, con `/` cambiada por `-`. Así avanza:

![Línea de tareas en cuatro momentos: al empezar, a la mitad, en la última tarea y al terminar](images/statusline-tasks.es.png)

## Quitarla o volver a ponerla

Para quitar la línea de estado o volver a ponerla, corre `~/.claude/install.py`.

[← Volver al README](../README.es.md)
