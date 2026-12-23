"""Corre con: python3 -m unittest discover tests"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "skills/kickoff/worktree.sh"
CLEANUP = REPO / "skills/flow/cleanup.sh"


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], text=True, capture_output=True, check=True).stdout.strip()


class WorktreeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "demo"
        subprocess.run(["git", "clone", "-q", str(REPO), str(self.repo)], check=True)
        git(self.repo, "checkout", "-q", "-B", "dev")

    def worktree(self, branch="feature/x"):
        return subprocess.run([str(SCRIPT), branch, "dev"], cwd=self.repo, text=True, capture_output=True)

    def test_creates_reuses_and_recovers_a_deleted_folder(self):
        tree = self.repo / ".claude/worktrees/feature-x"
        for step in ("create", "reuse", "deleted"):
            with self.subTest(step=step):
                if step == "deleted":
                    shutil.rmtree(tree)
                run = self.worktree()
                self.assertEqual((run.returncode, run.stdout.strip()), (0, str(tree)), run.stderr)
                self.assertEqual(git(tree, "branch", "--show-current"), "feature/x")

    def test_rejects_folder_of_another_branch(self):
        self.assertEqual(self.worktree("feature/a-b").returncode, 0)
        run = self.worktree("feature-a/b")
        self.assertEqual((run.returncode, run.stdout), (1, ""))

    def test_rejects_leftover_folder_without_git(self):
        tree = self.repo / ".claude/worktrees/feature-x"
        self.worktree()
        (tree / ".git").unlink()
        run = self.worktree()
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(run.stdout, "")
        self.assertTrue((tree / "README.md").exists())

    def cleanup(self, *extra, sha=None, cwd=None):
        args = [str(CLEANUP), "feature/x", sha or git(self.repo, "rev-parse", "dev"), *extra]
        return subprocess.run(args, cwd=cwd or self.repo, text=True, capture_output=True)

    def branches(self):
        return git(self.repo, "branch", "--format=%(refname:short)").splitlines()

    def test_cleanup_removes_worktree_and_branch_but_not_linked_files(self):
        tree = self.repo / ".claude/worktrees/feature-x"
        for name in ("dbhub.toml", ".scratch/spec.md"):
            (self.repo / name).parent.mkdir(exist_ok=True)
            (self.repo / name).write_text("privado")
        self.worktree()
        self.assertTrue((tree / ".scratch").is_symlink())
        run = self.cleanup()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse(tree.exists())
        self.assertNotIn("feature/x", self.branches())
        self.assertEqual((self.repo / ".scratch/spec.md").read_text(), "privado")

    def test_cleanup_with_folder_already_deleted(self):
        self.worktree()
        shutil.rmtree(self.repo / ".claude/worktrees/feature-x")
        self.assertEqual(self.cleanup().returncode, 0)
        self.assertNotIn("feature/x", self.branches())

    def test_cleanup_stops_when_work_would_be_lost(self):
        tree = self.repo / ".claude/worktrees/feature-x"
        self.worktree()
        (tree / "README.md").write_text("cambio")
        changed = self.cleanup("--discard-ignored")
        git(tree, "checkout", "-q", "README.md")
        (tree / "hooks/new.py").touch()
        untracked = self.cleanup("--discard-ignored")
        (tree / "hooks/new.py").unlink()
        (tree / "nota.sql").touch()  # el .gitignore de este repo es una lista blanca
        ignored = self.cleanup()
        for name, run, text in [
            ("changed", changed, "README.md"),
            ("untracked", untracked, "hooks/new.py"),
            ("ignored", ignored, "nota.sql"),
            ("other commit", self.cleanup("--discard-ignored", sha="0" * 40), "merged commit"),
            ("inside", self.cleanup("--discard-ignored", cwd=tree), "outside"),
        ]:
            with self.subTest(name):
                self.assertEqual(run.returncode, 1)
                self.assertIn(text, run.stderr)
        self.assertTrue((tree / "nota.sql").exists())
        self.assertIn("feature/x", self.branches())
        self.assertEqual(self.cleanup("--discard-ignored").returncode, 0)
        self.assertFalse(tree.exists())


if __name__ == "__main__":
    unittest.main()
