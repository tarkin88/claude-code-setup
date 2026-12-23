#!/bin/sh
# PostToolUse (Edit|Write): corrige y formatea con ruff el .py modificado.
# Solo actúa si el proyecto configura ruff. Nunca bloquea ni imprime nada.
file=$(jq -r '.tool_input.file_path // empty' 2>/dev/null)
case "$file" in /*.py) ;; *) exit 0 ;; esac
[ -f "$file" ] || exit 0

# Busca .venv/bin/ruff en vez de usar `uv run`, que puede crear o sincronizar el entorno en cada edición.
configured="" ruff="" dir=$(dirname "$file")
while :; do
  if [ -f "$dir/ruff.toml" ] || [ -f "$dir/.ruff.toml" ] || grep -qs '^\[tool\.ruff' "$dir/pyproject.toml"; then
    configured=1
  fi
  [ -z "$ruff" ] && [ -x "$dir/.venv/bin/ruff" ] && ruff="$dir/.venv/bin/ruff"
  [ "$dir" = / ] && break
  dir=$(dirname "$dir")
done
[ -n "$configured" ] || exit 0
[ -n "$ruff" ] || ruff=$(command -v ruff) || exit 0

# F401 no se corrige: borraría un import recién agregado antes de la edición que lo usa.
"$ruff" check --fix --extend-unfixable F401 --force-exclude --quiet "$file" >/dev/null 2>&1
"$ruff" format --force-exclude --quiet "$file" >/dev/null 2>&1
exit 0
