---
name: pr-description
description: Write the Spanish markdown description for a feature/bugfix/hotfix PR, from the diff between its base branch and the current branch. Use when the user types /pr-description or asks for the description of a PR.
argument-hint: "[base]  (default: main for hotfix/*, dev otherwise)"
---

# /pr-description

Describe, in Spanish, what the current branch brings into its base. Read-only: never edit files, commit, push or touch the PR.

## 1. Scope

- Base comes from `$ARGUMENTS`; default `main` for `hotfix/*` and `dev` for the rest, or the repo default branch if there is no `dev`. Head is always the current branch (`git branch --show-current`).
- Run `git fetch origin <base>` and compare against `origin/<base>`, so a stale local base doesn't skew the result.
- Collect:
  1. `git log --oneline --no-merges origin/<base>..HEAD` — commits, to recover intent.
  2. `git diff --stat origin/<base>...HEAD` — to plan the reading.
  3. `git diff origin/<base>...HEAD` — skip lockfiles, generated files and snapshots.
- Uncommitted changes are not part of the PR: if `git status --short` shows any, mention it in one line after the output.
- If the diff is empty, say so and stop.

## 2. Analysis

- Describe what changes and why (use the commit messages), grouped by logical change, not file by file.
- Base every statement on the diff; if intent is unclear, say so.
- Flag only what deserves careful review: migrations, business logic, raw SQL, security, permissions, settings or env vars.

## 3. Output

Reply with just the markdown below (plus the one-line note from step 1 when it applies), in Spanish, wrapped in a fenced block that opens with ````markdown and closes with ```` (four backticks, so inner backticks don't close it), so the user copies the raw markdown instead of the rendered text.

```
## Resumen
<1 o 2 líneas: qué hace este PR y por qué>

## Cambios
* **<cambio clave>** — <una línea>

<details><summary>Otros cambios</summary>

* <cambio menor, una línea>
</details>

### Cambios importantes
<details><summary><code>ruta/al/archivo.py</code></summary>

`Clase.metodo` — *motivo por el que hay que revisarlo, una línea*
</details>

### Notas de despliegue
* <migraciones, variables de entorno nuevas, comandos de management>
```

Rules:
- Short text: one line per bullet, no paragraphs. Cut anything a reviewer doesn't need.
- "Cambios": only the key changes, most relevant first, with **bold** for the change and `code` for names. Minor changes (renames, refactors, tests, formatting, docs) go in "Otros cambios"; omit that block if there are none.
- "Cambios importantes": one `<details>` per file, with the path as `<code>` in the `<summary>` (markdown doesn't render inside `<summary>`). Keep the blank line after `<summary>` so the content renders.
- "Cambios importantes" and "Notas de despliegue": omit the section if there is nothing.
