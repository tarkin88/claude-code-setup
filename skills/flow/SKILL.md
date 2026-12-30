---
name: flow
description: Drive a task end to end - kickoff, implementation, finish, PR and, once the user says it was merged, the Jira ticket status (if Jira is configured) and a check of the project docs and memory notes - asking interactively before each phase. Also resumes a task halfway. Use when the user types /flow, asks for the whole flow of a task, says that they pushed the task's branch ("ya hice push"), or says that its PR was merged ("ya se hizo merge").
argument-hint: "[feature|bugfix|hotfix] <descripción> | <TICKET> | merged  (vacío: retoma la rama actual)"
---

# /flow

Lleva una tarea desde el arranque hasta el ticket actualizado tras el merge. Cada fase la hace su skill; aquí solo se decide qué sigue. Responde en español.

## Reglas

- **Entre fases, pregunta siempre con AskUserQuestion**, en una sola llamada con todo lo que haga falta decidir. La opción recomendada va primera con "(Recommended)" y cada opción dice qué va a pasar. Incluye una opción para pausar.
- Las preguntas que los otros skills hacen en texto ("¿corrijo 1, 3?") hazlas también con AskUserQuestion.
- No repitas una pregunta ya respondida ni preguntes lo que git, `gh` o Jira ya responden.
- Nunca hagas commit, push ni merge, ni sugieras comandos o mensajes de commit: son del usuario.
- Si una fase falla, muestra la salida y no pases a la siguiente.
- Si no existe `~/.claude/jira.json`, este equipo no usa Jira: no llames al MCP de Atlassian ni ofrezcas crear, leer o mover tickets de Jira.
- Al pausar, di en una línea en qué fase quedó y que `/flow` la retoma.

## 0. Dónde estamos

- `$ARGUMENTS` trae una descripción → fase 1.
- Trae un ticket → busca su rama (`git branch -a`) y su PR. Si no hay ninguno, fase 1; si los hay, retoma con esa rama.
- El usuario dice que ya hizo push → fase 4, con la comprobación del punto 1.
- El usuario dice que ya hubo merge → fase 5.
- Vacío → retoma la rama actual. Si es `dev`, `main` o la rama por defecto, no apliques la tabla (su PR sería el de un release): pregunta qué tarea arrancar o retomar.

Para retomar, no te fíes de la memoria de la sesión; mira el estado real, desde el worktree de la rama si tiene uno (`git worktree list`; los `prunable` ya no sirven): `git status --short`, commits contra la base, si la rama está en `origin` y `gh pr view <rama> --json number,url,state,mergedAt,baseRefName,headRefOid`.

| Estado | Fase |
|---|---|
| PR `MERGED` y `headRefOid` igual al HEAD de la rama | 5 |
| PR `MERGED`, pero la rama tiene commits posteriores o cambios sin commitear | es trabajo nuevo: trátala como "sin PR" |
| PR `OPEN` | 4, en espera (punto 5) |
| PR `CLOSED` sin merge | dilo y pregunta qué hacer |
| Sin PR, con cambios o commits | pregunta: seguir implementando (2), cierre (3) o PR (4) |
| Sin PR ni cambios | 2 si el plan está en `.scratch/`, en el ticket o en la sesión; si no, 1 |

La rama base es la que se eligió en el kickoff o la del PR; si no se sabe, `main` para `hotfix/*` y `dev` en otro caso (o la rama por defecto si no hay `dev`).

## 1. Arranque

Invoca el skill `kickoff` con `$ARGUMENTS` y sigue sus pasos 1 a 5. Luego pregunta: implementar ahora / ajustar el plan / pausar.

## 2. Implementación

Sigue los pasos 6 y 7 de `kickoff` (TDD, lint, tests y `review`); si se está retomando, lee `~/.claude/skills/kickoff/SKILL.md` y la lista `.scratch/tasks/<rama con / cambiada por ->.md` del checkout principal: corrígela si no coincide con el código y los tests, o créala como en el paso 5 de `kickoff` si falta. Con el reporte a la vista, pregunta qué corregir: todos los confirmados / elegir cuáles / ninguno. Aplica solo lo elegido y corre los tests de los archivos tocados.

## 3. Cierre

Pregunta: `/finish` completo / `/finish --quick` (sin otra revisión) / seguir implementando / pausar. Recomienda `--quick` si `review` ya corrió y desde entonces no hubo cambios o solo correcciones menores; si no, el completo.

Invoca el skill `finish` con lo elegido, usando la rama base de la tarea para calcular el alcance.

## 4. PR

1. Pide el commit y el push al usuario y pregunta: ya hice push / pausar. Compruébalo: `git fetch origin <rama>`, HEAD igual a `origin/<rama>` y sin cambios pendientes en `git status --short`. Si no cuadra, di qué falta y vuelve a preguntar; si solo quedan cambios sin commitear, pregunta si se dejan fuera del PR a propósito.
2. Si la rama ya tiene un PR abierto, actualiza su descripción sin preguntar y pasa al punto 5:
   - Invoca el skill `pr-description` con la base del PR (`baseRefName`) y lee la descripción actual (`gh pr view <número> --json body --jq .body`).
   - Conserva lo que se haya agregado a mano y el skill no genera (capturas, links, checklists, notas). Si el resultado es igual al actual, no lo publiques.
   - Guárdala sin la valla de código en un archivo temporal y corre `gh pr edit <número> --body-file <archivo>`. No toques título, base ni estado de borrador. Di en una línea qué cambió.
