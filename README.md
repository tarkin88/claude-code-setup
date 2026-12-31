# claude-code-setup

Mi configuración de [Claude Code](https://code.claude.com/docs), versionada para tener el mismo entorno en cualquier equipo. El repositorio se clona directamente en `~/.claude` e incluye skills, subagentes de revisión, hooks, reglas, permisos y plugins.

Está pensada para trabajar en español, sobre todo en proyectos Django con PostgreSQL. Claude planea, implementa y revisa; **el commit, el push y el merge los haces tú** (los dos primeros están bloqueados en los permisos).

**Contenido:** [Qué incluye](#qué-incluye) · [Flujo de trabajo](#flujo-de-trabajo-flow) · [Requisitos](#requisitos) · [Instalación](#instalación) · [Personalización](#personalización) · [Estructura](#estructura)

## Qué incluye

### Skills

| Skill | Para qué sirve |
|-------|----------------|
| `/flow` | Lleva una tarea del plan al merge encadenando los cuatro siguientes. |
| `/kickoff` | Afina el plan, crea el ticket y la rama, y guía la implementación con TDD. |
| `/review` | Revisa los cambios con varios agentes en paralelo. |
| `/finish` | Corre lint, tests, docs y revisión antes del PR. |
| `/pr-description` | Redacta la descripción de un PR. |
| `/release-description` | Redacta la descripción de un PR de release (`dev` → `main`). |
| `/explain-query` | Analiza el plan de ejecución de una vista, un queryset o un SQL y propone mejoras. |
| `plain-writing` | Evita que reportes y tickets suenen a texto generado por IA. |

### Automatización y reglas

| Pieza | Qué hace |
|-------|----------|
| Subagente `django-reviewer` | Revisa migraciones, ORM, complejidad y estilo, sin modificar archivos. |
| Subagente `security-auditor` | Busca IDOR, campos expuestos, permisos omitidos e inyección SQL, sin modificar archivos. |
| Hook `scratch-status.sh` | Al iniciar sesión o tras `/clear`, lista los tickets abiertos en `.scratch/`. |
| Hook del [dashboard](#dashboard-de-sesiones) | Al iniciar o retomar una sesión, deja corriendo una página local con tus sesiones y estadísticas. |
| Hook `atlassian-project-only.py` | Deja leer cualquier proyecto de Jira con el MCP de Atlassian, pero escribir solo en el tuyo. Las lecturas se aprueban sin pedirte confirmación. |
| Hook `ruff-format.sh` | Corrige y formatea cada `.py` que edita Claude, si el proyecto configura ruff. |
| Reglas de pytest, SQL y migraciones | Se aplican al trabajar con archivos `*.py`, `*.sql` y `**/migrations/*.py`. |
| [Línea de estado](#línea-de-estado) | Muestra directorio, rama de git, modelo, esfuerzo, contexto, uso de 5 h, duración y avance de las tareas de `/kickoff` (opcional). |

### Plugins habilitados

| Plugin | Para qué se usa |
|--------|-----------------|
| `mattpocock-skills` | Las preguntas del plan y el TDD de `/kickoff`. |
| `playwright` | Controlar un navegador. |
| `context7` | Consultar documentación actualizada de Django y librerías de Python. |
| `ponytail` | Mantener los cambios de código al mínimo necesario. |

Jira (opcional) usa el servidor MCP de Atlassian.

## Flujo de trabajo: `/flow`

![Flujo de desarrollo: arranque, desarrollo, cierre y PR, y release, con el comando que cubre cada parte](docs/images/flujo-general.svg)

`/flow` cubre las fases 1 a 3, pregunta antes de pasar a la siguiente y puede retomar una tarea a medias:

```text
/flow feature <descripción>   # tarea nueva (también bugfix o hotfix)
/flow PROJ-145                # arranca o retoma un ticket
/flow                         # retoma la rama actual
/flow merged                  # el PR ya tiene merge: actualiza el ticket, borra el worktree y revisa la documentación y las notas de memoria
```

El detalle de cada fase y sus diagramas están en **[docs/flow.md](docs/flow.md)**.

## Requisitos

| Herramienta | Para qué |
|-------------|----------|
| `git` (2.31+) y `jq` | Línea de estado (opcional), dashboard (`git`) y hook de ruff (`jq`). |
| `python3` (3.8+) | Instalador, hook de Atlassian y dashboard. |
| `gh` con sesión iniciada | Publicar y consultar PRs desde `/flow`. |
| `uv` | `/finish` y los worktrees de `/kickoff`, en proyectos que lo usen. |
| `ruff` | Hook de formato: usa el del `.venv` del proyecto o el global. Sin él, no hace nada. |
| Node.js (`npx`) | Plugin `playwright` y servidor MCP `dbhub`. |
| Cuenta de Atlassian | Solo si usas Jira. |

## Instalación

### 1. Descarga la configuración

Si `~/.claude` aún no existe:

```sh
git clone https://github.com/tarkin88/claude-code-setup.git ~/.claude
```

Si ya existe:

> [!WARNING]
> Esto sobrescribe los archivos versionados, como `CLAUDE.md`: respáldalos antes. Tu `settings.json` no se toca, salvo que tu `~/.claude` ya sea un repositorio que lo versiona; en ese caso, respáldalo también.

```sh
cd ~/.claude
git init && git remote add origin https://github.com/tarkin88/claude-code-setup.git
git fetch origin && git checkout -f -t origin/main
```

### 2. Corre el instalador

```sh
~/.claude/install.py
```

Si no existe `settings.json`, lo crea a partir de `settings.example.json`. Si ya tienes uno, lo conserva y solo ajusta Jira y la línea de estado: copia a mano lo que quieras del ejemplo (permisos, hooks y plugins).

Después hace dos preguntas, y puedes correrlo otra vez para cambiar las respuestas. La primera es si usarás Jira:

- **Con Jira:** pide la clave del board (`PROJ` en `PROJ-145`), el único donde Claude podrá escribir. La guarda en `jira.json`, que no se versiona.
- **Sin Jira:** quita el hook de Atlassian en `settings.json`. Si ya habías conectado el servidor, quítalo con `claude mcp remove --scope user atlassian`.

La segunda es si quieres la [línea de estado](#línea-de-estado). Viene activada: Enter la acepta y `n` la omite. Si ya usas otra, Enter conserva la tuya.

### 3. Abre Claude Code

1. Los plugins declarados en `settings.json` se instalan al abrirlo; si falta alguno, usa `/plugin`.
2. Inicia sesión en GitHub con `gh auth login`.
3. Si usas Jira, conecta el servidor con `claude mcp add --scope user --transport http atlassian https://mcp.atlassian.com/v2/mcp`, reinicia Claude Code e inicia sesión en Atlassian desde `/mcp`.
4. Para usar `context7`, inicia sesión también desde `/mcp`.
5. En el repositorio de tu proyecto, escribe `/flow feature <descripción>`.

### 4. Conecta dbhub en cada proyecto (opcional)

`dbhub` sirve para consultar bases de datos. Su plugin queda desactivado porque usa una sola conexión global y no lee el `dbhub.toml` del proyecto. En la raíz de cada proyecto donde quieras usarlo:

1. Crea `dbhub.toml` con tus conexiones ([formato](https://dbhub.ai/config/toml)) y agrégalo a `.gitignore` si lleva credenciales.
2. Regístralo:

   ```sh
   claude mcp add dbhub -- npx -y @bytebase/dbhub@latest --transport stdio --config dbhub.toml
   ```

## Personalización

- **Instrucciones globales:** `CLAUDE.md` tiene mis preferencias de idioma, commits y comentarios. Ajústalo a las tuyas.
- **Permisos, modelo y plugins:** están en `settings.json`, que es de cada equipo y git ignora. Ahí van también los datos privados, como el contexto de `autoMode`.
- **Cambios para compartir:** pásalos a mano a `settings.example.json`, sin datos privados.

## Estructura

```text
~/.claude
├── CLAUDE.md        # instrucciones globales
├── settings.example.json  # plantilla de permisos, hooks, modelo y plugins
├── install.py       # crea settings.json y configura Jira y la línea de estado
├── statusline.sh    # línea de estado
├── agents/          # subagentes
├── hooks/           # scripts que corren en eventos de Claude Code
├── rules/           # reglas por tipo de archivo
├── skills/          # skills propios
├── dashboard/       # servidor y página del dashboard de sesiones
├── docs/            # guía de /flow y diagramas
└── tests/           # pruebas del instalador, los hooks, la línea de estado y el dashboard
```

El `.gitignore` es una lista blanca: ignora todo salvo lo anterior. Historial, sesiones, caches, plugins descargados, memoria por proyecto, credenciales y los skills sincronizados desde claude.ai (`skills/synced/`) quedan fuera.

Para correr las pruebas:

```sh
cd ~/.claude && python3 -m unittest discover tests
```

## Dashboard de sesiones

Un hook `SessionStart` levanta un servidor local al abrir Claude Code, sin abrir el browser: guarda `http://127.0.0.1:4747` como marcador. Tiene aspecto de terminal, y cada sesión abierta es un panel con un personaje en su oficina, primero quien te necesita:

![Cuatro sesiones en paneles con su oficina en pixel art: una espera una respuesta, otra está en tu turno y dos trabajan, tres de ellas con agentes que ayudan](docs/images/dashboard-sessions.png)

La etiqueta de la esquina superior derecha dice en qué está cada sesión:

| Etiqueta | Color | Qué significa |
|----------|-------|---------------|
| `! permission` | Rojo | Espera que apruebes una acción. |
| `! question` | Amarillo | Espera que respondas una pregunta. |
| `● your turn` | Verde | Terminó y espera tu siguiente mensaje. |
| `● background` | Morado | Terminó, pero dejó comandos corriendo. |
| `● working` | Azul verdoso | Sigue en marcha. |
| `? unknown` | Gris | Claude Code escribió un estado que el dashboard no conoce. |

Si espera por otro motivo, dice `! needs you` en rojo. El título de la pestaña cuenta las sesiones que esperan un permiso o una respuesta.

Si la sesión tiene agentes trabajando, salen detrás del personaje principal, que es quien los coordina:

1. El primero hace una lluvia de ideas en su propio pizarrón.
2. El segundo está frente al pizarrón de las tareas.
3. El tercero discute las ideas con el primero.
4. El cuarto trabaja en un escritorio al fondo.

Del quinto en adelante no se dibujan, pero el panel dice cuántos son y, al hacer clic, qué hace cada uno. El orden es el de su id, no el de llegada: cuando uno termina o llega otro, los demás pueden cambiar de lugar. Uno que se corta a medias puede seguir ahí hasta que cierres la sesión.

Cada panel muestra el avance de las tareas de la rama (`.scratch/tasks/`), y el pizarrón de la oficina lleva una nota por tarea, hasta 15: verde si está hecha, amarilla si falta. Al hacer clic salen el modelo con su effort, los tokens de contexto en uso, la lista, la rama y el tiempo de trabajo. El modelo y el contexto son los de la última respuesta, sin contar a los agentes. Caben hasta tres sesiones por fila, según el ancho de la ventana.

Abajo van las estadísticas de hoy, 7 o 30 días:

![Estadísticas de 7 días con gráficas por día, hora y proyecto, en modo claro](docs/images/dashboard-stats.png)

Así se ve todo en una pantalla ancha:

![Vista ancha: arriba cuatro sesiones con su oficina, tres por fila, y abajo las estadísticas de 7 días](docs/images/dashboard-wide.png)

El costo es el estimado de Claude Code, que lo guarda, igual que las líneas, al cerrar cada sesión. El tema es Everforest, con un botón arriba a la derecha para cambiar entre claro y oscuro; al inicio sigue al sistema. La ventana de cada oficina muestra el sol en modo claro y la luna en modo oscuro.

Es de solo lectura, no usa dependencias y solo acepta conexiones de tu equipo. Lee archivos internos de Claude Code (`sessions/` y `projects/`), cuyo formato puede cambiar entre versiones.

El servidor sigue corriendo al cerrar Claude Code, y las demás sesiones reutilizan el mismo. Para detenerlo, por ejemplo después de actualizar el repositorio (la siguiente sesión levanta la versión nueva):

```sh
pkill -f 'server.py --no-open'
```

Para levantarlo a mano y abrir el browser, corre `python3 ~/.claude/dashboard/server.py`; acepta otro puerto como argumento si el 4747 está ocupado. Si no quieres que arranque solo, quita su hook de `settings.json`.

## Línea de estado

![Línea de estado: directorio, rama, modelo, esfuerzo, contexto, uso de 5 h y duración, y una segunda línea con el avance de las tareas](docs/images/statusline.png)

- Junto a la rama, `*` indica cambios sin commitear y `(W)` que estás en un worktree.
- Las barras de contexto y de uso de 5 h pasan a amarillo desde 70% y a rojo desde 90%.
- Si la rama tiene tareas de `/kickoff`, una segunda línea muestra el avance con la última hecha, la actual y la siguiente. Salen de `.scratch/tasks/<rama>.md`, con `/` cambiada por `-`.
- Los colores salen del tema de tu terminal, así que pueden variar respecto a la imagen.

Así avanza la línea de tareas:

![Línea de tareas en cuatro momentos: al empezar, a la mitad, en la última tarea y al terminar](docs/images/statusline-tasks.png)

Para quitar la línea de estado o volver a ponerla, corre `~/.claude/install.py`.

## Licencia

[MIT](LICENSE)
