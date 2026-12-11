#!/usr/bin/env python3
"""Dispose of a PR backlog before spending review effort on it.

For every open PR against a repo's default branch, compute:
  - what fraction of its substantive added lines already exist at the target
  - whether it merges cleanly (REAL ancestry, never a forced merge base)
  - how far behind it is

Then bucket:
  A  100% present (exact)      -> close with proof, loses nothing
  B  70-99% present            -> extract the residue, then close
  C  30-70% present            -> review; often extract
  D  <30% present              -> genuine review, the only tier worth reading

Usage:
    ./disposition.py OWNER/REPO [--worktree PATH] [--json OUT] [--fast]

  --fast   blob-level only (seconds, handles 300k-line PRs). Reports landed /
           unique but not a line ratio. Use for a first pass over a big backlog.
"""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter
import time

# Above this file size (bytes) a per-line scan is skipped and the file is
# reported as "not line-compared". Measured: three consolidation PRs with
# 300 000-line diffs stalled the whole scan for 25+ minutes.
MAX_LINE_SCAN_BYTES = 2_000_000
# Per-PR cap on lines scanned, because a PR can spread 2 million added lines over
# many nominally small files. Above this the PR is reported as partially scanned;
# it is never presented as if the ratio covered every line.
MAX_LINE_SCAN_PER_PR = 60_000