3. Invoca el skill `pr-description` con la rama base. Propón un título con la convención de los PR recientes (`gh pr list --state all --limit 5`), con la clave del ticket si la hay.
4. Muestra título, base y descripción, y pregunta: publicar / publicar como borrador / cambiar algo / pausar. Solo con el visto bueno: guarda la descripción (sin la valla de código) en un archivo temporal y corre `gh pr create --base <base> --head <rama> --title <título> --body-file <archivo>`, más `--draft` si es borrador.
5. Muestra el link y termina el turno: "Avísame si haces otro push y actualizo la descripción, o cuando se haga merge y actualizo el ticket" (sin Jira: "…y cierro la tarea"). No vigiles el PR ni programes revisiones.

## 5. Después del merge

1. Localiza el PR: el que indique el usuario (número, link o ticket), el de la sesión o el de la rama actual, salvo que sea `dev`, `main` o la rama por defecto. Si no hay ninguno claro, ofrece los últimos PR propios con merge (`gh pr list --author @me --state merged --limit 5`).
2. Comprueba con `gh pr view` que `state` es `MERGED`. Si no lo es, dilo y no toques el ticket. Sin Jira, salta al punto 6.
3. Ticket ligado: la clave en el nombre de la rama, el título o la descripción del PR, siempre en mayúsculas (`proj-145` → `PROJ-145`; en minúsculas el hook de Atlassian la bloquea). Si no hay ninguno, dilo y salta al punto 6.
4. Lee el estado actual con `getJiraIssue` y las transiciones disponibles con `listJiraIssueTransitions` (se localiza con `discover` y se corre con `executeRead`). Pregunta siempre a qué estado moverlo, aunque ya esté en uno de ellos: `Merge Dev` / `Release` / `Finalizada` / no moverlo. Recomienda `Merge Dev` si la base es `dev` y `Release` si es `main`. Di en la pregunta el estado actual y cuáles no tienen transición disponible, y en los tres primeros que después se borran el worktree y la rama local.
5. Muévelo con `transitionJiraIssue` (si ya está en el estado elegido, no hace falta) y confirma el estado en que quedó. Si la transición exige campos, pregúntalos.
6. Si la tarea tiene spec o tickets en `.scratch/` aún abiertos, pregunta si se marcan `Status: resolved`. Borra sin preguntar la lista de tareas de la rama, `.scratch/tasks/<rama con / cambiada por ->.md` del checkout principal, si existe.
7. **Limpieza.** Solo si el PR está `MERGED`, el ticket quedó confirmado en `Merge Dev`, `Release` o `Finalizada` y la rama tiene worktree. Si falta algo (sin Jira, sin ticket, no se movió o la transición falló), no borres nada y di por qué.
   - Si la sesión está en ese worktree, sal con `ExitWorktree` (`action: "keep"`). Si aun así sigue dentro, no lo borres: pide al usuario abrir `/flow merged` desde el checkout principal.
   - Corre `~/.claude/skills/flow/cleanup.sh <rama> <headRefOid del PR>` desde el checkout principal. Borra el worktree y la rama local; no toca la rama en `origin`.
   - Si se detiene, muestra su salida y no borres nada por otra vía. Solo si el motivo son archivos ignorados por git, enséñalos y pregunta: conservar el worktree / borrarlo con esos archivos (`--discard-ignored`).
8. **Documentación.** Siempre, aunque no haya ticket o limpieza; omítelo solo si el PR no toca más que documentación.
   - Compara `gh pr diff <número>` con la documentación escrita a mano del proyecto, leída de la base ya actualizada (`git fetch origin <base>`, `git show origin/<base>:<archivo>`; la que git ignora, del checkout principal). Para saber cuál es y cuándo se actualiza cada archivo, usa el `CLAUDE.md` y las reglas del proyecto; si no lo dicen, busca en el repo: `README.md`, `CLAUDE.md`, `GLOSSARY.md` y `docs/` (mapas de código como `docs/CODEMAPS/`, arquitectura, API, base de datos, reglas de negocio, flujos).
   - Cuenta solo lo que el PR dejó falso o sin mencionar: módulos, rutas, modelos, tareas, comandos, SQL, suites de tests, variables de entorno, estados, reglas o términos. No reescribas lo demás. Los archivos generados no se editan a mano: si quedaron atrás, se regeneran con su script.
   - Si no falta nada, dilo en una línea con los archivos revisados. Si falta, lista archivo y qué cambiaría, y pregunta: actualizar todo / elegir cuáles / no actualizar.
   - Lo que git ignora se edita en el checkout principal. Lo versionado va en una rama nueva, nunca en la del PR ni en la base: `~/.claude/skills/kickoff/worktree.sh chore/<TICKET>-docs origin/<base>` desde el checkout principal (sin ticket, `chore/<slug>-docs`), `git branch --unset-upstream chore/<TICKET>-docs` y `EnterWorktree`. Comprueba contra el código cada dato que escribas, muestra el diff y sigue en la fase 4 con esa rama y la misma base, después del resumen.
9. **Notas de memoria.** Siempre, si el proyecto tiene memoria de Claude Code; si no, sáltalo. Es la carpeta `memory/` que indica la sesión, no la busques en otro lado.
   - Lee completas las notas que mencionen el ticket, la rama o el PR, y las que el índice `MEMORY.md` relacione con lo que cambió.
   - Compáralas con el código de la base ya actualizada, el PR y el ticket. Cuenta solo lo que quedó falso o ya no sirve: pendientes terminados, "sin commitear", rutas o decisiones reemplazadas. No borres una nota solo por ser vieja.
   - Si todas siguen vigentes, dilo en una línea. Si no, lista nota, qué quedó mal y si propones actualizarla o borrarla, y pregunta: aplicar todo / elegir cuáles / no tocar nada. Al aplicar, actualiza también su línea en `MEMORY.md`.
10. Resume: PR, base, ticket (clave, link y estado anterior → nuevo), limpieza (qué se borró, o por qué no), documentación y notas de memoria (qué se actualizó, o que no hizo falta).
