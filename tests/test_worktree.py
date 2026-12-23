"""Corre con: python3 -m unittest discover tests"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "skills/kickoff/worktree.sh"


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], text=True, capture_output=True, check=True).stdout.strip()


class WorktreeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "demo"
        subprocess.run(["git", "clone", "-q", str(REPO), str(self.repo)], check=True)
        git(self.repo, "checkout", "-q", "-B", "dev")

    def worktree(self):
        return subprocess.run([str(SCRIPT), "feature/x", "dev"], cwd=self.repo, text=True, capture_output=True)

    def test_creates_reuses_and_recovers_a_deleted_folder(self):
        tree = self.repo / ".claude/worktrees/feature-x"
        for step in ("create", "reuse", "deleted"):
            with self.subTest(step=step):
                if step == "deleted":
                    shutil.rmtree(tree)
                run = self.worktree()
                self.assertEqual((run.returncode, run.stdout.strip()), (0, str(tree)), run.stderr)
                self.assertEqual(git(tree, "branch", "--show-current"), "feature/x")

    def test_rejects_leftover_folder_without_git(self):
        tree = self.repo / ".claude/worktrees/feature-x"
        self.worktree()
        (tree / ".git").unlink()
        run = self.worktree()
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(run.stdout, "")
        self.assertTrue((tree / "README.md").exists())


if __name__ == "__main__":
    unittest.main()
