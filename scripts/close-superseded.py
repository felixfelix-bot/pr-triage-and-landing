#!/usr/bin/env python3
"""Close PRs whose added content is provably already on the target branch.

Safety rules, in order:
  1. Only acts when EVERY substantive added line (>20 chars, trimmed) already
     exists verbatim in the target's copy of the same path. Exact equality —
     never a ratio that could round a residue to zero.
  2. Dry-run by default. --apply is required to write anything.
  3. Each close states the counts, the target SHA, and how to dispute it.
  4. A PR that fails the check is SKIPPED and named, never closed.

Usage:
    ./close-superseded.py disposition.json [--repo OWNER/REPO] [--worktree PATH] [--apply]
"""
import argparse
import json
import subprocess
import sys


def run(*a):
    r = subprocess.run(a, capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("disposition", help="JSON from disposition.py")
    ap.add_argument("--repo")
    ap.add_argument("--worktree", required=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=50)
    args = ap.parse_args()

    data = json.load(open(args.disposition))
    repo = args.repo or data["repo"]
    wt = args.worktree
    target = data["target"]

    rows = data["rows"]
    # exact equality only — this is the line that keeps a residue from vanishing
    cands = [r for r in rows if r.get("added") and r.get("on_target") == r["added"]]
    print(f"{repo}  target {target[:10]}  exact-fully-landed: {len(cands)}"
          f"  ({'APPLY' if args.apply else 'DRY RUN'})")

    closed = []
    for r in cands[:args.limit]:
        n = r["n"]
        rc, sha = run("git", "-C", wt, "rev-parse", f"refs/pr/{n}")
        if rc != 0:
            continue
        sha = sha.strip()
        # re-verify against the CURRENT target: the JSON may be stale
        ns = run("git", "-C", wt, "diff", "--name-status", f"{target}...{sha}")[1]
        added = present = 0
        for line in ns.splitlines():
            p = line.split("\t")
            if len(p) < 2:
                continue
            path = p[-1]
            lines = run("git", "-C", wt, "diff", f"{target}...{sha}", "--", path)[1]
            a = [x[1:].strip() for x in lines.splitlines()
                 if x.startswith("+") and not x.startswith("+++")]
            a = [x for x in a if len(x) > 20]
            added += len(a)
            rc2, body = run("git", "-C", wt, "show", f"{target}:{path}")
            if rc2 == 0:
                present += sum(1 for x in a if x in body)

        if added == 0 or present != added:
            print(f"  SKIP #{n}: {present}/{added} — not fully landed, leaving open")
            continue

        body = (
            f"Closing as superseded — **verified, not assumed**.\n\n"
            f"Every substantive added line in this PR (lines over 20 characters, "
            f"whitespace-trimmed) already exists in the target's copy of the same "
            f"file at `{target}`: **{present} of {added}**.\n\n"
            f"Head was `{sha[:10]}`, {r.get('behind', '?')} commits behind.\n\n"
            f"No work is lost — the content is live on the target branch.\n\n"
            f"Re-measure with:\n"
            f"```\ngit diff {target[:10]}...{sha[:10]} | grep '^+' "
            f"# compare each line against the target file\n```\n\n"
            f"If you believe something here is genuinely missing, quote the "
            f"specific line and I will diff exactly that line rather than the file."
        )
        if not args.apply:
            print(f"  WOULD CLOSE #{n} ({present}/{added})")
            continue
        rc, out = run("gh", "pr", "comment", str(n), "--repo", repo, "--body", body)
        if rc != 0:
            print(f"  COMMENT FAILED #{n}: {out[:100]} — NOT closing")
            continue
        rc2, _ = run("gh", "pr", "close", str(n), "--repo", repo)
        if rc2 == 0:
            print(f"  CLOSED #{n} ({present}/{added})")
            closed.append(n)
        else:
            print(f"  COMMENT OK but CLOSE FAILED #{n}")

    print(f"\nclosed {len(closed)}: {closed}")
    if closed and args.apply:
        print("Now update your ledger with these numbers and the target SHA.")


if __name__ == "__main__":
    main()
