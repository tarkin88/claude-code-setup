---
name: finish
description: Close out a ticket or branch in one pass — lint, full test suite, regenerate generated docs if the API changed, code/security review, and mark the ticket resolved. Use only when the user types /finish or through /flow; never proactively.
argument-hint: "[ticket-path] [--quick]"
---

# /finish

Run the end-of-work checklist so the user only has to read the summary.

Arguments (`$ARGUMENTS`):
- a path to a ticket file (e.g. `.scratch/foo/issues/03-bar.md`) — optional.
- `--quick` — skip step 5 (reviews). For intermediate tickets of a larger branch.

## Ground rules

- **Never `git add`, `git commit` or `git push`, and never suggest commit commands or messages** — the user handles commits entirely.
- Read the project's `CLAUDE.md` first. Take the lint, test and generated-docs commands and issue-tracker layout from it. If a step has no command there and you can't infer one from the repo, skip it and say so in the summary — don't invent one.
- Stop at the first failing gate (lint errors the project's linter can't fix, failing tests, docs script failing). Report the failure with its output and do not run later steps.
- Run the full test suite **once** (step 3). Any re-run after a fix targets only the affected tests.

## Steps

### 1. Scope

`<base>` is the task's base branch if `/flow` or `/kickoff` already set it; otherwise `main` for `hotfix/*` and `dev` for the rest, or the repo default branch if there is no `dev`.

```bash
git fetch -q
base=$(git merge-base HEAD origin/<base>)
git diff --name-only "$base"                 # committed + staged + unstaged vs base
git ls-files --others --exclude-standard     # untracked
```

That union is the change set. If it's empty, say so and stop.

### 2. Lint

Run the project's lint/format command. Report files it rewrote.

### 3. Tests

Run the full suite. On failure: list the failing node ids with the short traceback and stop.

### 4. Generated docs

Only if the change set touches the API surface. Use the paths the project's `CLAUDE.md` lists for this; if it lists none, infer them from the repo (routes, views, serializers, models, API tests).

Run the regen script, then `git diff --stat -- docs/`. Report which endpoints' sections changed. Generated files are never hand-edited.

### 5. Reviews (skip with `--quick`)

Invoke the `review` skill with `--base $base` (the merge-base SHA from step 1). It runs every reviewer and verifies the serious findings; don't launch them separately.

If `/review` already ran in this session and nothing changed since, reuse its report instead of running it again.

Show the findings. **Ask before fixing.** If the user approves fixes: apply them, re-run only the tests covering the touched files, and redo step 4 if API files changed.

### 6. Docs

If modules, flows or responsibilities changed and the project keeps code maps, update them.

### 7. Ticket

Resolve the ticket from the argument; otherwise, if the issue tracker has exactly one ticket whose `Status:` is `ready-for-agent` and whose content matches the change set, propose it and confirm. Then:
- set its `Status:` line to `resolved`;
- append under `## Comments` (create the heading if missing) a 2–4 line note: what changed, files, anything deferred.

If no ticket applies, skip.

### 8. Summary

End with a short table, in Spanish:

| Paso | Resultado |
|---|---|
| Lint | ok / N archivos corregidos |
| Tests | N pasaron (tiempo) |
| Docs | regeneradas: secciones… / no hizo falta |
| Criterios | N cumplidos / N en total / no se encontraron |
| Revisión | N hallazgos (confirmados / corregidos / pendientes) / omitida |
| Ticket | `ruta` → resolved / ninguno |
