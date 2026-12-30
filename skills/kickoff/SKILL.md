---
name: kickoff
description: Start a new feature, bugfix or hotfix - grill the plan, create the Jira ticket (if Jira is configured) and create the git branch (from dev or main). Use when the user types /kickoff or asks to start a task with ticket + branch.
argument-hint: "[feature|bugfix|hotfix] <descripción de la tarea>"
---

# /kickoff

Arranca una tarea: plan afinado, ticket de Jira y rama de git. Responde en español.

**Sin Jira:** si no existe `~/.claude/jira.json`, este equipo no usa Jira. No llames al MCP de Atlassian, salta el paso 3, nombra la rama sin clave de ticket y omite el ticket en el cierre. Los criterios de aceptación quedan en el plan (paso 5).

## 1. Entrada

De `$ARGUMENTS` toma el **tipo** (`feature`, `bugfix` o `hotfix`) y la **descripción** de lo que hará la tarea.
Si falta alguno, pregúntalo con AskUserQuestion (tipo: opciones Feature / Bugfix / Hotfix; descripción: texto libre vía "Other"). No sigas sin ambos.
Después pregunta siempre con AskUserQuestion la **rama base**: `dev` o `main`, marcando como (Recommended) `main` si el tipo es `hotfix` y `dev` en otro caso; ofrece solo las que existan en `origin` (`git branch -r`). Si solo existe una, úsala sin preguntar.
Pregunta también, en la misma llamada a AskUserQuestion, si la tarea irá en un **worktree**: opciones Sí (worktree aparte, para trabajar varias tareas en paralelo) / No (rama en el checkout actual).

Si `$ARGUMENTS` trae un ticket que ya existe (clave o link de Jira): lee el ticket y deduce de él el tipo, pero **haz igual las preguntas de rama base y worktree**. Salta el paso 3 (no crees otro ticket) y en el paso 4 reutiliza la rama si ya existe: nunca hagas `git checkout` de ella en el checkout actual sin la respuesta de worktree.

Si la clave del ticket no es del `project` de `~/.claude/jira.json`, avísalo antes de seguir: el hook solo deja leerlo, así que no se podrá editar, comentar ni mover, y `/flow` no borrará el worktree ni la rama tras el merge. Pregunta con AskUserQuestion si continuar así o detenerse.

## 2. Plan

Invoca el skill `mattpocock-skills:grilling` sobre la descripción, para cerrar el plan y el contenido del ticket. Lee el código que toque la tarea antes de preguntar lo que el código ya responde.

Cada afirmación del plan sobre el código actual lleva su `archivo:línea`; si no la pudiste comprobar, márcala como supuesto.

Si existe un plan o spec en `.scratch/`, síguelo y actualízalo con lo decidido.

**Tests del plan.** Cierra en el grill, para cada criterio de aceptación, qué test lo comprueba y en qué nivel, usando los que ya tenga el repo (p. ej. API, unitario, SQL, BDD). En `bugfix` y `hotfix`, el primero reproduce el bug. Lo que no se pueda probar con un test (configuración, documentación) lleva el comando o la revisión que lo comprueba.

**Revisión del plan.** Solo para tareas medianas o grandes: tocan varios módulos, o incluyen migraciones, permisos, concurrencia, dinero o datos existentes. En una tarea chica (un cambio localizado sin nada de eso) sáltala y dilo en una línea. Con el grill cerrado y antes del ticket, lanza un agente `general-purpose` nuevo, de solo lectura, con la descripción original y el plan completo. Pídele que intente refutarlo leyendo el código, con `archivo:línea` en cada hallazgo:

- afirmaciones falsas sobre el código;
- llamadores, tests, migraciones o configuración afectados que el plan no menciona;
- casos borde, concurrencia, permisos y datos existentes sin cubrir;
- criterios sin test, o con uno que pasaría aunque el criterio no se cumpla;
- una opción más simple, o algo del repo que ya lo resuelve.

Comprueba tú cada hallazgo en el código. Corrige en el plan los errores de hecho y dime cuáles fueron; lo que cambie una decisión, pregúntamelo. No pases al paso 3 con hallazgos abiertos.

## 3. Ticket de Jira

Antes de crear, busca tickets similares en el proyecto con `searchJiraIssuesUsingJql` (`project = <clave>` con el `project` de `~/.claude/jira.json`, palabras clave del plan en `summary`/`text`, sin cerrar o recientes). Si hay alguno parecido, pregunta con AskUserQuestion, citando clave, título y estado de cada uno: usar ese ticket (sigue como ticket existente: no crees otro y reutiliza o crea su rama) o crear uno nuevo de todos modos.

Con el plan cerrado, crea el ticket con `createJiraIssue` del MCP de Atlassian:

