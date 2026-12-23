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
        event = {"tool_name": f"mcp__plugin_atlassian_atlassian__{tool}", "tool_input": tool_input}
        run = subprocess.run(
            [sys.executable, self.root / HOOK], input=json.dumps(event), text=True, capture_output=True, check=True
        )
        return json.loads(run.stdout)["hookSpecificOutput"] if run.stdout else None

    def test_board_scopes_hook(self):
        self.assertEqual(self.install("quizá\ns\nmi board\nabc\n77\n\n").returncode, 0)
        self.assertIsNone(self.hook("getJiraIssue", {"issueIdOrKey": "ABC-1"}))
        self.assertIsNone(self.hook("executeRead", {"inputs": {"boardId": 77}}))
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
        self.assertIs(json.loads(self.settings())["enabledPlugins"]["atlassian-mcp@anthropic-plugin-directory"], False)
        self.assertFalse((self.root / "jira.json").exists())
        self.install("s\nABC\n\n\n")
        self.assertEqual(self.settings(), with_jira)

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

    def test_hook_denies_without_config(self):
        self.assertEqual(self.hook("getJiraIssue", {"issueIdOrKey": "PROJ-1"})["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
