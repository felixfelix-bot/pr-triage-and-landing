"""Run actual CLIs with local Git history and a non-networking gh recorder."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ("close-by-commit-identity.py", "close-superseded.py", "dedupe-by-patch-id.py")


class ClosureContainment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.repo = self.path / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("commit", "--allow-empty", "-qm", "base")
        base = self.git("rev-parse", "HEAD")
        (self.repo / "feature.txt").write_text("a convincing matching line longer than twenty characters\n")
        self.git("add", ".")
        self.git("commit", "-qm", "matching tip")
        head = self.git("rev-parse", "HEAD")
        for n in (1, 2):
            self.git("update-ref", f"refs/pr/{n}", head)
        self.git("checkout", "-q", "--detach", base)
        (self.repo / "feature.txt").write_text("a convincing matching line longer than twenty characters\n")
        (self.repo / "target-only.txt").write_text("target diverges\n")
        self.git("add", ".")
        self.git("commit", "-qm", "target has matching content")
        target = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/main", target)
        self.identity = self.path / "identity.txt"
        self.identity.write_text(f"#1 MERGED AS {head} (patch-id matches)\n"
                                 "#1 NOT MERGED (patch-id abcdef1234)\n"
                                 "#2 NOT MERGED (patch-id abcdef1234)\n")
        self.disposition = self.path / "disposition.json"
        self.disposition.write_text(json.dumps({"repo": "fixture/repo", "target": target,
            "rows": [{"n": 1, "added": 1, "on_target": 1, "residue_count": 0}]}))
        self.log = self.path / "gh-calls.jsonl"
        bin_dir = self.path / "bin"
        bin_dir.mkdir()
        gh = bin_dir / "gh"
        gh.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                      "with open(os.environ['GH_CALL_LOG'], 'a') as f:\n"
                      "    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                      "if sys.argv[1:3] == ['pr', 'view']: print('OPEN')\n")
        gh.chmod(0o755)
        self.env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ['PATH'],
                        GH_CALL_LOG=str(self.log))

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args],
                                       stderr=subprocess.PIPE, text=True).strip()

    def invoke(self, script, apply=False, missing=False):
        source = self.disposition if script == "close-superseded.py" else self.identity
        if missing:
            source = self.path / "missing-input"
        cmd = [sys.executable, str(ROOT / "scripts" / script), str(source), "--repo", "fixture/repo"]
        if script != "close-by-commit-identity.py":
            cmd += ["--worktree", str(self.repo)]
        if apply:
            cmd += ["--apply"]
        return subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=15)

    def calls(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []

    def test_apply_refuses_convincing_candidates_before_any_gh_call(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                self.log.unlink(missing_ok=True)
                result = self.invoke(script, apply=True)
                self.assertEqual(self.calls(), [], "--apply reached gh before refusing")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("independent full-PR audit", result.stderr)

    def test_apply_refuses_before_reading_input(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, apply=True, missing=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("independent full-PR audit", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(self.calls(), [])

    def test_default_dry_run_still_exercises_candidates_without_writes(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                self.log.unlink(missing_ok=True)
                result = self.invoke(script)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("DRY RUN", result.stdout)
                self.assertIn("WOULD CLOSE", result.stdout)
                self.assertTrue(all(call[:2] == ["pr", "view"] for call in self.calls()))


if __name__ == "__main__":
    unittest.main()
