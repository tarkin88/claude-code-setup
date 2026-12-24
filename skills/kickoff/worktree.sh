#!/usr/bin/env bash
# Usage (from inside any repo): ~/.claude/skills/kickoff/worktree.sh <branch> [base]
# Creates <repo>/.claude/worktrees/<branch with / -> -> from local <base> (default dev),
# links the private (untracked) harness files from the main checkout and runs uv sync if the repo uses uv.
# Prints the worktree path as the last line.
set -euo pipefail
branch=${1:?usage: worktree.sh <branch> [base]}
base=${2:-dev}
main=$(cd "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")" && pwd)
wt="$main/.claude/worktrees/${branch//\//-}"

# A leftover folder without .git would make git act on the main checkout; `worktree add` rejects it.
if [ ! -e "$wt/.git" ]; then
  git -C "$main" worktree prune
  if git -C "$main" show-ref --verify --quiet "refs/heads/$branch"; then
    git -C "$main" worktree add "$wt" "$branch" >&2
  else
    # With a base that exists only in origin, `worktree add -b` checks out the base and ignores the new branch.
    if ! git -C "$main" show-ref --verify --quiet "refs/heads/$base" &&
      git -C "$main" show-ref --verify --quiet "refs/remotes/origin/$base"; then
      git -C "$main" branch "$base" "origin/$base" >&2
    fi
    git -C "$main" worktree add -b "$branch" "$wt" "$base" >&2
  fi
fi

# feature/a-b and feature-a/b map to the same folder.
current=$(git -C "$wt" branch --show-current)
if [ "$current" != "$branch" ]; then
  echo "worktree.sh: $wt is on '${current:-detached HEAD}', not on '$branch'" >&2
  exit 1
fi

# Shared, not copied: edits to specs/tickets/graph land in the main checkout.
for p in GLOSSARY.md dbhub.toml .scratch PRDs \
  docs/agents docs/CODEMAPS docs/architecture.md sql/patches \
  .claude/settings.json .claude/hooks .claude/agents .claude/rules; do
  [ -e "$main/$p" ] && [ ! -e "$wt/$p" ] && mkdir -p "$(dirname "$wt/$p")" && ln -s "$main/$p" "$wt/$p"
done

if [ -f "$wt/uv.lock" ]; then (cd "$wt" && uv sync --quiet >&2); fi
echo "$wt"
