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

    def test_missing_fields_leave_no_dangling_separators(self):
        lines = render(cwd=str(self.repo.parent), cost={"total_duration_ms": 3605000})
        self.assertEqual(lines, [f"[{self.repo.parent.name}] · 1h 0m 5s"])


if __name__ == "__main__":
    unittest.main()
