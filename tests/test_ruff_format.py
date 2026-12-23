"""Corre con: python3 -m unittest discover tests"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "hooks/ruff-format.sh"


class RuffFormatTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root / "calls.log"
        ruff = self.root / ".venv/bin/ruff"
        ruff.parent.mkdir(parents=True)
        ruff.write_text(f'#!/bin/sh\necho "$@" >> "{self.log}"\necho ruido\nexit 1\n', encoding="utf-8")
        ruff.chmod(0o755)

    def calls(self, name):
        file = self.root / "mi app" / name
        file.parent.mkdir(exist_ok=True)
        file.touch()
        event = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(file)}})
        run = subprocess.run([HOOK], input=event, text=True, capture_output=True)
        self.assertEqual((run.returncode, run.stdout, run.stderr), (0, "", ""))
        return [line.split()[0] for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def test_runs_silently_when_project_configures_ruff(self):
        (self.root / "pyproject.toml").write_text("[tool.ruff.lint]\n", encoding="utf-8")
        self.assertEqual(self.calls("a.py"), ["check", "format"])

    def test_skips_project_without_ruff_config(self):
        (self.root / "pyproject.toml").write_text("[tool.black]\n", encoding="utf-8")
        self.assertEqual(self.calls("a.py"), [])

    def test_skips_other_files(self):
        (self.root / "ruff.toml").touch()
        self.assertEqual(self.calls("a.md"), [])


if __name__ == "__main__":
    unittest.main()