- Proyecto: el `project` de `~/.claude/jira.json`.
- Tipo de issue: Story/Task para `feature`, Bug para `bugfix` y `hotfix` (usa los que existan en el proyecto).
- Asignado a mí: obtén mi `accountId` con `atlassianUserInfo` y pásalo como assignee.
- Redacta título y descripción con el skill `plain-writing`.
- Título corto; descripción con contexto, alcance, criterios de aceptación y fuera de alcance, según lo acordado en el grill.
- Cada criterio de aceptación describe un resultado observable que un test o comando pueda comprobar ("responde 403 si el usuario no tiene el rol X", no "maneja bien los permisos").

Muestra la clave y el link del ticket creado.

## 4. Rama

Nombre: sigue la convención de las ramas existentes del repo; si no hay una clara, `<feature|bugfix|hotfix>/<TICKET-KEY>-<slug-corto-en-inglés>`. Crea la rama desde la base local, sin `git fetch`; si la base no existe en local, crea primero la base local desde `origin/<base>` (`worktree.sh` y `git checkout <base>` ya lo hacen).

**Con worktree:**

1. Desde el repo, corre `~/.claude/skills/kickoff/worktree.sh <rama> <base>`. Crea el worktree en `<repo>/.claude/worktrees/`, reutiliza la rama si ya existe, enlaza los archivos privados, corre `uv sync` si hay `uv.lock` e imprime la ruta en la última línea.
2. Mueve la sesión a ese worktree con `EnterWorktree` (parámetro `path`).

**Sin worktree:**

1. Si hay cambios sin commitear, avisa y pregunta antes de cambiar de rama.
2. `git checkout <base> && git checkout -b <rama>` (si la rama ya existe: `git checkout <rama>`).

No hagas commit ni push.

## 5. Cierre

Resume en pocas líneas: ticket (clave + link), rama creada, ruta del worktree si se usó y el plan acordado, con el test de cada criterio.

Deja escritos los pasos 6 y 7 como tareas del plan, con la rama base: en el spec de `.scratch/` si existe; si no, en la lista de tareas de la sesión o en este resumen. Así no se pierde si la sesión se alarga.

**Lista de tareas visible.** Crea en el checkout principal (no en el worktree) `.scratch/tasks/<rama con / cambiada por ->.md`; la línea de estado la muestra. Si `git check-ignore -q` dice que git no ignora ese archivo, agrega `.scratch/tasks/` a `info/exclude` del directorio git común (`git rev-parse --path-format=absolute --git-common-dir`), sin tocar el `.gitignore` del repo. Si el archivo ya existe, consérvalo y agrega solo lo que falte. Una línea `- [ ] <tarea>` por criterio de aceptación, en el orden de implementación, y al final `Lint and tests`, `explain-query` (solo si aplica) y `Review`. Nombres en inglés, de hasta 28 caracteres; el criterio completo queda en el plan.

## 6. Implementación

Al empezar a implementar, invoca el skill `mattpocock-skills:tdd`. Los tests acordados en el paso 2 ya están confirmados: no vuelvas a preguntarlos, salvo que haga falta uno en otro nivel.

Avanza un criterio a la vez:

1. Escribe el test y córrelo. Debe fallar porque falta el comportamiento, no por un import, un fixture o un error de sintaxis. Si pasa a la primera, no prueba el cambio: corrígelo, o dime que el comportamiento ya existía.
2. Anota el test y el error que dio en rojo, junto a las tareas del plan.
3. Escribe el código mínimo para que pase, marca su tarea `- [x]` en la lista del checkout principal (paso 5) en ese momento y sigue con el próximo criterio.

Nunca debilites ni borres un test para que pase; si el test está mal, dilo. Un refactor sin cambio de comportamiento no necesita test nuevo: los que lo cubren deben pasar antes y después.

## 7. Al terminar la implementación

Cuando los criterios del plan queden completos (marca `- [x]` cada tarea de cierre en la lista del checkout principal al terminarla):

1. Corre el lint del proyecto y los tests relevantes al cambio. Si algo falla, corrígelo antes de seguir; si no puedes, muestra la salida y detente.
2. Muestra la tabla Criterio | Test | Error en rojo. Si un test no se vio fallar, escribe "no se vio en rojo" y el motivo; no reconstruyas el error de memoria.
3. Si el cambio agrega o modifica consultas no triviales (joins, agregados, SQL crudo, listados o filtros sobre tablas que crecen), invoca el skill `explain-query` solo con esas. Si no hay una base local donde correrlas, dilo y sigue.
4. Invoca el skill `review` con `--base <base>`.
5. Muestra ambos reportes y no apliques correcciones sin que las pida.

No des la tarea por terminada sin este paso. No hagas commit ni push.
