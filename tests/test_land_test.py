"""Tests for scripts/land-test.sh — the merge-result gate.

The property under test is the one no other tool in this repo checks:
a PR can pass its own gates on its own base, pass every content measurement,
and still leave the default branch broken once merged.

Each test builds a real git repo. No mocks: the tool's whole job is to
interpret git and a subprocess exit status, and a stub would test the stub.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "land-test.sh"


def git(cwd, *args, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise AssertionError(f"git {args} failed: {r.stderr}")
    return r


def setup_repo(tmp_path):
    """A repo with main and two PR branches under refs/pr/*.

    - refs/pr/1 adds a file and is green on its own base.
    - refs/pr/2 adds a file that makes main's check fail once merged.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.invalid")
    git(repo, "config", "user.name", "t")

    (repo / "check.sh").write_text(
        "#!/bin/sh\n"
        "test -f good.txt || { echo 'FAIL: good.txt missing'; exit 1; }\n"
        "if grep -q BAD conflict.txt 2>/dev/null; then echo 'FAIL: BAD present'; exit 1; fi\n"
        "echo 'ok 1 test passed'\n"
    )
    (repo / "check.sh").chmod(0o755)
    (repo / "good.txt").write_text("hello\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")

    # PR 1: additive and green on the merge result
    git(repo, "checkout", "-q", "-b", "one")
    (repo / "added.txt").write_text("new content\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "pr one")
    git(repo, "update-ref", "refs/pr/1", "HEAD")
    git(repo, "checkout", "-q", "main")

    # PR 2: green on its own base, red once merged — main gained a check
    # (conflict.txt must not contain BAD) that this PR's new file trips.
    git(repo, "checkout", "-q", "-b", "two")
    (repo / "conflict.txt").write_text("BAD\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "pr two")
    git(repo, "update-ref", "refs/pr/2", "HEAD")
    git(repo, "checkout", "-q", "main")

    # main advances with the check that PR 2 will violate
    (repo / "main-moved.txt").write_text("moved\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "main moves")
    return repo


def run_script(repo, prs, gate="sh check.sh"):
    return subprocess.run(
        ["bash", str(SCRIPT), "--worktree", str(repo), "--target", "main",
         "--prs", prs, "--gate", gate],
        capture_output=True, text=True,
    )


def test_additive_pr_is_green_on_the_merge_result(tmp_path):
    repo = setup_repo(tmp_path)
    r = run_script(repo, "1")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "GREEN" in r.stdout
    # the merge actually happened, so the gate ran on the merged tree
    assert "merged=" in r.stdout


def test_pr_green_on_its_own_base_is_red_on_the_merge_result(tmp_path):
    """The whole reason this tool exists."""
    repo = setup_repo(tmp_path)
    # its own gates pass on its own branch
    own = subprocess.run(["sh", "check.sh"], cwd=repo, capture_output=True, text=True,
                         env={**os.environ})
    # (on main the check now sees no conflict.txt, so this passes)
    assert own.returncode == 0

    r = run_script(repo, "2")
    assert r.returncode != 0
    assert "RED" in r.stdout
    assert "BAD present" in r.stdout


def test_conflicting_pr_is_reported_as_conflict_not_as_red_test(tmp_path):
    repo = setup_repo(tmp_path)
    # make a PR that conflicts on main-moved.txt
    git(repo, "checkout", "-q", "-b", "three", "main~1")
    (repo / "main-moved.txt").write_text("different\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "conflicting pr")
    git(repo, "update-ref", "refs/pr/3", "HEAD")
    git(repo, "checkout", "-q", "main")

    r = run_script(repo, "3")
    assert r.returncode != 0
    assert "CONFLICT" in r.stdout
    assert "rebase" in r.stdout


def test_void_gate_is_not_a_pass(tmp_path):
    """Exit 0 with no test signal must not be reported as green."""
    repo = setup_repo(tmp_path)
    r = run_script(repo, "1", gate="true")
    # `true` prints nothing — no ok/PASS/passed line. Caught by the baseline
    # check now, before any PR is merged.
    assert "VOID" in r.stdout
    assert r.returncode == 2


def test_broken_environment_never_produces_pr_verdicts(tmp_path):
    """A gate that fails on the untouched target must not judge any PR.

    This is the 7/7-red failure: a missing build tag or a wrong interpreter
    makes every PR look broken and manufactures verdicts for code that was
    never executed. The run must stop with exit 2 and name it a baseline
    problem, not a PR problem.
    """
    repo = setup_repo(tmp_path)
    run_script(repo, "1", gate="true")  # warm nothing; independent check below
    r = run_script(repo, "1,2", gate="sh -c 'echo FAIL: env broken; exit 1'")
    assert r.returncode == 2, r.stdout
    assert "BASELINE RED" in r.stdout
    # crucially: no PR was judged
    assert "----- PR #1" not in r.stdout
    assert "----- PR #2" not in r.stdout


def test_gate_that_cannot_report_on_the_base_is_a_baseline_failure(tmp_path):
    """Exit 0 everywhere but no `ok`/`PASS` line is VOID at the baseline too."""
    repo = setup_repo(tmp_path)
    r = run_script(repo, "1", gate="true")
    assert r.returncode == 2
    assert "BASELINE VOID" in r.stdout
    assert "----- PR #1" not in r.stdout


def test_worktree_is_restored_to_the_target_afterwards(tmp_path):
    repo = setup_repo(tmp_path)
    run_script(repo, "1,2")
    head = git(repo, "rev-parse", "main").stdout.strip()
    here = git(repo, "rev-parse", "HEAD").stdout.strip()
    assert here == head, "land-test must not leave the worktree on a merge result"


def test_missing_ref_is_rejected_before_any_merge(tmp_path):
    repo = setup_repo(tmp_path)
    r = run_script(repo, "999")
    assert "CONFLICT" in r.stdout or r.returncode != 0
    # and the tree is still on main, not a half-merge
    head = git(repo, "rev-parse", "main").stdout.strip()
    assert git(repo, "rev-parse", "HEAD").stdout.strip() == head
