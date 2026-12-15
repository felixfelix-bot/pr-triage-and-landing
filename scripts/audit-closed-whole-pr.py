#!/usr/bin/env python3
"""Whole-PR closure audit via `git cherry` — every commit, not just the tip.

git cherry <target> <head> <merge-base> prints one line per commit in the PR:
  '-'  an equivalent patch already exists on the target
  '+'  no equivalent patch on the target

Verdict:
  ALL-LANDED     every commit '-'  -> closure justified at commit level
  PARTIAL        mixed              -> inspect the '+' commits only
  NOT-LANDED     every '+'          -> closure unjustified, reopen

This is still patch-equivalence against HISTORY, so a later revert is invisible.
A closure is only fully justified when ALL commits are '-' AND the changed paths
still exist at the target, or the difference is explained by a deliberate
supersession recorded in a later commit message.
"""
import subprocess
import sys

W = "/home/c08r4d0r/worktrees/balloon-v2"


def git(*a, check=True):
    r = subprocess.run(["git", "-C", W, *a], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(a)}: {r.stderr[:200]}")
    return r.stdout


def audit(n, target):
    head = f"refs/pr/{n}"
    try:
        mbase = git("merge-base", target, head).strip()
    except RuntimeError:
        return n, "NO-REF", 0, 0, ""
    out = git("cherry", target, head, mbase)
    lines = [l for l in out.splitlines() if l.strip()]
    minus = sum(1 for l in lines if l.startswith("-"))
    plus = sum(1 for l in lines if l.startswith("+"))
    if not lines:
        verdict = "EMPTY"
    elif plus == 0:
        verdict = "ALL-LANDED"
    elif minus == 0:
        verdict = "NOT-LANDED"
    else:
        verdict = "PARTIAL"
    return n, verdict, minus, plus, out


def main():
    nums = [int(x) for x in sys.argv[1].split(",") if x.strip()]
    target = git("rev-parse", "refs/remotes/origin/master").strip()
    print(f"target {target[:10]}  PRs {len(nums)}\n")
    bad = []
    for n in nums:
        n, v, minus, plus, out = audit(n, target)
        print(f"#{n:<5} {v:<12} landed={minus:<5} not-landed={plus}")
        if v != "ALL-LANDED":
            bad.append((n, v, plus))
    print(f"\njustified(ALL-LANDED)={len(nums)-len(bad)}  need-review={len(bad)}")
    if bad:
        print("NEED REVIEW: " + ", ".join(f"#{n}({v},{p}+)" for n, v, p in bad))


if __name__ == "__main__":
    main()
