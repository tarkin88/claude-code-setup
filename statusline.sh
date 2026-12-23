#!/bin/sh
# One-line Claude Code status line:
#   [dir]:branch · model / effort · ctx ━━━━━───── 47.2% · 5h ━━━─────── 32% · 8m 47s
#   After the branch: "*" = uncommitted changes (untracked included), "(W)" = linked worktree
#   Meters turn yellow from 70% and red from 90%
#
# Install on a clean setup:
#   1. Install jq and git (macOS: brew install jq git).
#   2. Copy this file to ~/.claude/statusline.sh
#   3. chmod +x ~/.claude/statusline.sh
#   4. Add to ~/.claude/settings.json:
#        "statusLine": { "type": "command", "command": "~/.claude/statusline.sh" }
#   5. Restart Claude Code.
input=$(cat)
get() { printf '%s' "$input" | jq -r "$1 // empty"; }
dir=$(get '.workspace.current_dir // .cwd')
model=$(get '.model.display_name')
effort=$(get '.effort.level')
ctx=$(get '.context_window.used_percentage')
five=$(get '.rate_limits.five_hour.used_percentage')
ms=$(get '.cost.total_duration_ms')
branch=$(git -C "$dir" branch --show-current 2>/dev/null)
# --no-optional-locks: a background status must not block the user's own git commands.
[ -n "$branch" ] && [ -n "$(git --no-optional-locks -C "$dir" status --porcelain 2>/dev/null | head -1)" ] && branch="$branch *"
# Linked worktree: its git dir differs from the shared one.
[ -n "$branch" ] && [ "$(git -C "$dir" rev-parse --path-format=absolute --git-dir)" != "$(git -C "$dir" rev-parse --path-format=absolute --git-common-dir)" ] && branch="$branch (W)"

# 16-color ANSI codes follow the terminal theme's palette; SGR 22 cancels the renderer's dim.
# The palette has no orange: bright red (91) is the closest slot.
purple=35 yellow=33 orange='1;91' blue=34 green=32 red=31 gray=90
paint() { printf '\033[22;%sm%s\033[0m' "$1" "$2"; }
sep=" $(paint $gray ·) "

# meter <color> <label> <percentage>
meter() {
  color=$1
  [ "${3%.*}" -ge 70 ] && color=$yellow
  [ "${3%.*}" -ge 90 ] && color=$red
  paint "$color" "$(LC_ALL=C awk -v l="$2" -v p="$3" 'BEGIN {
    n = int(p / 10 + 0.5)
    for (i = 1; i <= 10; i++) bar = bar (i <= n ? "━" : "─")
    v = sprintf("%.1f", p); sub(/\.0$/, "", v)
    printf "%s %s %s%%", l, bar, v
  }')"
}

line=$(paint $purple "[$(basename "$dir")]")
add() { line="$line$sep$1"; }
[ -n "$branch" ] && line="$line:$(paint $yellow "$branch")"
[ -n "$model" ] && add "$(paint "$orange" "$model")"
[ -n "$effort" ] && line="$line $(paint $gray "/ $effort")"
[ -n "$ctx" ] && add "$(meter $blue ctx "$ctx")"
[ -n "$five" ] && add "$(meter $green 5h "$five")"
if [ -n "$ms" ]; then
  s=$(( ${ms%.*} / 1000 )) time=""
  [ "$s" -ge 3600 ] && time="$((s / 3600))h "
  [ "$s" -ge 60 ] && time="$time$((s % 3600 / 60))m "
  add "$(paint $gray "$time$((s % 60))s")"
fi
printf '%s\n' "$line"
