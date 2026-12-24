#!/usr/bin/env python3
"""Instalador interactivo: crea settings.json si falta y configura Jira (con qué board) y la línea de estado."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SETTINGS = ROOT / "settings.json"
EXAMPLE = ROOT / "settings.example.json"
JIRA_CONFIG = ROOT / "jira.json"
JIRA_HOOK = {
    "matcher": "mcp__atlassian__.*",
    "hooks": [{"type": "command", "command": "~/.claude/hooks/atlassian-project-only.py"}],
}
STATUSLINE = {"type": "command", "command": "~/.claude/statusline.sh"}
JIRA_SERVER = "claude mcp add --scope user --transport http atlassian https://mcp.atlassian.com/v2/mcp"
DBHUB_REMINDER = """
Para usar dbhub, en la raíz de cada proyecto:
  1. Crea dbhub.toml con tus conexiones (https://dbhub.ai/config/toml) y agrégalo a .gitignore si lleva credenciales.
  2. Regístralo en Claude Code:
     claude mcp add dbhub -- npx -y @bytebase/dbhub@latest --transport stdio --config dbhub.toml"""


def ask(prompt, pattern, error):
    while True:
        answer = input(prompt).strip().upper()
        if re.fullmatch(pattern, answer):
            return answer
        print(error)


def configure(settings, use_jira):
    hooks = settings.setdefault("hooks", {})
    entries = [e for e in hooks.pop("PreToolUse", []) if e.get("hooks") != JIRA_HOOK["hooks"]]
    if use_jira:
        entries.append(JIRA_HOOK)
    if entries:
        hooks["PreToolUse"] = entries


def configure_statusline(settings):
    current = settings.get("statusLine")
    ours = bool(current) and current.get("command") == STATUSLINE["command"]
    # Enter nunca debe borrar una línea de estado ajena.
    other = bool(current) and not ours
    prompt = "Ya tienes otra línea de estado. ¿Reemplazarla? [s/N]: " if other else "¿Usar la línea de estado? [S/n]: "
    answer = ask(prompt, r"|S|SI|SÍ|Y|YES|N|NO", "Responde s o n, o Enter para la opción en mayúscula.")
    use = answer[0] != "N" if answer else not other
    if use and not ours:
        settings["statusLine"] = STATUSLINE
    elif not use and ours:
        del settings["statusLine"]


def main():
    source = SETTINGS if SETTINGS.exists() else EXAMPLE
    settings = json.loads(source.read_text(encoding="utf-8"))
    use_jira = ask("¿Usarás Jira? [s/n]: ", r"S|SI|SÍ|Y|YES|N|NO", "Responde s o n.")[0] != "N"
    if use_jira:
        project = ask(
            "Board de Jira (la clave que antecede al número del ticket, p. ej. PROJ en PROJ-145): ",
            r"[A-Z][A-Z0-9_]+",
            "Escribe solo la clave: letras, números o _, empezando con letra.",
        )
        board = ask("ID numérico del board (opcional, Enter para omitir): ", r"[0-9]*", "Debe ser un número.")

    configure_statusline(settings)
    configure(settings, use_jira)
    SETTINGS.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if use_jira:
        config = {"project": project, **({"board": board} if board else {})}
        JIRA_CONFIG.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        print(f"Listo: Jira activado para {project}. Conecta el servidor de Atlassian (una sola vez):\n  {JIRA_SERVER}")
        print("Después reinicia Claude Code e inicia sesión en Atlassian con /mcp.")
    else:
        JIRA_CONFIG.unlink(missing_ok=True)
        print("Listo: sin Jira. El hook de Atlassian queda desactivado. Reinicia Claude Code.")
        print("Si conectaste el servidor, quítalo, porque ya no tiene límite:\n  claude mcp remove --scope user atlassian")
    print(DBHUB_REMINDER)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("\nCancelado: no se cambió nada.")
