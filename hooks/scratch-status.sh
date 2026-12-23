#!/bin/sh
# SessionStart: resume de specs y tickets en .scratch/ agrupados por Status.
# Su salida se agrega al contexto de la sesión. Sin .scratch/ o sin tickets abiertos no imprime nada.
dir="${CLAUDE_PROJECT_DIR:-$PWD}"
[ -d "$dir/.scratch" ] || exit 0

cd "$dir" || exit 0
for f in .scratch/*/spec.md .scratch/*/issues/*.md; do
  [ -f "$f" ] || continue
  status=$(sed -n 's/^Status:[[:space:]]*//p' "$f" | head -1)
  case "$status" in resolved|done|wontfix|"") continue ;; esac
  title=$(sed -n 's/^#[[:space:]]*//p' "$f" | head -1)
  printf '%s\t%s\t%s\n' "$status" "$f" "$title"
done | sort | awk -F'\t' '
  NR == 1 { print "Tickets abiertos en .scratch/ (por Status):" }
  $1 != prev { print "\n" $1 ":"; prev = $1 }
  { print "- " $2 " — " $3 }'
