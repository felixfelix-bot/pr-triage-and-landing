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
                      "if sys.argv[1:3] != ['pr', 'view']: sys.exit(99)\n"
                      "print(os.environ.get('GH_STATE', 'OPEN'))\n"
                      "sys.exit(int(os.environ.get('GH_RC', '0')))\n")
        gh.chmod(0o755)
        self.env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ['PATH'],
                        GH_CALL_LOG=str(self.log))

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args],
                                       stderr=subprocess.PIPE, text=True).strip()

    def invoke(self, script, apply=False, missing=False, extra=()):
        source = self.disposition if script == "close-superseded.py" else self.identity
        if missing:
            source = self.path / "missing-input"
        cmd = [sys.executable, str(ROOT / "scripts" / script), str(source), "--repo", "fixture/repo"]
        if script != "close-by-commit-identity.py":
            cmd += ["--worktree", str(self.repo)]
        if apply:
            cmd += ["--apply"]
        return subprocess.run(cmd + list(extra), env=self.env, capture_output=True, text=True, timeout=15)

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

    def test_apply_abbreviation_refuses_before_input_reads(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, missing=True, extra=("--app",))
                self.assertEqual(result.returncode, 2)
                self.assertIn("independent full-PR audit", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(self.calls(), [])

    def test_missing_input_and_unknown_option_fail_without_gh(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, missing=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("FileNotFoundError", result.stderr)
                result = self.invoke(script, extra=("--not-an-option",))
                self.assertEqual(result.returncode, 2)
                self.assertIn("unrecognized arguments", result.stderr)
                result = subprocess.run([sys.executable, str(ROOT / "scripts" / script)],
                                        env=self.env, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 2)
                self.assertIn("required", result.stderr)
                self.assertEqual(self.calls(), [])

    def test_identity_state_errors_and_closed_prs_are_skipped(self):
        for state, rc, diagnostic in (("OPEN", "1", "cannot read state"),
                                       ("CLOSED", "0", "already CLOSED")):
            with self.subTest(state=state, rc=rc):
                self.log.unlink(missing_ok=True)
                self.env.update(GH_STATE=state, GH_RC=rc)
                result = self.invoke(SCRIPTS[0])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(diagnostic, result.stdout)
                self.assertNotIn("WOULD CLOSE", result.stdout)
                self.assertEqual(len(self.calls()), 1)
                self.assertEqual(self.calls()[0][:2], ["pr", "view"])

    def test_empty_inputs_have_no_candidates(self):
        self.identity.write_text("ignored malformed line\n#3 NOT MERGED (patch-id 1234567890)\n")
        data = json.loads(self.disposition.read_text())
        data['rows'] = [dict(n=1, added=0), dict(n=1, added=1, oversized=True),
                        dict(n=1, added=1, residue_count=1), dict(n=1, added=2, on_target=1)]
        self.disposition.write_text(json.dumps(data))
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("closed 0: []", result.stdout)
                self.assertNotIn("WOULD CLOSE", result.stdout)
                self.assertEqual(self.calls(), [])

    def test_superseded_invalid_json_and_limit_refusal(self):
        self.disposition.write_text("not JSON")
        result = self.invoke(SCRIPTS[1])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("JSONDecodeError", result.stderr)
        result = self.invoke(SCRIPTS[1], extra=("--limit", "bad"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("invalid int value", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_superseded_zero_limit_and_missing_pr_ref(self):
        result = self.invoke(SCRIPTS[1], extra=("--limit", "0"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("WOULD CLOSE", result.stdout)
        self.git("update-ref", "-d", "refs/pr/1")
        result = self.invoke(SCRIPTS[1])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("WOULD CLOSE", result.stdout)
        self.assertEqual(self.calls(), [])

    def test_superseded_rechecks_absent_content_and_short_only_diff(self):
        base = self.git("rev-parse", "refs/pr/1^")
        for content, diagnostic in (("unique substantive content not on target\n", "0/1"),
                                    ("short\n", "0/0")):
            with self.subTest(content=content):
                self.git("checkout", "-q", "--detach", base)
                (self.repo / "absent.txt").write_text(content)
                self.git("add", ".")
                self.git("commit", "-qm", "absent content")
                self.git("update-ref", "refs/pr/1", "HEAD")
                result = self.invoke(SCRIPTS[1])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("SKIP #1: " + diagnostic, result.stdout)
                self.assertNotIn("WOULD CLOSE", result.stdout)
                self.assertEqual(self.calls(), [])

    def test_superseded_rechecks_unapplied_deletion(self):
        self.git("checkout", "-q", "--detach", "refs/pr/1")
        (self.repo / "feature.txt").unlink()
        (self.repo / "target-only.txt").write_text("replacement substantive line longer than twenty characters\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "delete old content")
        self.git("update-ref", "refs/pr/1", "HEAD")
        data = json.loads(self.disposition.read_text())
        # Use the old feature commit as target so the deletion is still present.
        data['target'] = self.git("rev-parse", "HEAD^")
        self.disposition.write_text(json.dumps(data))
        result = self.invoke(SCRIPTS[1])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("residue_items=2", result.stdout)
        self.assertNotIn("WOULD CLOSE", result.stdout)
        self.assertEqual(self.calls(), [])

    def test_dedupe_distinct_full_branches_keep_both(self):
        self.git("checkout", "-q", "--detach", "refs/pr/2")
        (self.repo / "extra.txt").write_text("a distinct branch change\n")
        self.git("add", ".")
        self.git("commit", "-qm", "distinct branch")
        self.git("update-ref", "refs/pr/2", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        result = self.invoke(SCRIPTS[2])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Not duplicates. Keeping all.", result.stdout)
        self.assertIn("KEEP #1", result.stdout)
        self.assertIn("KEEP #2", result.stdout)
        self.assertNotIn("WOULD CLOSE", result.stdout)
        self.assertEqual(self.calls(), [])

    def test_dedupe_missing_ref_exposes_read_only_error(self):
        # Characterize the existing None slicing bug, not an equivalence guarantee.
        self.git("update-ref", "-d", "refs/pr/2")
        result = self.invoke(SCRIPTS[2])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("TypeError", result.stderr)
        self.assertIn("not subscriptable", result.stderr)
        self.assertNotIn("WOULD CLOSE", result.stdout)
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
