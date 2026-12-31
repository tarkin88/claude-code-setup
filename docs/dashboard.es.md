# Dashboard de sesiones

[English](dashboard.md) · **Español**

Una página local que muestra tus sesiones abiertas de Claude Code y tus estadísticas de uso. Un hook `SessionStart` levanta su servidor al abrir Claude Code, sin abrir el browser: guarda `http://127.0.0.1:4747` como marcador.

## Sesiones

Tiene aspecto de terminal, y cada sesión abierta es un panel con un personaje en su oficina, primero quien te necesita:

![Cuatro sesiones en paneles con su oficina en pixel art: una espera una respuesta, con su lista de tareas abierta, otra está en tu turno y dos trabajan; tres tienen agentes que ayudan](images/dashboard-sessions.png)

### Estados

La etiqueta de la esquina superior derecha dice en qué está cada sesión, y el borde del panel lleva su color:

| Etiqueta | Color | Qué significa |
|----------|-------|---------------|
| `! permission` | Rojo | Espera que apruebes una acción. |
| `! question` | Amarillo | Espera que respondas una pregunta. |
| `● your turn` | Verde (azul en Rosé Pine) | Terminó y espera tu siguiente mensaje. |
| `● background` | Morado | Terminó, pero dejó comandos corriendo. |
| `● working` | Azul verdoso | Sigue en marcha. |
| `? unknown` | Gris | Claude Code escribió un estado que el dashboard no conoce. |

Si espera por otro motivo, dice `! needs you` en rojo. El título de la pestaña cuenta las sesiones que esperan un permiso o una respuesta.

### Agentes

Si la sesión tiene agentes trabajando, salen detrás del personaje principal, que es quien los coordina:

1. El primero hace una lluvia de ideas en su propio pizarrón.
2. El segundo está frente al pizarrón de las tareas.
3. El tercero discute las ideas con el primero.
4. El cuarto trabaja en un escritorio al fondo.

Del quinto en adelante no se dibujan, pero el panel dice cuántos son y qué hace cada uno. El orden es el de su id, no el de llegada: cuando uno termina o llega otro, los demás pueden cambiar de lugar. Uno que se corta a medias puede seguir ahí hasta que cierres la sesión.

### Tareas y detalles

Cada panel muestra el avance de las tareas de la rama (`.scratch/tasks/`), y el pizarrón de la oficina lleva una nota por tarea, hasta 15: verde si está hecha, amarilla si falta.

Bajo la oficina siempre se ven el modelo con su effort, los tokens de contexto en uso, los agentes, la última acción, la rama y el tiempo de trabajo. Solo la lista de tareas está plegada: se abre al hacer clic en la barra de avance. Mientras una sesión te espera, su última acción es la pregunta o el permiso que sale arriba. El modelo y el contexto son los de la última respuesta, sin contar a los agentes; al compactar, el contexto se oculta hasta la siguiente.

## Estadísticas

Van debajo de las sesiones, plegadas en una línea con los totales de hoy. Al hacer clic salen las gráficas de hoy, y se pueden ver las de 7 o 30 días, que agregan la gráfica por día:

![Estadísticas de 7 días con gráficas por día, hora y proyecto, en modo claro](images/dashboard-stats.png)

El costo es el estimado de Claude Code, que lo guarda, igual que las líneas, al cerrar cada sesión. Por eso ninguno incluye las sesiones abiertas; el número de sesiones y el tiempo de trabajo sí.

## Aspecto

Caben dos sesiones por fila, o una en ventanas de menos de unos 1240 px, y las oficinas crecen con el panel. Todos los paneles miden lo mismo de alto. Una sola sesión tiene un panel más ancho, de hasta 980 px. Así se ve todo en una pantalla ancha:

![Vista ancha: arriba cuatro sesiones con su oficina, dos por fila, y abajo las estadísticas de hoy plegadas en una línea](images/dashboard-wide.png)

Arriba a la derecha se elige el tema:

- Everforest, el que trae por defecto.
- Rosé Pine: Dawn en claro y Moon en oscuro.
- Catppuccin: Latte en claro y Mocha en oscuro.
- Monokai Pro: versión no oficial, inspirada en [el original](https://monokai.pro/).

Un botón cambia entre claro y oscuro; al inicio sigue al sistema. La ventana de cada oficina muestra el sol en modo claro y la luna en modo oscuro.

## Servidor

Es de solo lectura, no usa dependencias y solo acepta conexiones de tu equipo. Lee archivos internos de Claude Code (`sessions/` y `projects/`), cuyo formato puede cambiar entre versiones.

El servidor sigue corriendo al cerrar Claude Code, y las demás sesiones reutilizan el mismo. Para detenerlo, por ejemplo después de actualizar el repositorio (la siguiente sesión levanta la versión nueva):

```sh
pkill -f 'server.py --no-open'
```

Para levantarlo a mano y abrir el browser, corre `python3 ~/.claude/dashboard/server.py`; acepta otro puerto como argumento si el 4747 está ocupado. Si no quieres que arranque solo, quita su hook de `settings.json`.

[← Volver al README](../README.es.md)