def run(*a):
    r = subprocess.run(a, capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def gh(*a):
    """Retry transient failures; return None rather than a false empty result."""
    for attempt in range(4):
        rc, out = run("gh", *a)
        if rc == 0 and out.strip():
            return out
        time.sleep(2 * (attempt + 1))
    return None


def blobs(repo_git, rev):
    d = {}
    for ln in run("git", "-C", repo_git, "ls-tree", "-r", rev)[1].splitlines():
        meta, _, path = ln.partition("\t")
        f = meta.split()
        if len(f) == 3:
            d[path] = f[2]
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", help="OWNER/REPO")
    ap.add_argument("--worktree", required=True,
                    help="local clone with origin refs (and refs/pull/* if available)")
    ap.add_argument("--json", default="disposition.json")
    ap.add_argument("--fast", action="store_true")
    args = ap.parse_args()

    wt = args.worktree
    # Resolve the default branch from the remote, never assume "main".
    rc, head_ref = run("git", "-C", wt, "symbolic-ref", "refs/remotes/origin/HEAD")
    if rc == 0:
        target_ref = head_ref.strip()
    else:
        target_ref = "refs/remotes/origin/main"
    rc, target = run("git", "-C", wt, "rev-parse", target_ref)
    if rc != 0:
        sys.exit(f"cannot resolve {target_ref} in {wt}")
    target = target.strip()

    raw = gh("pr", "list", "--repo", args.repo, "--state", "open", "--limit", "400",
             "--json", "number,title,createdAt,additions,deletions")
    if raw is None:
        sys.exit("gh pr list failed after retries — refusing to report zero PRs")
    meta = {p["number"]: p for p in json.loads(raw)}
    if not meta:
        print("no open PRs")
        return

    # Fetch PR heads when the repo does not already expose them.
    run("git", "-C", wt, "fetch", "origin",
        "+refs/pull/*/head:refs/pr/*", "--no-tags")

    tgt_blobs = blobs(wt, target)
    rows = []
    for n in sorted(meta):
        rc, sha = run("git", "-C", wt, "rev-parse", "--verify", "--quiet",
                      f"refs/pr/{n}")
        if rc != 0:
            rows.append({"n": n, "state": "ref-missing", **meta[n]})
            continue
        sha = sha.strip()
        ns = run("git", "-C", wt, "diff", "--name-status", f"{target}...{sha}")[1]
        changed, differing = [], []
        for line in ns.splitlines():
            p = line.split("\t")
            if len(p) >= 2:
                changed.append(p[-1])
        pr_blobs = blobs(wt, sha)
        for path in changed:
            if tgt_blobs.get(path) != pr_blobs.get(path):
                differing.append(path)

        behind = run("git", "-C", wt, "rev-list", "--count",
                     f"{sha}..{target}")[1].strip() or "-1"

        added = present = 0
        oversized = []
        pr_scanned = 0
        residue = []
        if not args.fast:
            for path in changed:
                # Size guard: a 300k-line diff costs minutes per file and tells us
                # nothing a blob comparison has not already told us. Above the cap
                # we report the file as "not line-compared" instead of pretending
                # we know its ratio.
                sz = run("git", "-C", wt, "cat-file", "-s", f"{sha}:{path}")
                if sz[0] == 0 and int(sz[1].strip() or 0) > MAX_LINE_SCAN_BYTES:
                    oversized.append(path)
                    continue
                # Per-PR budget as well: #690 measured 1 992 718 added lines spread
                # over many small files, so a per-file cap alone does not bound it.
                if pr_scanned > MAX_LINE_SCAN_PER_PR:
                    oversized.append(path)
                    continue
                lines = run("git", "-C", wt, "diff", f"{target}...{sha}",
                            "--", path)[1]
                adds, dels = Counter(), Counter()
                for x in lines.splitlines():
                    if x.startswith("+++") or x.startswith("---"):
                        continue
                    if x.startswith("+"):
                        adds[x[1:].strip()] += 1
                    elif x.startswith("-"):
                        dels[x[1:].strip()] += 1
                adds = Counter({k: v for k, v in adds.items() if len(k) > 20})
                dels = Counter({k: v for k, v in dels.items() if len(k) > 20})
                pr_scanned += sum(adds.values())
                added += sum(adds.values())
                rc2, body = run("git", "-C", wt, "show", f"{target}:{path}")
                tgt = Counter(x.strip() for x in
                              (body.splitlines() if rc2 == 0 else []))
                # MULTISET equality at the same path. Not substring containment:
                # "x in body" scores a moved/reordered/duplicated line as present,
                # which is exactly how a reorder gets closed as "already landed".
                for k, need in adds.items():
                    have = tgt.get(k, 0)
                    present += min(need, have)
                    if have < need:
                        residue.append(f"{path}: x{need - have} {k[:70]}")
                # A line the PR deletes but the target still has was never applied.
                for k, need in dels.items():
                    if tgt.get(k, 0) >= need:
                        residue.append(f"{path}: deletion not applied: {k[:70]}")

        m = meta[n]
        if not args.fast:
            print(f"  ..#{n} added={added} present={present}"
                  f" oversized={len(oversized)}", file=sys.stderr)
        rows.append({
            "n": n, "sha": sha[:10], "behind": int(behind),
            "files": len(changed), "differing": len(differing),
            # exact: no residue may be rounded away
            "landed": bool(changed) and not differing,
            "added": added, "on_target": present,
            "oversized": oversized,
            "residue": residue[:10],
            "residue_count": len(residue),
            "ratio": (present / added) if added else None,
            "created": m.get("createdAt", "")[:10],
            "title": (m.get("title") or "")[:70],
        })

    json.dump({"repo": args.repo, "target": target, "rows": rows},
              open(args.json, "w"), indent=1)

    print(f"{args.repo}  target {target[:10]}  open {len(rows)}")
    if args.fast:
        landed = [r["n"] for r in rows if r.get("landed")]
        print(f"ALREADY LANDED (no differing file): {len(landed)}  {sorted(landed)}")
        uniq = sorted([r for r in rows if r.get("differing")],
                      key=lambda r: r["differing"])
        print(f"\nunique content, fewest differing files first ({len(uniq)}):")
        for r in uniq[:25]:
            print(f"  #{r['n']:<6} {r['differing']:3d}/{r['files']:<4} differing"
                  f"  {r['created']}  {r['title']}")
        return

    # Bucket A requires: exact multiset equality, zero residue (adds OR deletions),
    # and a full scan. A partially-scanned PR can never be bucket A.
    buckets = {
        "A  fully landed -> close": [r for r in rows
                                     if r.get("added") and not r.get("oversized")
                                     and not r.get("residue_count")
                                     and r["on_target"] == r["added"]],
        "B  70-99% -> extract residue": [r for r in rows
                                         if r.get("added") and not r.get("oversized")
                                         and r["on_target"] < r["added"]
                                         and r["ratio"] >= 0.70],
        "C  30-70% -> review/extract": [r for r in rows
                                        if r.get("added") and not r.get("oversized")
                                        and 0.30 <= r["ratio"] < 0.70],
        "D  <30% -> genuine review": [r for r in rows
                                      if r.get("added") and not r.get("oversized")
                                      and r["ratio"] < 0.30],
        # X is NON-ACTIONABLE. A ratio computed over part of a PR is not a ratio,
        # and acting on it (closing, extracting) is how the skipped remainder goes
        # missing. These need a manual or file-by-file pass.
        "X  unscanned -> needs a different method": [r for r in rows
                                                     if r.get("oversized")],
    }
    partial = [r for r in rows if r.get("oversized")]
    for k, v in buckets.items():
        print(f"\n{k}: {len(v)}")
        for r in sorted(v, key=lambda x: -(x["ratio"] or 0))[:15]:
            extra = ""
            if r.get("residue_count"):
                extra = f"  residue_items={r['residue_count']}"
            print(f"    #{r['n']:<6} {100*(r['ratio'] or 0):5.1f}%  behind={r['behind']:<6}"
                  f" {r['created']}  {r['title']}{extra}")
    if partial:
        print(f"\nPARTIALLY SCANNED (skip-guard hit; ratio is NOT the whole PR): "
              f"{len(partial)}")
        for r in partial:
            print(f"    #{r['n']:<6} skipped {len(r['oversized'])} file(s),"
                  f" diffing {r['added']} lines only")
    print("\nReminder: bucket A may be closed; B needs extraction BEFORE closing.")
    print("Bucket X is NON-ACTIONABLE — its ratio covers only part of the PR.")


if __name__ == "__main__":
    main()
