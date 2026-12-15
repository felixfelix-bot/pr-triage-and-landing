"""Containment only: execute the entrypoint exclusively in disposable fixtures."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/land-test.sh"
BASH = shutil.which("bash")
GIT = shutil.which("git")
assert BASH is not None and GIT is not None, "tests require bash and git"


@pytest.mark.parametrize("mode", ["valid", "missing", "malformed", "bypass"])
def test_refuses_without_touching_caller_or_running_commands(mode):
    # Never inherit credentials, shell startup files, git configuration or hooks.
    with tempfile.TemporaryDirectory(prefix="land-containment-", dir=os.environ.get("TMPDIR")) as td:
        root = Path(td)
        repo = root / "repo"
        repo.mkdir()
        home = root / "home"
        home.mkdir()
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_CONFIG_GLOBAL": os.devnull, "LC_ALL": "C"}

        def git(*args):
            return subprocess.check_output([GIT, *args], cwd=repo, env=env)

        git("init", "-q", "-b", "caller")
        git("config", "user.name", "fixture")
        git("config", "user.email", "fixture@example.invalid")
        tracked = repo / "tracked"
        tracked.write_text("committed\n")
        git("add", "tracked")
        git("commit", "-qm", "fixture")
        git("update-ref", "refs/pr/1", "HEAD")
        tracked.write_text("staged\n")
        git("add", "tracked")
        tracked.write_text("unstaged\n")
        (repo / "untracked-sentinel").write_text("keep me\n")

        def snapshot():
            return {str(p.relative_to(repo)): p.read_bytes()
                    for p in repo.rglob("*") if p.is_file()}

        # Any legacy subprocess attempt is recorded and stopped BEFORE git can
        # mutate anything or the old script can write predictable /tmp logs.
        bin_dir = root / "bin"
        bin_dir.mkdir()
        calls = root / "commands"
        for name in ("git", "bash", "sh", "gh", "grep", "head", "sed", "tr", "wc"):
            stub = bin_dir / name
            stub.write_text(f"#!{BASH}\nprintf '%s\\n' '{name}' >> '{calls}'\nexit 97\n")
            stub.chmod(0o755)
        gate = root / "gate-executed"
        args = ["--worktree", str(repo), "--target", "caller", "--prs", "1",
                "--gate", f"printf ran > '{gate}'; printf 'PASS\\n'"]
        if mode == "missing":
            args = []
        elif mode == "malformed":
            args = ["--worktree"]
        elif mode == "bypass":
            args += ["--force", "--unsafe"]
        before = snapshot()
        result = subprocess.run([BASH, str(SCRIPT), *args], cwd=repo,
                                env={**env, "PATH": str(bin_dir)},
                                capture_output=True, text=True, timeout=5)
        assert snapshot() == before, "caller files/index/HEAD/refs changed"
        assert git("symbolic-ref", "HEAD").strip() == b"refs/heads/caller"
        assert not gate.exists(), "gate executed"
        assert not calls.exists(), "subprocess attempted: " + calls.read_text()
        assert result.returncode == 2, result
        assert "DISABLED" in result.stderr and "safety" in result.stderr
        assert result.stdout == "", "disabled runner must not publish verdicts"
