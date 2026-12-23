#!/usr/bin/env python3
"""PreToolUse: el MCP de Atlassian solo puede operar sobre el proyecto de jira.json (lo escribe install.py).

Default deny: toda llamada debe referirse a ese proyecto (issue key, clave de proyecto o ID del board).
Las JQL se reescriben a `project = "<clave>" AND (...)`. Confluence y demás productos quedan bloqueados.
"""
import json
import re
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "jira.json"
ALWAYS_ALLOWED = {"getAccessibleAtlassianResources", "atlassianUserInfo", "discover"}
PROJECT_FIELDS = {"project", "projectKey", "projectId", "projectIdOrKey", "projectKeyOrId", "projectKeys"}
BOARD_FIELDS = {"boardId", "rapidViewId"}
ISSUE_KEY = re.compile(r"^([A-Z][A-Z0-9_]+)-\d+$")
ORDER_BY = re.compile(r"\border\s+by\b", re.I)


def decide(event):
    tool = event["tool_name"].rsplit("__", 1)[-1]
    if tool in ALWAYS_ALLOWED:
        return None, None
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        project = config["project"]
    except (OSError, ValueError, KeyError):
        return "deny", "Jira no está configurado: el usuario debe correr ~/.claude/install.py."
    projects, boards = {project}, {config.get("board")}
    tool_input = event.get("tool_input", {})
    bad, project_refs = [], 0

    def check(value, ok):
        nonlocal project_refs
        if isinstance(value, dict):
            value = value.get("key", value.get("id"))
        for v in value if isinstance(value, list) else [value]:
            if str(v) in ok:
                project_refs += 1
            else:
                bad.append(str(v))

    def walk(node):
        nonlocal project_refs
        if isinstance(node, dict):
            for k, v in node.items():
                if k in PROJECT_FIELDS:
                    check(v, projects)
                elif k in BOARD_FIELDS:
                    check(v, boards)
                elif k.lower() == "jql" and isinstance(v, str):
                    project_refs += 1  # se fuerza al proyecto abajo
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
        elif isinstance(node, str) and (m := ISSUE_KEY.match(node)):
            check(m.group(1), projects)

    walk(tool_input)
    if bad:
        return "deny", f"Atlassian MCP restringido a {project}; se intentó usar: {', '.join(bad)}"
    if not project_refs:
        return "deny", f"Atlassian MCP restringido a {project}: la llamada debe referir a {project} ({project}-n, proyecto {project} o su board)."

    def scope_jql(node):
        if isinstance(node, dict):
            return {k: (scoped(v) if k.lower() == "jql" and isinstance(v, str) else scope_jql(v)) for k, v in node.items()}
        if isinstance(node, list):
            return [scope_jql(v) for v in node]
        return node

    def scoped(jql):
        where, *order = ORDER_BY.split(jql, 1)
        where = f'project = "{project}" AND ({where.strip()})' if where.strip() else f'project = "{project}"'
        return f"{where} ORDER BY{order[0]}" if order else where

    updated = scope_jql(tool_input)
    if updated == tool_input:
        return None, None
    # updatedInput exige allow/ask; solo auto-aprobar lecturas para no saltar el prompt en escrituras.
    return ("allow" if tool in {"searchJiraIssuesUsingJql", "executeRead"} else "ask"), None, updated


def main():
    result = decide(json.load(sys.stdin))
    decision, reason = result[0], result[1]
    if decision is None:
        return
    out = {"hookEventName": "PreToolUse", "permissionDecision": decision}
    if reason:
        out["permissionDecisionReason"] = reason
    if len(result) > 2:
        out["updatedInput"] = result[2]
    print(json.dumps({"hookSpecificOutput": out}))


if __name__ == "__main__":
    main()
