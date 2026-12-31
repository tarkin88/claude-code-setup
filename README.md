# claude-code-setup

**English** · [Español](README.es.md)

My [Claude Code](https://code.claude.com/docs) configuration, versioned so I get the same environment on any machine. The repository is cloned directly into `~/.claude` and includes skills, review subagents, hooks, rules, permissions and plugins.

It is designed for working in Spanish, mostly on Django projects with PostgreSQL: the skills, the rules and the guides in `docs/` are written in Spanish. Claude plans, implements and reviews; **you do the commit, the push and the merge** (the first two are blocked in the permissions).

**Contents:** [What's included](#whats-included) · [Workflow](#workflow-flow) · [Requirements](#requirements) · [Installation](#installation) · [Customization](#customization) · [Structure](#structure) · [Dashboard](#session-dashboard) · [Status line](#status-line)

## What's included

### Skills

| Skill | What it does |
|-------|--------------|
| `/flow` | Takes a task from plan to merge by chaining the next four. |
| `/kickoff` | Refines the plan, creates the ticket and the branch, and guides the implementation with TDD. |
| `/review` | Reviews the changes with several agents in parallel. |
| `/finish` | Runs lint, tests, docs and review before the PR. |
| `/pr-description` | Writes the description of a PR. |
| `/release-description` | Writes the description of a release PR (`dev` → `main`). |
| `/explain-query` | Analyzes the execution plan of a view, a queryset or a SQL query and suggests improvements. |
| `plain-writing` | Keeps reports and tickets from sounding AI-generated. |

### Automation and rules

| Piece | What it does |
|-------|--------------|
| `django-reviewer` subagent | Reviews migrations, ORM usage, complexity and style, without modifying files. |
| `security-auditor` subagent | Looks for IDOR, exposed fields, missing permissions and SQL injection, without modifying files. |
| `scratch-status.sh` hook | When a session starts or after `/clear`, lists the open tickets in `.scratch/`. |
| [Dashboard](#session-dashboard) hook | When a session starts or resumes, leaves a local page running with your sessions and statistics. |
| `atlassian-project-only.py` hook | Lets the Atlassian MCP read any Jira project, but write only to yours. Reads are approved without asking you. |
| `ruff-format.sh` hook | Fixes and formats every `.py` file Claude edits, if the project configures ruff. |
| Pytest, SQL and migration rules | Apply when working with `*.py`, `*.sql` and `**/migrations/*.py` files. |
| [Status line](#status-line) | Shows the directory, git branch, model, effort, context, 5-hour usage, duration and progress of the `/kickoff` tasks (optional). |

### Enabled plugins

| Plugin | What it's used for |
|--------|--------------------|
| `mattpocock-skills` | The planning questions and the TDD in `/kickoff`. |
| `playwright` | Controlling a browser. |
| `context7` | Looking up current documentation for Django and Python libraries. |
| `ponytail` | Keeping code changes to the minimum necessary. |

Jira (optional) uses the Atlassian MCP server.

## Workflow: `/flow`

![Development workflow: start, development, wrap-up and PR, and release, with the command that covers each part (in Spanish)](docs/images/flujo-general.svg)

`/flow` covers phases 1 to 3, asks before moving on to the next one and can resume a half-finished task:

```text
/flow feature <description>   # new task (also bugfix or hotfix)
/flow PROJ-145                # starts or resumes a ticket
/flow                         # resumes the current branch
/flow merged                  # the PR has been merged: updates the ticket, deletes the worktree and checks the documentation and memory notes
```

Each phase is described in detail, with diagrams, in **[docs/flow.md](docs/flow.md)** (in Spanish).

## Requirements

| Tool | What for |
|------|----------|
| `git` (2.31+) and `jq` | Status line (optional), dashboard (`git`) and ruff hook (`jq`). |
| `python3` (3.8+) | Installer, Atlassian hook and dashboard. |
| `gh`, logged in | Publishing and checking PRs from `/flow`. |
| `uv` | `/finish` and the `/kickoff` worktrees, in projects that use it. |
| `ruff` | Formatting hook: uses the one in the project's `.venv` or the global one. Without it, the hook does nothing. |
| Node.js (`npx`) | `playwright` plugin and `dbhub` MCP server. |
| Atlassian account | Only if you use Jira. |

## Installation

### 1. Download the configuration

If `~/.claude` doesn't exist yet:

```sh
git clone https://github.com/tarkin88/claude-code-setup.git ~/.claude
```

If it already exists:

> [!WARNING]
> This overwrites the versioned files, such as `CLAUDE.md`: back them up first. Your `settings.json` is left alone, unless your `~/.claude` is already a repository that versions it; in that case, back it up too.

```sh
cd ~/.claude
git init && git remote add origin https://github.com/tarkin88/claude-code-setup.git
git fetch origin && git checkout -f -t origin/main
```

### 2. Run the installer

```sh
~/.claude/install.py
```

If `settings.json` doesn't exist, it is created from `settings.example.json`. If you already have one, the installer keeps it and only adjusts Jira and the status line: copy whatever you want from the example by hand (permissions, hooks and plugins).

It then asks two questions (in Spanish), and you can run it again to change your answers. The first is whether you will use Jira:

- **With Jira:** it asks for the board key (`PROJ` in `PROJ-145`), the only one Claude will be able to write to. It is saved in `jira.json`, which is not versioned.
- **Without Jira:** it removes the Atlassian hook from `settings.json`. If you had already connected the server, remove it with `claude mcp remove --scope user atlassian`.

The second is whether you want the [status line](#status-line). It is on by default: Enter accepts it and `n` skips it. If you already use another one, Enter keeps yours.

### 3. Open Claude Code

1. The plugins declared in `settings.json` are installed when you open it; if any is missing, use `/plugin`.
2. Log in to GitHub with `gh auth login`.
3. If you use Jira, connect the server with `claude mcp add --scope user --transport http atlassian https://mcp.atlassian.com/v2/mcp`, restart Claude Code and log in to Atlassian from `/mcp`.
4. To use `context7`, log in from `/mcp` as well.
5. In your project's repository, type `/flow feature <description>`.

### 4. Connect dbhub in each project (optional)

`dbhub` is used to query databases. Its plugin is disabled because it uses a single global connection and doesn't read the project's `dbhub.toml`. At the root of each project where you want to use it:

1. Create `dbhub.toml` with your connections ([format](https://dbhub.ai/config/toml)) and add it to `.gitignore` if it contains credentials.
2. Register it:

   ```sh
   claude mcp add dbhub -- npx -y @bytebase/dbhub@latest --transport stdio --config dbhub.toml
   ```

## Customization

- **Global instructions:** `CLAUDE.md` holds my preferences for language, commits and comments. Adjust it to yours.
- **Permissions, model and plugins:** they are in `settings.json`, which is specific to each machine and ignored by git. Private data, such as the `autoMode` context, goes there too.
- **Changes to share:** copy them by hand to `settings.example.json`, without private data.

## Structure

```text
~/.claude
├── CLAUDE.md        # global instructions
├── settings.example.json  # template for permissions, hooks, model and plugins
├── install.py       # creates settings.json and configures Jira and the status line
├── statusline.sh    # status line
├── agents/          # subagents
├── hooks/           # scripts that run on Claude Code events
├── rules/           # rules by file type
├── skills/          # custom skills
├── dashboard/       # server and page for the session dashboard
├── docs/            # guides for /flow, the dashboard and the status line (in Spanish)
└── tests/           # tests for the installer, the hooks, the status line and the dashboard
```

The `.gitignore` is an allowlist: it ignores everything except the above. History, sessions, caches, downloaded plugins, per-project memory, credentials and the skills synced from claude.ai (`skills/synced/`) are left out.

To run the tests:

```sh
cd ~/.claude && python3 -m unittest discover tests
```

## Session dashboard

![Four sessions in panels with their pixel art offices: one is waiting for an answer, another is on your turn, with its details open, and two are working; three have agents helping](docs/images/dashboard-sessions.png)

A local page at `http://127.0.0.1:4747` with your open sessions, what each one needs and your usage statistics. It starts on its own with Claude Code.

The states, the themes and how to stop it are covered in **[docs/dashboard.md](docs/dashboard.md)** (in Spanish).

## Status line

![Status line: directory, branch, model, effort, context, 5-hour usage and duration, and a second line with task progress](docs/images/statusline.png)

What each part means and how to remove it is covered in **[docs/statusline.md](docs/statusline.md)** (in Spanish).

## License

[MIT](LICENSE)
