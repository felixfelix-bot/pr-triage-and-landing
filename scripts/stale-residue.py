#!/usr/bin/env python3
"""Classify unique residue as NEW work or STALE text.

The extraction method assumed any line not on the target is valuable. Measured:
several bucket-B PRs hold lines that are the *older* wording of something the
target has since refined or decided ("PROPOSED — awaiting operator decision" vs
"ACCEPTED — operator decision 2026-11-03").

Applying those would revert a decision. So residue needs a second question:
is it absent because it was never applied, or because it was SUPERSEDED?

Heuristic, printed with every verdict so it can be argued with:
  for each residue line, find the best-matching target line in the same file
  (difflib ratio >= 0.60). If a close match exists, the residue is likely an
  older/newer wording of it -> report STALE-CANDIDATE with both texts.
  No close match -> NEW (genuinely absent).

Usage: stale-residue.py disposition.json --worktree PATH [--limit N]
"""
import argparse
import json
import subprocess
import sys
from collections import Counter
from difflib import SequenceMatcher

# Above this many lines in the target file, skip the similarity comparison.
# 20k was still too slow: measured, stalled at 33/43 PRs for >5 min. A 1500-line
# cap keeps the worst case under ~10s per file and classifies large files as
# UNKNOWN instead of pretending the scan will finish.
MAX_COMPARE_LINES = 1500


def run(*a):
    r = subprocess.run(a, capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("disposition")
    ap.add_argument("--worktree", required=True)
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--threshold", type=float, default=0.60)
    args = ap.parse_args()

    d = json.load(open(args.disposition))
    target = d["target"]
    B = [r for r in d["rows"]
         if r.get("added") and not r.get("oversized")
         and r["on_target"] < r["added"] and (r["ratio"] or 0) >= 0.70]
    B.sort(key=lambda r: r["residue_count"])
    print(f"bucket B: {len(B)}  threshold={args.threshold}\n")

    for r in B[:args.limit]:
        n = r["n"]
        rc, sha = run("git", "-C", args.worktree, "rev-parse", f"refs/pr/{n}")
        if rc != 0:
            continue
        sha = sha.strip()
        ns = run("git", "-C", args.worktree, "diff", "--name-status",
                 f"{target}...{sha}")[1]
        stale = new = unknown = 0
        findings = []
        for line in ns.splitlines():
            p = line.split("\t")
            if len(p) < 2:
                continue
            path = p[-1]
            diff = run("git", "-C", args.worktree, "diff",
                       f"{target}...{sha}", "--", path)[1]
            adds = Counter()
            for x in diff.splitlines():
                if x.startswith("+++") or x.startswith("---"):
                    continue
                if x.startswith("+"):
                    adds[x[1:].strip()] += 1
            adds = Counter({k: v for k, v in adds.items() if len(k) > 20})
            rc2, body = run("git", "-C", args.worktree, "show", f"{target}:{path}")
            tlines = [x.strip() for x in (body.splitlines() if rc2 == 0 else [])]
            tcnt = Counter(tlines)
            # Cap the comparison: SequenceMatcher against every line of a large
            # file is O(residue x file_lines) and stalled the scan at 34/43 PRs.
            # Above the cap the verdict is "unknown", never "new" — an
            # unclassified line must not default to "extract it".
            capped = len(tlines) > MAX_COMPARE_LINES
            for k, need in adds.items():
                if tcnt.get(k, 0) >= need:
                    continue
                if capped:
                    unknown += 1
                    findings.append(("UNKNOWN", path, k, None, 0.0))
                    continue
                best, score = None, 0.0
                for t in tlines:
                    s = SequenceMatcher(None, k, t).ratio()
                    if s > score:
                        best, score = t, s
                if score >= args.threshold:
                    stale += 1
                    findings.append(("STALE", path, k, best, score))
                else:
                    new += 1
                    findings.append(("NEW", path, k, None, score))

        if unknown:
            verdict = "PARTLY UNCLASSIFIED (large file; do not extract blind)"
        elif new == 0:
            verdict = "STALE-ONLY (close, do not extract)"
        elif stale:
            verdict = "MIXED"
        else:
            verdict = "NEW WORK (extract)"
        print(f"#{n}  new={new}  stale={stale}  unknown={unknown}  -> {verdict}")
        for kind, path, a, b, s in findings[:4]:
            if kind == "UNKNOWN":
                print(f"    UNKLN {path}: {a[:100]}")
            elif kind == "NEW":
                print(f"    NEW   {path}: {a[:100]}")
            else:
                print(f"    STALE {path} ({s:.2f})")
                print(f"          PR : {a[:100]}")
                print(f"          TGT: {b[:100]}")
        print()
    print("STALE means: absent from the target because it was SUPERSEDED, not")
    print("because it was never applied. Extracting it would revert a decision.")


if __name__ == "__main__":
    main()
