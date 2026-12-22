#!/usr/bin/env python3
"""Test the workspace-pool shared target and per-repo lock."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "dot_local/bin/executable_workspace-pool"


class WorkspacePoolTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.home = self.base / "home"
        self.home.mkdir()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.worktree = self.base / "wt"
        subprocess.run(["git", "-C", str(self.repo), "config", "user.name", "Test"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "user.email", "test@example.invalid"], check=True)
        (self.repo / "file").write_text("x\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "file"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "init"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.repo), "worktree", "add", "-q", "-b", "test", str(self.worktree)], check=True)
        self.env = dict(os.environ, HOME=str(self.home))

    def run_pool(self, *args):
        return subprocess.run([str(SCRIPT), str(self.worktree), "--", *args], env=self.env,
                              text=True, capture_output=True, check=False)

    def test_shared_target_and_exit_code(self):
        result = self.run_pool(sys.executable, "-c", "import os; print(os.environ['CARGO_TARGET_DIR'])")
        self.assertEqual(result.returncode, 0, result.stderr)
        target = self.home / "code/.workspace-pool/repo/target"
        self.assertEqual(result.stdout.strip(), str(target))
        self.assertEqual(self.run_pool(sys.executable, "-c", "raise SystemExit(7)").returncode, 7)

    def test_builds_for_same_repo_serialize(self):
        log = self.base / "events"
        def command(start, end):
            return (
                f"import time; p={str(log)!r}; "
                f"open(p, 'a').write({start!r}); time.sleep(0.4); open(p, 'a').write({end!r})"
            )
        first = subprocess.Popen([str(SCRIPT), str(self.worktree), "--", sys.executable, "-c", command("A", "a")],
                                 env=self.env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(0.1)
        second = self.run_pool(sys.executable, "-c", command("B", "b"))
        first.communicate(timeout=10)
        self.assertEqual(first.returncode, 0)
        self.assertEqual(second.returncode, 0)
        self.assertEqual(log.read_text(), "AaBb")


if __name__ == "__main__":
    unittest.main()
