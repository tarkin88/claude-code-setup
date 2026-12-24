"""Corre con: python3 -m unittest discover tests"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = "hooks/atlassian-project-only.py"


class InstallTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "hooks").mkdir()
        for name in ("install.py", "settings.example.json", HOOK):
            shutil.copy(REPO / name, self.root / name)

    def install(self, answers):
        return subprocess.run([sys.executable, self.root / "install.py"], input=answers, text=True, capture_output=True)

    def settings(self):
        return (self.root / "settings.json").read_text(encoding="utf-8")

    def hook(self, tool, tool_input):
        event = {"tool_name": f"mcp__atlassian__{tool}", "tool_input": tool_input}
        run = subprocess.run(
            [sys.executable, self.root / HOOK], input=json.dumps(event), text=True, capture_output=True, check=True
        )
        return json.loads(run.stdout)["hookSpecificOutput"] if run.stdout else None

    def test_board_scopes_hook(self):
        self.assertEqual(self.install("quizá\ns\nmi board\nabc\n77\n\n").returncode, 0)
        self.assertIsNone(self.hook("getJiraIssue", {"issueIdOrKey": "ABC-1"}))
        self.assertIsNone(self.hook("executeRead", {"name": "getJiraBoardConfig", "inputs": {"boardId": 77}}))
        self.assertEqual(self.hook("getJiraIssue", {"issueIdOrKey": "PROJ-1"})["permissionDecision"], "deny")
        jql = self.hook("searchJiraIssuesUsingJql", {"jql": "status = Done ORDER BY created"})["updatedInput"]["jql"]
        self.assertEqual(jql, 'project = "ABC" AND (status = Done) ORDER BY created')

    def test_without_jira_and_back(self):
        self.install("s\nABC\n\n\n")
        with_jira = self.settings()
        without_jira = self.install("n\n\n")
        self.assertEqual(without_jira.returncode, 0)
        self.assertIn("dbhub.toml", without_jira.stdout)
        self.assertNotIn(HOOK, self.settings())
        self.assertFalse((self.root / "jira.json").exists())
        self.install("s\nABC\n\n\n")
        self.assertEqual(self.settings(), with_jira)

    def test_hook_covers_server_and_replaces_old_matcher(self):
        old = {"matcher": "mcp__otro__.*", "hooks": [{"type": "command", "command": f"~/.claude/{HOOK}"}]}
        (self.root / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [old]}}), encoding="utf-8")
        self.assertIn("claude mcp add", self.install("s\nABC\n\n\n").stdout)
        settings = json.loads(self.settings())
        [entry] = settings["hooks"]["PreToolUse"]
        example = json.loads((REPO / "settings.example.json").read_text(encoding="utf-8"))
        self.assertEqual([entry], example["hooks"]["PreToolUse"])
        self.assertRegex("mcp__atlassian__getJiraIssue", f"^(?:{entry['matcher']})$")

    def test_cancel_changes_nothing(self):
        self.assertNotEqual(self.install("s\n").returncode, 0)
        self.assertFalse((self.root / "settings.json").exists())
        self.assertFalse((self.root / "jira.json").exists())

    def test_keeps_existing_settings(self):
        own = {"model": "haiku", "autoMode": {"environment": ["privado"]}}
        (self.root / "settings.json").write_text(json.dumps(own), encoding="utf-8")
        example = (self.root / "settings.example.json").read_bytes()
        self.assertEqual(self.install("n\n\n").returncode, 0)
        result = json.loads(self.settings())
        self.assertEqual({k: result[k] for k in own}, own)
        self.assertNotIn("permissions", result)
        self.assertEqual((self.root / "settings.example.json").read_bytes(), example)

    def test_statusline_is_optional_and_on_by_default(self):
        ours = {"type": "command", "command": "~/.claude/statusline.sh"}
        for answer, expected in [("", ours), ("n", None), ("s", ours)]:
            with self.subTest(answer=answer):
                self.assertEqual(self.install(f"n\n{answer}\n").returncode, 0)
                self.assertEqual(json.loads(self.settings()).get("statusLine"), expected)

    def test_other_statusline_is_replaced_only_on_yes(self):
        other = {"type": "command", "command": "mine.sh"}
        (self.root / "settings.json").write_text(json.dumps({"statusLine": other}), encoding="utf-8")
        for answer, expected in [("", "mine.sh"), ("n", "mine.sh"), ("s", "~/.claude/statusline.sh")]:
            with self.subTest(answer=answer):
                self.assertEqual(self.install(f"n\n{answer}\n").returncode, 0)
                self.assertEqual(json.loads(self.settings())["statusLine"]["command"], expected)

    def test_jql_stays_inside_project(self):
        self.install("s\nABC\n\n\n")
        for jql, expected in [
            ("", 'project = "ABC"'),
            ("ORDER BY created", 'project = "ABC" ORDER BY created'),
            ("(a = 1 OR b = 2) AND c = 3", 'project = "ABC" AND ((a = 1 OR b = 2) AND c = 3)'),
            ('summary ~ "fix) order by date" order by key', 'project = "ABC" AND (summary ~ "fix) order by date") order by key'),
            (r'summary ~ "a \") b"', r'project = "ABC" AND (summary ~ "a \") b")'),
        ]:
            with self.subTest(jql=jql):
                self.assertEqual(self.hook("searchJiraIssuesUsingJql", {"jql": jql})["updatedInput"]["jql"], expected)
                nested = self.hook("executeRead", {"name": "searchJiraIssuesUsingJql", "inputs": {"jql": jql}})
                self.assertEqual(nested["updatedInput"]["inputs"]["jql"], expected)
        for jql in [
            "status = Done) OR (project = OTRO",
            "(status = Done",
            "(status = Done ORDER BY created)",
            'summary ~ "x order by y) OR (project = OTRO',
            r'summary ~ a\") OR (project = OTRO AND summary ~ b\"',
        ]:
            with self.subTest(jql=jql):
                self.assertEqual(self.hook("searchJiraIssuesUsingJql", {"jql": jql})["permissionDecision"], "deny")

    def test_only_known_operations_on_own_issues(self):
        self.install("s\nABC\n\n\n")
        link = {"linkType": "Blocks", "inwardIssue": "ABC-1"}
        for tool, tool_input in [
            ("editJiraIssue", {"issueIdOrKey": "ABC-1", "labels": ["UTF-8"]}),
            ("createJiraIssue", {"projectKey": "ABC", "summary": "x", "parent": "ABC-1"}),
            ("addOrEditJiraIssueComment", {"issueIdOrKey": "ABC-1", "commentBody": "ver OTRO-2"}),
            ("executeRead", {"name": "listJiraIssueTransitions", "inputs": {"issueIdOrKey": "ABC-1"}}),
            ("executeWrite", {"name": "createJiraIssueLink", "inputs": {**link, "outwardIssue": "ABC-2"}}),
        ]:
            with self.subTest(allowed=tool):
                self.assertIsNone(self.hook(tool, tool_input))
        for tool, tool_input in [
            ("search", {"query": "ABC-1"}),
            ("executeRead", {"name": "getConfluencePage", "inputs": {"pageId": "1", "jql": ""}}),
            ("addOrEditJiraIssueComment", {"issueIdOrKey": "10234", "commentBody": "ABC-1"}),
            ("executeWrite", {"name": "createJiraIssueLink", "inputs": {**link, "outwardIssue": "otro-2"}}),
            ("createJiraIssue", {"projectKey": "ABC", "summary": "x", "parent": "otro-1"}),
            ("editJiraIssue", {"summary": "ABC-1"}),
        ]:
            with self.subTest(denied=tool):
                self.assertEqual(self.hook(tool, tool_input)["permissionDecision"], "deny")

    def test_hook_denies_when_it_crashes(self):
        (self.root / "jira.json").write_text('["ABC"]', encoding="utf-8")
        self.assertEqual(self.hook("getJiraIssue", {"issueIdOrKey": "ABC-1"})["permissionDecision"], "deny")

    def test_hook_denies_without_config(self):
        self.assertEqual(self.hook("getJiraIssue", {"issueIdOrKey": "PROJ-1"})["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
