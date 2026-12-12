# Closure containment report

## Scope

Based on published main `f6e4366`. All three closure/dedupe CLIs now reject
`--apply` with argparse exit status 2 immediately after argument parsing, before
input reads or subprocess calls. There is no override. Default dry-run remains
available with an explicit untrusted-heuristic warning. README and AGENTS safety
stops supersede historical closure instructions and claims throughout the docs.
No equivalence algorithm was redesigned or certified.

## Observed TDD evidence

Before implementation, `python3 -m unittest discover -s tests -p
test_closure_containment.py -v` reported `Ran 3 tests` and `FAILED (failures=6)`.
All three real CLI entrypoints reached the recording gh stub's comment/close
commands with convincing candidates; all three missing-input cases lacked the
required audit refusal. The dry-run test passed before the fix.

After implementation, `python3 -m unittest discover -s tests -v` reported
`Ran 3 tests` and `OK`: nine CLI scenarios (three per script), comprising
convincing candidates with --apply, missing input with --apply, and default
dry-run candidates. Apply tests assert nonzero status, explicit audit diagnostic,
and zero gh calls. Dry-run tests assert successful candidate processing and only
read calls. Git fixtures are real local commits; gh is a recording executable,
not the network CLI. Tests execute scripts via subprocess, not copied logic.

`python3 tests/test_exact_landed.py` also reported `3 cases, all pass`;
those legacy copied-helper tests do NOT establish production PR equivalence.
`git diff --check` passed. No percentage/branch coverage was measured; no live
GitHub closure integration, lab, backlog scan, independent audit, or CI run was
performed. Historical counts and prior closure claims remain unaudited.

## Preservation and remaining work

Original scratch checkout had dirty `scripts/commit-identity.py` and
`scripts/stale-residue.py`; neither was modified or carried into this worktree.
No PR closures, reopens, merges, branch deletion, force push, or lab use.
Containment must be reviewed/merged separately to protect published main;
independent full-PR audit and any future re-enablement are outside this PR.
