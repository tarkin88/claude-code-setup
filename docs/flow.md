# `/flow`: from task to merge

**English** · [Español](flow.es.md)

`/flow` is an orchestrator for Claude Code. It takes a development task from the plan to the ticket updated after the merge: it chains the skills for each phase and asks before moving on to the next one. You do the commit, the push and the merge.

```text
/flow feature <description>   # new task (also bugfix or hotfix)
/flow PROJ-145                # starts or resumes a ticket
/flow                         # resumes the current branch
/flow merged                  # the PR has been merged: updates the ticket, deletes the worktree and checks the documentation and memory notes
```

## Skills it uses

| Skill | Phase | What it does |
|-------|-------|--------------|
| `/kickoff` | Start and development | Refines the plan, creates the ticket and the branch, and guides the implementation with TDD. |
| `/review` | Development and wrap-up | Reviews the changes with several agents in parallel. |
| `/explain-query` | Development | Analyzes the execution plan of new or modified queries. |
| `/finish` | Wrap-up | Runs lint, tests, docs and review, and marks the local ticket as resolved. |
| `/pr-description` | PR | Writes the PR description. |

Each one can also be used separately.

## How it works

![How /flow works: five phases with a question in each one, the worktree cleanup after the merge, and how it works out the phase when resuming](images/flow.svg)

<details>
<summary><b><code>/flow</code></b>: the five phases and how it resumes a task</summary>

1. **Start.** `/kickoff` gets the plan, the ticket and the branch ready. You choose whether to implement now, adjust the plan or pause.
2. **Development.** It implements with TDD, runs lint and tests, and runs `/review`. You choose which findings to fix.
3. **Wrap-up.** Full `/finish`, or `--quick` to avoid repeating the review.
4. **PR.** It checks that you have pushed, writes the title and description, and publishes with `gh` once you approve them, as a regular PR or a draft. If you report a push and the PR already exists, it updates the description without asking and keeps whatever you added by hand.
5. **After the merge.** When you report it, it confirms the merge on GitHub and asks which status to move the Jira ticket to: `Merge Dev`, `Release` or `Finalizada`. Only if the ticket ends up in one of them does it delete the worktree and the local branch, and it stops if any work would be lost. It also deletes the branch's task list. Finally, it compares the PR with the project documentation (code maps, architecture, API, etc.); if something is out of date, it asks what to update and prepares it on a separate branch, with its own PR. It also checks the project's memory notes related to the task and asks which ones to update or delete.

Without Jira, the workflow is the same but it doesn't create or move tickets: the plan and the criteria stay in `.scratch/` or in the session.

When resuming, it doesn't rely on the session's memory: it works out the phase from the state of the branch and its PR, and corrects the task list if it doesn't match the code. If a phase fails, it shows the output and stops.

![Why /flow: it suggests the next phase, publishes the PR, updates the ticket, deletes the worktree and checks documentation and memory after the merge, and picks up where it left off](images/why-flow.svg)

</details>

<details>
<summary><b><code>/kickoff</code></b>: plan, ticket, branch and implementation</summary>

![Steps of /kickoff: input, questions, plan, plan review, Jira ticket, branch with or without a worktree, and TDD with wrap-up](images/kickoff.svg)

- **Input:** it asks for the type, the description, the base branch and whether to use a worktree. It also accepts an existing ticket; if it belongs to another Jira project, it warns you that it can only read it.
- **Plan:** it asks you questions until the plan is settled and defines which test checks each acceptance criterion. Then, for medium or large tasks, another agent tries to refute it by reading the code.
- **Ticket:** it searches Jira for similar tickets before creating one, assigned to you and with testable criteria.
- **Branch:** it follows the repo's convention. With a worktree, it links the private files and moves the session there.
- **Implementation:** one criterion at a time, with its failing test before the code. At the end it runs lint, the relevant tests, `/explain-query` if important queries changed, and `/review`.
- **Task list:** one per criterion, plus the wrap-up ones, in `.scratch/tasks/<branch>.md` in the main checkout (with `/` replaced by `-`). They are checked off along the way, and the [status line](../README.md#status-line) shows the last one done, the current one and the next one. If git doesn't ignore the list, it is added to `.git/info/exclude`.

![Task line at four moments: at the start, halfway, on the last task and when finished](images/statusline-tasks.png)

</details>

<details>
<summary><b><code>/review</code></b>: parallel review with verification</summary>

![Steps of /review: five reviews in parallel, verification of the serious findings and a single report](images/review.svg)

- **Five reviews of the same diff:** logic, general security, access control, Django and acceptance criteria. It skips access control and Django if the project doesn't use Django, and criteria if there are none.
- **Verification:** another agent tries to refute the critical and high findings. Medium and low ones are marked `sin verificar` (unverified).
- **Single report:** sorted by severity, with the refuted findings and the reason listed separately.
- **Fixes:** it doesn't modify anything until you choose what to fix; then it runs only the affected tests.

</details>

<details>
<summary><b><code>/finish</code></b>: closing checklist</summary>

![Steps of /finish: lint, full suite, generated docs, review, ticket and summary](images/finish.svg)

- **Lint and tests:** it runs the full suite only once.
- **Generated docs:** it regenerates them only if the API changed.
- **Review:** it runs `/review`, or reuses its report if nothing has changed since. `--quick` skips it.
- **Ticket:** it marks the local ticket as `resolved`, with a note on what changed.
- **Summary:** a table with the result of each step.

If lint, tests or docs fail, it stops and shows the output.

</details>

<details>
<summary><b><code>/pr-description</code></b>: PR description</summary>

It compares the branch with its base on `origin` and writes, in Spanish, a summary, the changes grouped by topic, the files worth reviewing carefully and the deployment notes. It only writes the text; `/flow` publishes the PR once you approve it and updates the description after each push you report.

</details>

[← Back to the README](../README.md)
