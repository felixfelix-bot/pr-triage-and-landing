#!/usr/bin/env python3
"""Collapse PRs that carry the SAME diff (duplicate patch-ids).

Two PRs with identical patch-ids are the same change submitted twice. Both cannot
be needed. Close the older ones, point at the survivor.

Keep rule: the PR with the most recent commit date. Ties broken by the highest
number (later submission). Never closes the survivor.

SAFETY STOP: --apply is disabled pending independent full-PR audit.
The historical claims below/above are untrusted; dry-run is heuristic only.

Usage: dedupe-by-patch-id.py identity-output --repo OWNER/REPO [--apply]
"""
import argparse
import re
import subprocess
from collections import defaultdict

RE = re.compile(r"^#(\d+)\s+NOT MERGED \(patch-id ([0-9a-f]{10})\)")


def run(*a):
    r = subprocess.run(a, capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("identity_output")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--worktree", required=True)
    ap.add_argument("--apply", action="store_true",
                    help="disabled pending independent full-PR audit")
    args = ap.parse_args()
    if args.apply:
        ap.error("--apply disabled pending an independent full-PR audit; "
                 "historical matches are not proof of current PR equivalence")
    print("WARNING: unaudited heuristic output only; not authorization to close PRs.")

    # Resolve the target so we can compare FULL BRANCH diffs.
    rc, ref = run("git", "-C", args.worktree, "symbolic-ref",
                  "refs/remotes/origin/HEAD")
    target_ref = ref.strip() if rc == 0 else "refs/remotes/origin/main"
    rc, target = run("git", "-C", args.worktree, "rev-parse", target_ref)
    target = target.strip()

    def branch_patch_id(n):
        """patch-id of the whole branch diff against the target."""
        rc, diff = run("git", "-C", args.worktree, "diff", f"{target}...refs/pr/{n}")
        if rc != 0 or not diff.strip():
            return None
        p = subprocess.run("git patch-id --stable", shell=True,
                           input=diff.encode(), capture_output=True)
        if p.returncode != 0:
            return None
        parts = p.stdout.decode("utf-8", "replace").split()
        return parts[0] if parts else None

    groups = defaultdict(list)
    for line in open(args.identity_output):
        m = RE.match(line.strip())
        if m:
            groups[m.group(2)].append(int(m.group(1)))

    dupes = {k: v for k, v in groups.items() if len(v) > 1}
    print(f"{args.repo}  tip-commit duplicate groups: {len(dupes)}  "
          f"({'APPLY' if args.apply else 'DRY RUN'})")
    print("NOTE: a shared tip commit is NOT a shared PR. Each group is now")
    print("re-checked against its FULL BRANCH diff before anything is closed.\n")

    closed = []
    for pid, nums in dupes.items():
        # re-group by full-branch diff
        by_branch = defaultdict(list)
        for n in nums:
            bp = branch_patch_id(n)
            if bp:
                by_branch[bp].append(n)
        real = {k: v for k, v in by_branch.items() if len(v) > 1}
        if not real:
            print(f"  group {pid}: {sorted(nums)} — tip commits match but branch "
                  f"diffs DIFFER. Not duplicates. Keeping all.")
            for n in sorted(nums):
                print(f"    KEEP #{n} (branch diff {branch_patch_id(n)[:12]})")
            continue
        for bpid, bn in real.items():
            dated = []
            for n in bn:
                rc, out = run("git", "-C", args.worktree, "log", "-1",
                              "--format=%ct", f"refs/pr/{n}")
                ts = int(out.strip()) if rc == 0 and out.strip() else 0
                dated.append((ts, n))
            dated.sort(reverse=True)
            keep = dated[0][1]
            print(f"\n  group {pid} / branch {bpid[:12]}: {sorted(bn)} -> keep #{keep}")
            for _ts, n in dated[1:]:
                body = (
                    f"Closing as a **duplicate** — this PR carries the same "
                    f"full-branch diff as #{keep} (`git patch-id --stable` over "
                    f"the branch diff is identical: `{bpid}`).\n\n"
                    f"Both cannot be needed, and #{keep} is the most recent. All "
                    f"discussion and follow-up belong there.\n\n"
                    f"If this one has context #{keep} lacks, add it to #{keep} "
                    f"rather than keeping two copies — two wordings of one change "
                    f"drift, and then one of them is wrong."
                )
                if not args.apply:
                    print(f"    WOULD CLOSE #{n} (duplicate of #{keep})")
                    continue
                rc, out = run("gh", "pr", "comment", str(n), "--repo", args.repo,
                              "--body", body)
                if rc != 0:
                    print(f"    COMMENT FAILED #{n}: {out[:100]}")
                    continue
                rc2, _ = run("gh", "pr", "close", str(n), "--repo", args.repo)
                if rc2 == 0:
                    closed.append(n)
                    print(f"    CLOSED #{n} (duplicate of #{keep})")
                else:
                    print(f"    COMMENT OK but CLOSE FAILED #{n}")

    print(f"\nclosed {len(closed)}: {closed}")


if __name__ == "__main__":
    main()
