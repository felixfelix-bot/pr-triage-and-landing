#!/usr/bin/env python3
"""Decide a PR's disposition from its COMMIT IDENTITY, not from its text.

Three questions, in this order, each cheaper and more decisive than the last:

  1. patch-id  — was this PR's commit already merged onto the target, possibly
                 squashed or reworded?  If yes: nothing to extract. EVER.
  2. ancestry  — is the PR head an ancestor of the target? Then it is merged.
  3. text      — multiset line comparison, then stale-vs-new classification.

Question 1 is the one that was missing. A PR whose exact diff is already on the
target as a single commit cannot hold unique work, no matter what a per-line
difference suggests — because line-level comparison over a *superseded* file
shows "missing" lines that are simply the older revision.

Measured: #706 looked like 110 lines of new work by every text measure, and its
patch-id was already on the target as 9474a127. Closing it lost nothing.

Usage: commit-identity.py OWNER/REPO --worktree PATH --numbers 706,707,...
       commit-identity.py OWNER/REPO --worktree PATH --from disposition.json
"""
import argparse
import json
import subprocess
import sys


def run(*a):
    r = subprocess.run(a, capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def patch_id(*rev_args):
    """Stable patch-id of a commit's diff, or None."""
    rc, diff = run("git", *rev_args, "--format=")
    if rc != 0 or not diff.strip():
        return None
    rc, out = run("git", "patch-id", "--stable")
    # patch-id reads stdin; do it via shell-free subprocess instead
    p = subprocess.run("git patch-id --stable", shell=True, input=diff.encode(),
                       capture_output=True)
    if p.returncode != 0:
        return None
    parts = p.stdout.decode("utf-8", "replace").split()
    return parts[0] if parts else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--worktree", required=True)
    ap.add_argument("--numbers", default="")
    ap.add_argument("--from", dest="from_json", default="")
    ap.add_argument("--depth", type=int, default=3000,
                    help="how many target commits to build a patch-id index from")
    args = ap.parse_args()

    wt = args.worktree
    rc, ref = run("git", "-C", wt, "symbolic-ref", "refs/remotes/origin/HEAD")
    target_ref = ref.strip() if rc == 0 else "refs/remotes/origin/main"
    rc, target = run("git", "-C", wt, "rev-parse", target_ref)
    target = target.strip()

    if args.numbers:
        nums = [int(x) for x in args.numbers.split(",") if x.strip()]
    else:
        d = json.load(open(args.from_json))
        nums = [r["n"] for r in d["rows"] if not r.get("landed")]

    print(f"{args.repo}  target {target[:10]}  indexing last {args.depth} commits...")
    # A too-shallow index answers "not merged" about commits it never looked at.
    # Measured: depth 1200 reported 4 already-merged PRs as not-merged; depth
    # 2000 found 9. So the depth is reported on every line that depends on it,
    # and reaching the end of the walked range is called out as a warning.
    rc, total = run("git", "-C", wt, "rev-list", "--count", target)
    total_n = int(total.strip()) if rc == 0 else 0
    if args.depth < total_n:
        print(f"WARNING: target has {total_n} commits; index covers only the "
              f"newest {args.depth}. A 'NOT MERGED' verdict below is NOT "
              f"conclusive for older commits. Re-run with --depth {total_n} "
              f"before closing anything.")
    else:
        print(f"index covers the whole history ({total_n} commits)")
    # one pass: build target patch-id index
    rc, log = run("git", "-C", wt, "log", target, f"-{args.depth}",
                  "--format=%H")
    shas = log.split()
    idx = {}
    for sha in shas:
        pid = patch_id("-C", wt, "show", sha)
        if pid:
            idx.setdefault(pid, sha)

    merged = unmerged = unknown = 0
    for n in nums:
        rc, pr = run("git", "-C", wt, "rev-parse", "--verify", "--quiet",
                     f"refs/pr/{n}")
        if rc != 0:
            print(f"#{n:<6} ref-missing")
            continue
        pr = pr.strip()
        # 2. ancestry
        if run("git", "-C", wt, "merge-base", "--is-ancestor", pr, target)[0] == 0:
            print(f"#{n:<6} MERGED (head is an ancestor of target)")
            merged += 1
            continue
        # 1. patch-id of the FULL BRANCH diff (aggregate, not tip commit).
        # A multi-commit PR that was squash-merged will not match on its tip:
        # PR193's aggregate diff == 3be7b6b6, PR207's == 01fc1a94. Both were
        # reported NOT MERGED when we checked only the tip.
        rc, diff = run("git", "-C", wt, "diff", f"{target}...{pr}")
        pid = None
        if rc == 0 and diff.strip():
            p = subprocess.run("git patch-id --stable", shell=True,
                               input=diff.encode(), capture_output=True)
            if p.returncode == 0:
                parts = p.stdout.decode("utf-8", "replace").split()
                pid = parts[0] if parts else None
        hit = idx.get(pid) if pid else None
        if hit:
            print(f"#{n:<6} MERGED AS {hit[:10]} (full-branch patch-id matches) -> close, "
                  f"nothing to extract")
            merged += 1
            continue
        unknown += 1
        print(f"#{n:<6} NOT MERGED (patch-id {pid[:10] if pid else 'none'}) "
              f"-> text analysis needed")
    print(f"\nmerged={merged} not-merged={unknown}")
    print("A patch-id MERGED verdict is decisive: the commit is on the target.")
    print("'Not merged' does NOT imply 'unique work' — it still needs the")
    print("stale-vs-new check, because a superseded file shows missing lines.")


if __name__ == "__main__":
    main()
