#!/usr/bin/env python3
"""PreToolUse: el MCP de Atlassian solo puede operar sobre el proyecto de jira.json (lo escribe install.py).

Default deny: solo pasan las operaciones de REQUIRED (y las lecturas del board), con su ticket o proyecto en ese proyecto.
Las JQL se reescriben a `project = "<clave>" AND (...)`. Confluence y demás productos quedan bloqueados.
"""
import json
import re
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "jira.json"
ALWAYS_ALLOWED = {"getAccessibleAtlassianResources", "atlassianUserInfo", "discover"}
EXECUTE = {"executeRead", "executeWrite", "executeDestructive"}
SEARCH = "searchJiraIssuesUsingJql"
# Operación -> campos obligatorios que la atan al proyecto.
REQUIRED = {
    SEARCH: ("jql",),
    "createJiraIssue": ("projectKey",),
    "createJiraIssueLink": ("inwardIssue", "outwardIssue"),
    "getJiraIssue": ("issueIdOrKey",),
    "editJiraIssue": ("issueIdOrKey",),
    "transitionJiraIssue": ("issueIdOrKey",),
    "addOrEditJiraIssueComment": ("issueIdOrKey",),
    "listJiraIssueComments": ("issueIdOrKey",),
    "listJiraIssueTransitions": ("issueIdOrKey",),
}
ISSUE_FIELDS = {"issueIdOrKey", "inwardIssue", "outwardIssue", "parent", "rankBeforeIssue", "rankAfterIssue"}
PROJECT_FIELDS = {"project", "projectKey", "projectId", "projectIdOrKey", "projectKeyOrId", "projectKeys"}
BOARD_FIELDS = {"boardId", "rapidViewId"}
ISSUE_KEY = re.compile(r"([A-Z][A-Z0-9_]+)-[0-9]+")
ORDER_BY = re.compile(r"\border\s+by\b", re.I)
QUOTED = re.compile(r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""", re.S)


def scope_jql(jql, project):
    """Devuelve la JQL limitada al proyecto, o None si podría salirse del paréntesis que la encierra."""
    masked = QUOTED.sub(lambda m: "~" * len(m[0]), jql)
    if re.search(r"""["'\\]""", masked):
        return None
    order = ORDER_BY.search(masked)
    end = order.start() if order else len(jql)
    depth = 0
    for char in masked[:end]:
        depth += (char == "(") - (char == ")")
        if depth < 0:
            return None
    if depth:
        return None
    where = jql[:end].strip()
    scoped = f'project = "{project}" AND ({where})' if where else f'project = "{project}"'
    return f"{scoped} {jql[end:]}" if order else scoped


def decide(event):
    tool = event["tool_name"].rsplit("__", 1)[-1]
    if tool in ALWAYS_ALLOWED:
        return None, None
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        project = config["project"]
    except (OSError, ValueError, KeyError):
        return "deny", "Jira no está configurado: el usuario debe correr ~/.claude/install.py."
    tool_input = event["tool_input"]
    operation = tool_input.get("name") if tool in EXECUTE else tool
    args = tool_input.get("inputs") if tool in EXECUTE else tool_input
    required = REQUIRED.get(operation)
    if tool == "executeRead" and "JiraBoard" in str(operation):
        required = ("boardId",)
    if not required:
        return "deny", f"Atlassian MCP restringido a {project}: la operación {operation} no está permitida."
    if not isinstance(args, dict) or any(not isinstance(args.get(f), (str, int)) for f in required):
        return "deny", f"Atlassian MCP restringido a {project}: {operation} necesita {', '.join(required)}."
    bad = []

    def check(value, ok):
        if isinstance(value, dict):
            value = value.get("key", value.get("id"))
        bad.extend(str(v) for v in (value if isinstance(value, list) else [value]) if not ok(str(v)))

    def own_issue(value):
        match = ISSUE_KEY.fullmatch(value)
        return bool(match) and match[1] == project

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ISSUE_FIELDS:
                    check(v, own_issue)
                elif k in PROJECT_FIELDS:
                    check(v, lambda value: value == project)
                elif k in BOARD_FIELDS:
                    check(v, lambda value: value == str(config.get("board")))
                elif k != "labels":  # una etiqueta como UTF-8 parece una clave de ticket
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
        elif isinstance(node, str) and ISSUE_KEY.fullmatch(node):
            check(node, own_issue)

    walk(tool_input)
    if bad:
        return "deny", f"Atlassian MCP restringido a {project}; se intentó usar: {', '.join(bad)}"
    if operation != SEARCH:
        return None, None

    jql = scope_jql(str(args["jql"]), project)
    if jql is None:
        return "deny", "JQL rechazada: revisa que los paréntesis y las comillas estén balanceados."
    args = {**args, "jql": jql}
    return "allow", None, ({**tool_input, "inputs": args} if tool in EXECUTE else args)


def main():
    try:
        result = decide(json.load(sys.stdin))
    except Exception as error:  # un hook que truena no bloquea: Claude Code dejaría pasar la llamada
        result = "deny", f"El filtro de Atlassian falló ({type(error).__name__}); revisa ~/.claude/jira.json."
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
