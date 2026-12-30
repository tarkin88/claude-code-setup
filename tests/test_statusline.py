import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "statusline.sh"


def render_raw(**data):
    return subprocess.run(
        [str(SCRIPT)], input=json.dumps(data), capture_output=True, text=True, check=True
    ).stdout


def render(**data):
    return re.sub(r"\x1b\[[0-9;]*m", "", render_raw(**data)).splitlines()


class StatuslineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "demo"
        subprocess.run(["git", "init", "-q", "-b", "feature/x", str(self.repo)], check=True)

    def test_full(self):
        lines = render(
            workspace={"current_dir": str(self.repo)},
            model={"display_name": "Fable 5.1"},
            effort={"level": "high"},
            context_window={"used_percentage": 47.2},
            rate_limits={"five_hour": {"used_percentage": 32}},
            cost={"total_duration_ms": 527000},
        )
        self.assertEqual(
            lines,
            ["[demo]:feature/x · Fable 5.1 / high · ctx ━━━━━───── 47.2% · 5h ━━━─────── 32% · 8m 47s"],
        )

    def test_linked_worktree_is_marked(self):
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
        tree = self.repo.parent / "tree"
        subprocess.run([*git, "worktree", "add", "-q", "-b", "fix/y", str(tree)], check=True)
        self.assertEqual(render(cwd=str(tree)), ["[tree]:fix/y (W)"])
        (self.repo / "sub").mkdir()
        self.assertEqual(render(cwd=str(self.repo / "sub")), ["[sub]:feature/x"])

    def test_uncommitted_changes_are_marked(self):
        (self.repo / "new.txt").touch()
        self.assertEqual(render(cwd=str(self.repo)), ["[demo]:feature/x *"])

    def test_meter_color_thresholds(self):
        for used, ctx, five in [(69.9, 34, 32), (70, 33, 33), (89.9, 33, 33), (90, 31, 31), (100, 31, 31)]:
            with self.subTest(used=used):
                out = render_raw(
                    cwd=str(self.repo),
                    context_window={"used_percentage": used},
                    rate_limits={"five_hour": {"used_percentage": used}},
                )
                self.assertIn(f"\x1b[22;{ctx}mctx ", out)
                self.assertIn(f"\x1b[22;{five}m5h ", out)

    def tasks(self, text, cwd=None):
        path = self.repo / ".scratch/tasks/feature-x.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return render(cwd=str(cwd or self.repo))[1:]

    def test_tasks_show_last_done_current_and_next(self):
        for done, expected in [
            (0, "tasks ────────── 0/5 · ▶ A · ○ B · ○ C"),
            (2, "tasks ━━━━────── 2/5 · ✔ B · ▶ C · ○ D"),
            (4, "tasks ━━━━━━━━── 4/5 · ✔ C · ✔ D · ▶ E"),
            (5, "tasks ━━━━━━━━━━ 5/5 · ✔ C · ✔ D · ✔ E"),
        ]:
            with self.subTest(done=done):
                text = "# Plan\n" + "".join(f"- [{'x' if i < done else ' '}] {t}\n" for i, t in enumerate("ABCDE"))
                self.assertEqual(self.tasks(text), [expected])

    def test_tasks_colors_ignore_meter_thresholds(self):
        self.tasks("- [x] A\n" * 9 + "- [ ] B\n")
        out = render_raw(cwd=str(self.repo))
        for expected in ("\x1b[22;32mtasks ", "\x1b[22;90m✔ A", "\x1b[22;33m▶ B"):
            self.assertIn(expected, out)
        self.tasks("- [ ] A\n- [ ] B\n")
        self.assertIn("\x1b[22;39m○ B", render_raw(cwd=str(self.repo)))

    def test_tasks_edge_cases(self):
        self.assertEqual(self.tasks("# Plan\n"), [])
        self.assertEqual(self.tasks("- [ ] Única"), ["tasks ────────── 0/1 · ▶ Única"])
        self.assertEqual(self.tasks("- [ ] " + "ñ" * 29), ["tasks ────────── 0/1 · ▶ " + "ñ" * 27 + "…"])
        self.assertEqual(self.tasks("- [ ] " + "ñ" * 28), ["tasks ────────── 0/1 · ▶ " + "ñ" * 28])

    def test_worktree_reads_tasks_from_main_checkout(self):
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
        subprocess.run([*git, "checkout", "-q", "-b", "dev"], check=True)
        tree = self.repo.parent / "tree"
        subprocess.run([*git, "worktree", "add", "-q", str(tree), "feature/x"], check=True)
        self.assertEqual(self.tasks("- [ ] A", cwd=tree), ["tasks ────────── 0/1 · ▶ A"])
        self.assertEqual(render(cwd=str(self.repo))[1:], [])

    def test_missing_fields_leave_no_dangling_separators(self):
        lines = render(cwd=str(self.repo.parent), cost={"total_duration_ms": 3605000})
        self.assertEqual(lines, [f"[{self.repo.parent.name}] · 1h 0m 5s"])


if __name__ == "__main__":
    unittest.main()
