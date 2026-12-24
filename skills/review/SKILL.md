---
name: review
description: Multi-agent review of the current changes (or a given branch/range) - logic bugs, Django/ORM, security, access control and acceptance criteria in parallel, then an independent agent tries to refute the serious findings. One merged report. Read-only. Use when the user types /review, asks to run the security review and the django reviewer together, or through /kickoff and /finish.
argument-hint: "[branch | range | --base <ref>]"
---

# /review

Independent reviews over the same diff, run at the same time, their serious findings checked by another agent, one combined report.

## Ground rules

- **Read-only.** No reviewer modifies files; say so in every agent prompt. Fixes are applied only after the user picks which ones.
- All reviews must look at the same change set. Decide it once in step 1 and pass it to all.
- A reviewer that fails or is skipped is reported as such, never as "no findings".

## 1. Scope

- `--base <ref>` → everything since the branch left `<ref>`, committed or not: `git diff $(git merge-base HEAD <ref>)` plus untracked files.
- `$ARGUMENTS` is a branch → diff `<base>...<branch>` (base = `main` for `hotfix/*`, `dev` otherwise; the repo default branch if there is no `dev`).
- `$ARGUMENTS` is a range or commit → use it as is.
- Empty → staged changes; if none, unstaged changes plus untracked files.

`git diff` does not show untracked files: list them with `git ls-files --others --exclude-standard`, leave out symlinks (worktree harness links), and pass the paths to every reviewer to read in full.

If the change set is empty, say so and stop. State which diff was reviewed.

**Acceptance criteria:** take them from the first source that exists: the plan or ticket in this conversation, the matching spec or ticket in `.scratch/`, the Jira ticket whose key is in the branch name (only if `~/.claude/jira.json` exists). If there are none, skip the criteria reviewer and say so.

## 2. Reviews in parallel (same message)

- `code-review` skill at `medium`: logic bugs.
- `security-review` skill: general security. It preloads its own diff against `origin/HEAD`, without uncommitted or untracked files: pass it the step 1 diff command and the untracked paths as arguments, and tell it to review that change set instead.
- `django-reviewer` agent (`subagent_type: django-reviewer`): migrations, ORM, complexity, style. If the project is not Django, skip it and say so.
- `security-auditor` agent (`subagent_type: security-auditor`): IDOR and tenant scoping, serializer exposure, permissions, SQL injection. Same rule: skip it if the project is not Django, and say so.
- Criteria reviewer (`subagent_type: general-purpose`, `model: sonnet`): give it the criteria verbatim, the diff command and the untracked paths, not your opinion of the implementation. For each criterion it returns **met / partial / missing / not verifiable**, the code that implements it (`file:line`) and the test that would fail if it broke, after running that test. A criterion without such a test is a finding. It also reports behavior in the diff that no criterion asked for.

Tests run locally only; if they need a shared, staging or production database, don't run them and report it.

## 3. Verify the serious findings

Merge the findings and drop duplicates (keep the more specific one). Put them all on one scale (critical / high / medium / low) by impact; `code-review` uses its own, where `important` means at least high. If any is critical or high, launch one fresh `general-purpose` agent with those findings and the change set. Its job is to **refute** each one by reading the real code path and its callers, or by running an existing test. It returns, with evidence (`file:line` or command output):

- **confirmed**: the failure can happen as described.
- **refuted**: why it cannot.
- **unverifiable**: what information is missing (table size, production data…).

Medium and low findings are not verified; mark them `sin verificar`.

## 4. Report

Write the report in Spanish, cell values included (cumple / parcial / falta / no verificable; confirmado / no verificable / sin verificar; crítica / alta / media / baja).

Criteria first, if there were any:

| Criterio | Estado | Código | Test |
|---|---|---|---|

Then the findings, sorted by severity, without the refuted ones:

| # | Severidad | Origen | Verificación | Archivo:línea | Hallazgo | Corrección sugerida |
|---|---|---|---|---|---|---|

Origen is `lógica`, `seguridad` (`security-review`), `acceso` (`security-auditor`), `django` and/or `criterios`. Below the table, list each refuted finding in one line with its reason, so the user can disagree.

End by asking which ones to fix (e.g. "¿corrijo 1, 3?"). After fixing, run only the tests covering the touched files.
