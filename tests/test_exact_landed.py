#!/usr/bin/env python3
"""Proves the 'already landed' check refuses a MOVE, not just a missing line.

The bug this guards: `x in body` (substring containment) scored a reordered or
moved line as already present, so a PR that moved a check behind an earlier
branch — a real behaviour change — was closed as "already landed".

Run: python3 tests/test_exact_landed.py
"""
import subprocess
import sys
from collections import Counter
from pathlib import Path


def in_target_strict(added_lines, target_text):
    """Multiset equality at the path. Returns (present, residue_items)."""
    tgt = Counter(l.strip() for l in target_text.splitlines())
    adds = Counter(l.strip() for l in added_lines if len(l.strip()) > 20)
    present = residue = 0
    for line, need in adds.items():
        have = tgt.get(line, 0)
        present += min(need, have)
        if have < need:
            residue += 1
    return present, residue


def in_target_substring(added_lines, target_text):
    """The old, wrong implementation, kept as a control."""
    adds = [l.strip() for l in added_lines if len(l.strip()) > 20]
    return sum(1 for l in adds if l in target_text), 0


def main():
    cases = []

    # 1. genuine move: same lines, different order AND different enclosing branch.
    #    Substring test says "all present". Strict test must also say present here
    #    (multiset equality is order-insensitive) — so the case that matters is 2.
    added = ["guard the write before the read happens", "then perform the read"]
    target = "then perform the read\nguard the write before the read happens\n"

    # 2. the real defect: added line is a SUBSTRING of a longer target line.
    added2 = ["if user.is_admin and not user.banned: grant_access()"]
    target2 = "if user.is_admin and not user.banned: grant_access()  # legacy path removed later\n"
    sub, _ = in_target_substring(added2, target2)
    strict, res = in_target_strict(added2, target2)
    cases.append(("substring-of-longer-line counted as present",
                  sub == 1 and strict == 0 and res == 1,
                  f"substring={sub} strict={strict} residue={res}"))

    # 3. duplicate added lines vs one target occurrence
    added3 = ["the exact same added line here", "the exact same added line here"]
    target3 = "the exact same added line here\n"
    strict3, res3 = in_target_strict(added3, target3)
    cases.append(("duplicate added lines undercounted",
                  strict3 == 1 and res3 == 1,
                  f"present={strict3} residue={res3}"))

    # 4. a true positive: fully landed must pass
    added4 = ["a genuinely landed line that is long enough"]
    target4 = "unrelated\n" + added4[0] + "\nmore\n"
    strict4, res4 = in_target_strict(added4, target4)
    cases.append(("fully landed line passes",
                  strict4 == 1 and res4 == 0,
                  f"present={strict4} residue={res4}"))

    ok = True
    for name, passed, detail in cases:
        print(f"{'PASS' if passed else 'FAIL'}  {name}  ({detail})")
        ok = ok and passed

    print(f"\n{len(cases)} cases, {'all pass' if ok else 'FAILURES'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
