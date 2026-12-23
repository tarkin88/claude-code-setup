#!/bin/sh
# Two-line Claude Code status line: bracketed headers on top, centered values below.
# Columns: context . model . effort . usage 5h (time to reset) . git (branch, "*" = worktree; green = clean, yellow = changes)
#
# Install on a clean setup:
#   1. Install jq and git (macOS: brew install jq git).
#   2. Copy this file to ~/.claude/statusline.sh
#   3. chmod +x ~/.claude/statusline.sh
#   4. Add to ~/.claude/settings.json:
#        "statusLine": { "type": "command", "command": "~/.claude/statusline.sh" }
#   5. Restart Claude Code.
input=$(cat)
get() { echo "$input" | jq -r "$1 // empty"; }
dir=$(get '.workspace.current_dir // .cwd')
model=$(get '.model.display_name' | tr '[:upper:]' '[:lower:]')
effort=$(get '.effort.level')
ctx=$(get '.context_window.used_percentage')
size=$(echo "$input" | jq -r '.context_window.context_window_size // 200000')
five=$(get '.rate_limits.five_hour.used_percentage')
reset=$(get '.rate_limits.five_hour.resets_at')
branch=$(git -C "$dir" branch --show-current 2>/dev/null)
# "*" = linked worktree: its git dir differs from the shared one.
[ -n "$branch" ] && [ "$(git -C "$dir" rev-parse --path-format=absolute --git-dir)" != "$(git -C "$dir" rev-parse --path-format=absolute --git-common-dir)" ] && branch="$branch*"
# Branch color: yellow (33) with uncommitted changes, untracked files included; green (32) when clean.
[ -n "$(git -C "$dir" status --porcelain 2>/dev/null | head -1)" ] && git_color=33 || git_color=32

head=""; out=""
# Center $2 within $1 columns.
center() { l=$(( ($1 - ${#2}) / 2 )); printf "%${l}s%-$(($1 - l))s" "" "$2"; }
# Add a column: $1 = header, $2 = value, both centered to the same width so separators line up.
add() {
  h="[ $1 ]"; v="$2"; w=${#h}; [ ${#v} -gt "$w" ] && w=${#v}
  head="${head:+$head . }$(center "$w" "$h")"; out="${out:+$out . }$(center "$w" "$v")"
}
if [ -n "$ctx" ]; then
  used=$(awk -v p="$ctx" -v s="$size" 'BEGIN { printf "%d", p * s / 100000 }')
  add context "${used}k"
fi
[ -n "$model" ] && add model "$model"
[ -n "$effort" ] && add effort "$effort"
if [ -n "$five" ]; then
  usage="$(printf '%.0f' "$five")%"
  # resets_at is assumed to be epoch seconds; any other format is ignored. Shows time left until reset.
  case "${reset%.*}" in ''|*[!0-9]*) reset="" ;; esac
  [ -n "$reset" ] && left=$(( ${reset%.*} - $(date +%s) )) && [ "$left" -gt 0 ] &&
    usage="$usage - $((left / 3600))h$(printf '%02d' $((left % 3600 / 60)))m"
  add "usage 5h" "$usage"
fi
# Git goes last: its length varies the most.
if [ -n "$branch" ]; then
  add git "$branch"
  # Wrap the branch's last occurrence (git is the last column) in its color, then back to cyan; after centering so widths hold.
  out="${out%"$branch"*}$(printf '\033[22;%sm' "$git_color")$branch$(printf '\033[22;36m')${out##*"$branch"}"
fi
# The renderer trims leading whitespace (NBSP included), so leading spaces become U+2800 (blank Braille, not whitespace).
blank=$(printf '\342\240\200')
# Colors: SGR 22 cancels the renderer's dim; 16-color ANSI codes follow the terminal theme's palette.
# Headers = bright white (97; default fg 39 came out gray), values = cyan (36). Applied after centering so widths stay correct.
printf '%s' "$(printf '%s\n%s\n' "$head" "$out" | awk -v n="$blank" -v h="$(printf '\033[22;97m')" -v v="$(printf '\033[22;36m')" -v r="$(printf '\033[0m')" '{ match($0, /^ */); p = substr($0, 1, RLENGTH); gsub(/ /, n, p); print (NR == 1 ? h : v) p substr($0, RLENGTH + 1) r }')"
