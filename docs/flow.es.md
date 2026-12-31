# `/flow`: de la tarea al merge

[English](flow.md) · **Español**

`/flow` es un orquestador para Claude Code. Lleva una tarea de desarrollo desde el plan hasta el ticket actualizado tras el merge: encadena los skills de cada fase y pregunta antes de pasar a la siguiente. El commit, el push y el merge los haces tú.

```text
/flow feature <descripción>   # tarea nueva (también bugfix o hotfix)
/flow PROJ-145                # arranca o retoma un ticket
/flow                         # retoma la rama actual
/flow merged                  # el PR ya tiene merge: actualiza el ticket, borra el worktree y revisa la documentación y las notas de memoria
```

## Skills que usa

| Skill | Fase | Qué hace |
|-------|------|----------|
| `/kickoff` | Arranque y desarrollo | Afina el plan, crea el ticket y la rama, y guía la implementación con TDD. |
| `/review` | Desarrollo y cierre | Revisa los cambios con varios agentes en paralelo. |
| `/explain-query` | Desarrollo | Analiza el plan de ejecución de las consultas nuevas o modificadas. |
| `/finish` | Cierre | Corre lint, tests, docs y revisión, y marca el ticket local como resuelto. |
| `/pr-description` | PR | Redacta la descripción del PR. |

Cada uno también se puede usar por separado.

## Cómo funciona

![Cómo funciona /flow: cinco fases con una pregunta en cada una, la limpieza del worktree tras el merge, y cómo deduce la fase al retomar](images/flow.es.svg)

<details>
<summary><b><code>/flow</code></b>: las cinco fases y cómo retoma una tarea</summary>

1. **Arranque.** `/kickoff` deja listos el plan, el ticket y la rama. Eliges si implementar ya, ajustar el plan o pausar.
2. **Desarrollo.** Implementa con TDD, corre lint y tests, y pasa `/review`. Eliges qué hallazgos corregir.
3. **Cierre.** `/finish` completo, o `--quick` para no repetir la revisión.
4. **PR.** Comprueba que hiciste push, redacta título y descripción, y publica con `gh` cuando los apruebas, como PR normal o borrador. Si avisas de un push y el PR ya existe, actualiza su descripción sin preguntar y conserva lo que agregaste a mano.
5. **Tras el merge.** Cuando avisas, confirma el merge en GitHub y te pregunta a qué estado mover el ticket de Jira: `Merge Dev`, `Release` o `Finalizada`. Solo si queda en uno de ellos borra el worktree y la rama local, y se detiene si hay trabajo que se perdería. También borra la lista de tareas de la rama. Al final compara el PR con la documentación del proyecto (mapas de código, arquitectura, API, etc.); si algo quedó atrás, te pregunta qué actualizar y lo prepara en una rama aparte, con su propio PR. También revisa las notas de memoria del proyecto ligadas a la tarea y te pregunta cuáles actualizar o borrar.

Sin Jira, el flujo es el mismo pero no crea ni mueve tickets: el plan y los criterios quedan en `.scratch/` o en la sesión.

Al retomar no depende de la memoria de la sesión: deduce la fase del estado de la rama y su PR, y corrige la lista de tareas si no coincide con el código. Si una fase falla, muestra la salida y se detiene.

![Por qué /flow: propone la siguiente fase, publica el PR, actualiza el ticket, borra el worktree y revisa documentación y memoria tras el merge, y retoma donde iba](images/why-flow.es.svg)

</details>

<details>
<summary><b><code>/kickoff</code></b>: plan, ticket, rama e implementación</summary>

![Pasos de /kickoff: entrada, preguntas, plan, revisión del plan, ticket en Jira, rama con o sin worktree, y TDD con cierre](images/kickoff.es.svg)

- **Entrada:** pide tipo, descripción, rama base y si usas worktree. También acepta un ticket existente; si es de otro proyecto de Jira, avisa que solo podrá leerlo.
- **Plan:** te hace preguntas hasta cerrarlo y define qué test comprueba cada criterio de aceptación. Después, en tareas medianas o grandes, otro agente intenta refutarlo leyendo el código.
- **Ticket:** busca similares en Jira antes de crear uno, asignado a ti y con criterios comprobables.
- **Rama:** sigue la convención del repo. Con worktree, enlaza los archivos privados y mueve ahí la sesión.
- **Implementación:** un criterio a la vez, con su test en rojo antes del código. Al terminar corre lint, los tests relevantes, `/explain-query` si cambiaron consultas importantes, y `/review`.
- **Lista de tareas:** una por criterio, más las de cierre, en `.scratch/tasks/<rama>.md` del checkout principal (con `/` cambiada por `-`). Se marcan al avanzar y la [línea de estado](../README.es.md#línea-de-estado) muestra la última hecha, la actual y la siguiente. Si git no ignora la lista, la agrega a `.git/info/exclude`.

![Línea de tareas en cuatro momentos: al empezar, a la mitad, en la última tarea y al terminar](images/statusline-tasks.es.png)

</details>

<details>
<summary><b><code>/review</code></b>: revisión en paralelo con verificación</summary>

![Pasos de /review: cinco revisiones en paralelo, verificación de los hallazgos graves y un reporte único](images/review.es.svg)

- **Cinco revisiones sobre el mismo diff:** lógica, seguridad general, control de acceso, Django y criterios de aceptación. Omite control de acceso y Django si el proyecto no lo usa, y criterios si no hay ninguno.
- **Verificación:** otro agente intenta refutar los hallazgos críticos y altos. Los medios y bajos se marcan como `sin verificar`.
- **Reporte único:** ordenado por severidad, con los hallazgos refutados y su motivo aparte.
- **Correcciones:** no modifica nada hasta que eliges qué corregir; luego corre solo los tests afectados.

</details>

<details>
<summary><b><code>/finish</code></b>: lista de cierre</summary>

![Pasos de /finish: lint, suite completa, docs generadas, revisión, ticket y resumen](images/finish.es.svg)

- **Lint y tests:** corre la suite completa una sola vez.
- **Docs generadas:** solo las regenera si cambió la API.
- **Revisión:** pasa `/review`, o reutiliza su reporte si nada cambió desde entonces. Con `--quick` se omite.
- **Ticket:** marca como `resolved` el ticket local, con una nota de lo que cambió.
- **Resumen:** una tabla con el resultado de cada paso.

Si falla el lint, los tests o las docs, se detiene y muestra la salida.

</details>

<details>
<summary><b><code>/pr-description</code></b>: descripción del PR</summary>

Compara la rama con su base en `origin` y redacta en español un resumen, los cambios agrupados por tema, los archivos que conviene revisar con cuidado y las notas de despliegue. Solo escribe el texto; `/flow` publica el PR cuando lo apruebas y actualiza la descripción tras cada push que avises.

</details>

[← Volver al README](../README.es.md)
