#!/usr/bin/env python3
"""Close PRs whose commit is provably already on the target (patch-id proof).

Stronger than line counting: if the PR's diff already exists on the target as a
commit, the PR cannot hold unique work regardless of what a line comparison says
about superseded files.

SAFETY STOP: --apply is disabled pending independent full-PR audit.
The historical claims below/above are untrusted; dry-run is heuristic only.

Input: the output of commit-identity.py (lines containing 'MERGED AS <sha>').
"""
import argparse
import re
import subprocess
import sys
import time

MERGED_RE = re.compile(r"^#(\d+)\s+MERGED AS ([0-9a-f]{7,40})")


def run(*a):
    r = subprocess.run(a, capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("identity_output")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--apply", action="store_true",
                    help="disabled pending independent full-PR audit")
    args = ap.parse_args()
    if args.apply:
        ap.error("--apply disabled pending an independent full-PR audit; "
                 "historical matches are not proof of current PR equivalence")
    print("WARNING: unaudited heuristic output only; not authorization to close PRs.")

    hits = []
    for line in open(args.identity_output):
        m = MERGED_RE.match(line.strip())
        if m:
            hits.append((int(m.group(1)), m.group(2)))

    print(f"{args.repo}  patch-id-merged: {len(hits)}  "
          f"({'APPLY' if args.apply else 'DRY RUN'})")

    closed = []
    for n, sha in hits:
        rc, state = run("gh", "pr", "view", str(n), "--repo", args.repo,
                        "--json", "state", "--jq", ".state")
        if rc != 0:
            print(f"  SKIP #{n}: cannot read state")
            continue
        if state.strip() != "OPEN":
            print(f"  SKIP #{n}: already {state.strip()}")
            continue

        body = (
            f"Closing as superseded — **proven by commit identity, not by a text "
            f"comparison**.\n\n"
            f"Every change in this PR already exists on the target branch as "
            f"commit `{sha}`. A stable `git patch-id` of the PR's diff matches "
            f"that commit exactly, which means the diff landed — possibly "
            f"squashed or reworded, but with identical content.\n\n"
            f"**Nothing is lost.** Commit identity is stronger evidence than "
            f"counting matching lines: a line-level comparison over a file that "
            f"has since been revised reports lines as \"missing\" when they are "
            f"simply the older revision, and that is the trap this check exists "
            f"to avoid.\n\n"
            f"Reproduce:\n"
            f"```\n"
            f"git patch-id --stable < <(git show <pr-head> --format=)\n"
            f"# compare against the patch-id of {sha}\n"
            f"```\n\n"
            f"If you believe something here is genuinely absent from the target, "
            f"quote the specific line and I will diff exactly that line."
        )
        if not args.apply:
            print(f"  WOULD CLOSE #{n} (merged as {sha[:10]})")
            continue
        rc, out = run("gh", "pr", "comment", str(n), "--repo", args.repo,
                      "--body", body)
        if rc != 0:
            print(f"  COMMENT FAILED #{n}: {out[:120]} — NOT closing")
            continue
        rc2, err2 = run("gh", "pr", "close", str(n), "--repo", args.repo)
        if rc2 != 0:
            # Retry once: a transient 502/502-level failure is not a refusal, and
            # a PR left half-done (commented, still open) is worse than a retry.
            time.sleep(2)
            rc2, err2 = run("gh", "pr", "close", str(n), "--repo", args.repo)
        if rc2 == 0:
            closed.append(n)
            print(f"  CLOSED #{n} (merged as {sha[:10]})")
        else:
            print(f"  COMMENT OK but CLOSE FAILED #{n} after retry: {err2[:120]}")
            print(f"    -> still open; re-run this script to finish it")

    print(f"\nclosed {len(closed)}: {closed}")


if __name__ == "__main__":
    main()
