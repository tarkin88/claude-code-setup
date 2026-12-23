---
name: release-description
description: Write the Spanish markdown description for a release PR of a Django project, from the diff between main and dev. Use when the user types /release-description or asks for the description of a release PR (dev → main).
argument-hint: "[base] [head]  (default: main dev)"
---

# /release-description

Describe, in Spanish, everything a release PR (`dev` → `main`) brings in. Read-only: never edit files, commit, push or touch the PR.

## 1. Scope

- Base and head come from `$ARGUMENTS`; default `main` and `dev`.
- Run `git fetch origin <base> <head>` and compare the remote refs, so stale local branches don't skew the result.
- The release is `origin/<base>...origin/<head>` (three dots: only what head has that base lacks).
- Collect, in this order:
  1. `git log --oneline --no-merges origin/<base>..origin/<head>` — commits, to recover intent.
  2. `git log --merges --format='%s' origin/<base>..origin/<head>` — the PRs merged into head, for the "PRs incluidos" section.
  3. `git diff --stat origin/<base>...origin/<head>` — to plan the reading.
  4. `git diff origin/<base>...origin/<head> -- <files>` — read in batches by area. Skip lockfiles, generated files and snapshots; just mention them if relevant.
- If the diff is empty, say so and stop.

## 2. Analysis

You are a code reviewer of a system built with Django.

- Group files by **logical change**, not by file: a model, its migration, its serializer and its tests are one change.
- Describe what changes and why (use the commit messages), not line by line.
- Base every statement on the diff. Do not guess intent the code and commits don't show; if something is unclear, say it is unclear.
- Flag for careful review only what deserves it: business logic, migrations (especially data migrations, column drops, non-null columns without default, indexes on large tables), raw SQL, security, permissions, money/amount calculations, changes to settings or env vars, and anything irreversible on deploy.

## 3. Output

Reply with just the markdown below, in Spanish, wrapped in a fenced block that opens with ````markdown and closes with ```` (four backticks, so inner backticks don't close it), so the user copies the raw markdown instead of the rendered text.

```
## Resumen
<2 a 4 líneas: qué trae este release en conjunto>

## PRs incluidos
* <título del PR o rama mergeada>

## Cambios
* **<cambio clave>** — <qué y por qué, hasta 2 o 3 líneas>

<details><summary>Otros cambios</summary>

* <cambio menor, una línea>
</details>

### Cambios importantes
<details><summary><code>ruta/al/archivo.py</code></summary>

`Clase.metodo` — *motivo por el que hay que revisarlo y su impacto, hasta 2 o 3 líneas*
</details>

### Notas de despliegue
* <migraciones a correr, variables de entorno nuevas, comandos de management, orden de despliegue>
```

Rules:
- Moderately concise: more detail than a feature PR description (up to 2 or 3 lines per key change, with what and why), but no long paragraphs.
- Highlight the important points: **bold** for key behavior changes and risks, `code` for files, classes, functions, fields, commands and env vars, *italics* for the reason or impact.
- "Cambios": key changes grouped by logical change, most relevant first. Minor changes (renames, refactors, tests, formatting, docs) go in "Otros cambios"; omit that block if there are none.
- "Cambios importantes": one `<details>` per file, with the path as `<code>` in the `<summary>` (markdown doesn't render inside `<summary>`). Keep the blank line after `<summary>` so the content renders. If there is nothing, write `*Sin cambios que requieran revisión especial.*`
- "PRs incluidos": omit the section if there are no merge commits; if there are many (more than ~8), put them inside a `<details><summary>PRs incluidos (N)</summary>` block.
- "Notas de despliegue": omit the section if there is nothing to do beyond a normal deploy.
