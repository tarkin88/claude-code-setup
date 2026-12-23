#!/usr/bin/env bash
# Usage (from outside the worktree): ~/.claude/skills/flow/cleanup.sh <branch> <merged head sha> [--discard-ignored]
# Removes the worktree and the local branch of a merged PR. Stops, deleting nothing, if any work would be lost.
set -euo pipefail
branch=${1:?usage: cleanup.sh <branch> <sha> [--discard-ignored]}
sha=${2:?usage: cleanup.sh <branch> <sha> [--discard-ignored]}
discard=${3:-}
die() { echo "cleanup.sh: $*" >&2; exit 1; }

main=$(cd "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")" && pwd -P)
wt=$(git -C "$main" worktree list --porcelain | awk -v b="branch refs/heads/$branch" '/^worktree /{p=substr($0,10)} $0==b{print p}')
[ -n "$wt" ] || die "'$branch' has no worktree"
[ "$wt" != "$main" ] || die "'$branch' is checked out in the main checkout"
case "$(pwd -P)/" in "$wt"/*) die "run it from outside $wt" ;; esac
[ "$(git -C "$main" rev-parse "refs/heads/$branch")" = "$sha" ] || die "'$branch' is not at the merged commit $sha"

if [ -e "$wt" ]; then
  # Without .git, git would inspect the main checkout instead.
  [ -e "$wt/.git" ] || die "$wt has no .git: check it by hand"
  changes=$(git -C "$wt" status --porcelain --untracked-files=no)
  [ -z "$changes" ] || die "uncommitted changes in $wt:"$'\n'"$changes"

  # git removes ignored files silently. Links and files identical to the main checkout's are safe.
  lost() {
    git -C "$wt" ls-files -z --others "$@" --exclude-standard | while IFS= read -r -d '' f; do
      case "/$f" in */.venv/* | */node_modules/* | */__pycache__/* | */.*_cache/* | */.DS_Store) continue ;; esac
      [ -L "$wt/$f" ] || cmp -s "$wt/$f" "$main/$f" || echo "$f"
    done
  }
  files=$(lost)
  [ -z "$files" ] || die "untracked files in $wt:"$'\n'"$files"
  files=$(lost --ignored)
  [ -z "$files" ] || [ "$discard" = --discard-ignored ] || die "ignored files only in $wt:"$'\n'"$files"
  git -C "$main" worktree remove --force "$wt"
else
  git -C "$main" worktree prune
fi
git -C "$main" branch -D "$branch"
