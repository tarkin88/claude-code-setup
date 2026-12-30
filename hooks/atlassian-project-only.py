#!/usr/bin/env python3
"""PreToolUse: el MCP de Atlassian lee cualquier proyecto de Jira, pero solo escribe en el de jira.json (lo escribe install.py).

Default deny: solo pasan las lecturas de READS (y las de boards) y las escrituras de REQUIRED, con su ticket o proyecto
en ese proyecto. Confluence y demás productos quedan bloqueados.
"""
import json
import re
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "jira.json"
ALWAYS_ALLOWED = {"getAccessibleAtlassianResources", "atlassianUserInfo", "discover"}
EXECUTE = {"executeRead", "executeWrite", "executeDestructive"}
READS = {"searchJiraIssuesUsingJql", "getJiraIssue", "listJiraIssueComments", "listJiraIssueTransitions"}
# Escritura -> campos obligatorios que la atan al proyecto.
REQUIRED = {
    "createJiraIssue": ("projectKey",),
    "createJiraIssueLink": ("inwardIssue", "outwardIssue"),
    "editJiraIssue": ("issueIdOrKey",),
    "transitionJiraIssue": ("issueIdOrKey",),
    "addOrEditJiraIssueComment": ("issueIdOrKey",),
}
ISSUE_FIELDS = {"issueIdOrKey", "inwardIssue", "outwardIssue", "parent", "rankBeforeIssue", "rankAfterIssue"}
PROJECT_FIELDS = {"project", "projectKey", "projectId", "projectIdOrKey", "projectKeyOrId", "projectKeys"}
# Nombres visibles (inglés y español) con que una entrada de `fields` puede apuntar a otro ticket o proyecto.
ISSUE_NAMES = {"parent", "parent link", "epic link", "principal"}
PROJECT_NAMES = {"project", "proyecto"}
ISSUE_KEY = re.compile(r"([A-Z][A-Z0-9_]+)-[0-9]+")


def decide(event):
    tool = event["tool_name"].rsplit("__", 1)[-1]
    if tool in ALWAYS_ALLOWED:
        return None, None
    try:
        project = json.loads(CONFIG.read_text(encoding="utf-8"))["project"]
    except (OSError, ValueError, KeyError):
        return "deny", "Jira no está configurado: el usuario debe correr ~/.claude/install.py."
    tool_input = event["tool_input"]
    operation = tool_input.get("name") if tool in EXECUTE else tool
    args = tool_input.get("inputs") if tool in EXECUTE else tool_input
    if tool in READS or tool == "executeRead" and (operation in READS or "JiraBoard" in str(operation)):
        return "allow", None
    required = REQUIRED.get(operation)
    if not required:
        return "deny", f"Atlassian MCP: la operación {operation} no está permitida (lectura de Jira, y escritura solo en {project})."
    if not isinstance(args, dict) or any(not isinstance(args.get(f), (str, int)) for f in required):
        return "deny", f"Atlassian MCP solo escribe en {project}: {operation} necesita {', '.join(required)}."
    bad = []

    def check(value, ok):
        if isinstance(value, dict):
            value = value.get("key", value.get("id"))
        bad.extend(str(v) for v in (value if isinstance(value, list) else [value]) if not ok(str(v)))

    def own_issue(value):
        match = ISSUE_KEY.fullmatch(value)
        return bool(match) and match[1] == project

    def visit(field, value):
        name = str(field).strip().lower()
        if field in ISSUE_FIELDS or name in ISSUE_NAMES:
            check(value, own_issue)
        elif field in PROJECT_FIELDS or name in PROJECT_NAMES:
            check(value, lambda v: v == project)
        elif name not in {"labels", "etiquetas"}:  # una etiqueta como UTF-8 parece una clave de ticket
            walk(value)

    def walk(node):
        if isinstance(node, dict):
            if "value" in node and "query" in node:  # texto libre: no se sabe qué campo elegirá Jira
                bad.append(f"query: {node['query']}")
            selectors = [node[s] for s in ("name", "id", "key") if s in node] if "value" in node else []
            for selector in selectors:
                if node["value"] is not None:  # null vacía el campo
                    visit(selector, node["value"])
            for k, v in node.items():
                if not (selectors and k == "value"):
                    visit(k, v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
        elif isinstance(node, str) and ISSUE_KEY.fullmatch(node):
            check(node, own_issue)

    walk(tool_input)
    if bad:
        return "deny", f"Atlassian MCP solo escribe en {project}; se intentó usar: {', '.join(bad)}"
    return None, None


def main():
    try:
        result = decide(json.load(sys.stdin))
    except Exception as error:  # un hook que truena no bloquea: Claude Code dejaría pasar la llamada
        result = "deny", f"El filtro de Atlassian falló ({type(error).__name__}); revisa ~/.claude/jira.json."
    decision, reason = result
    if decision is None:
        return
    out = {"hookEventName": "PreToolUse", "permissionDecision": decision}
    if reason:
        out["permissionDecisionReason"] = reason
    print(json.dumps({"hookSpecificOutput": out}))


if __name__ == "__main__":
    main()
