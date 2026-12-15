# Closure containment report

## Continuation: retraction and exact-head CI

Fetched live PR #1: OPEN at `29f312be584961310266d4fe890879ed12f0d1b4`;
main was `001d71c8` (short prefix). Merged current main into the existing
feature branch without rewriting history. The supplied worktree's `.git` link
was broken, so work used a fresh clone at
`~/worktrees/pr-contain-unsafe-closures-continuation`. No operations were run
in the original dirty scratch checkout and no attempt was made to repair it.

Corrected `docs/closure-audit-2026-12-12.md`: withdrew the unsupported zero-loss /
38-justified conclusion; marked the 39-case scan heuristic only; documented
merge-commit omission and historical-blob limits; kept #416 scoped evidence
separate; corrected #149/#150 to five/seven paths, not salvage commit ranges.
No new scanner or balloon PR mutation was made. The scanner inherited from
current main remains unmodified and is not certified by this change.

Added `.github/workflows/containment.yml` for PRs and main/feature pushes. It
explicitly checks out the PR head SHA, runs the actual CLI containment suite
and legacy helper cases, with read-only repository permission. A workflow
being present is not evidence that hosted CI passed; read the exact-head run.

Local verification after integrating main: `python3 -m unittest discover -s
 tests -v` passed three tests / nine actual CLI scenarios; `python3
 tests/test_exact_landed.py` passed three legacy copied-helper cases (not
production equivalence proof). `git diff --check` passed. All three guarded
scripts are byte-identical to PR head `29f312b`.

Coverage.py 7.17.2 with subprocess instrumentation reran the actual containment
suite successfully. All six outgoing arcs of the three early `if args.apply`
guards were exercised (both outcomes for each guard). Across those three
complete CLI files only: 166/216 statements (76.9%), 57/94 branches (60.6%),
223/310 combined (71.9%, displayed 72%). Per-file combined coverage: 64%, 73%,
76%. This is NOT overall repository coverage or an 80% claim. The parent test
runner emitted a no-data warning because the configured source was scripts;
combined subprocess data recorded real executed CLI lines and branches.
Raw JSON: manager scratch `containment-coverage.json`; configuration:
`containment-coverage.rc`. Neither is committed.

Remaining gate: independent cross-family source review is still missing;
a narrow supplied-diff approval does not satisfy it. Keep DEFER: no merge and
no write re-enablement. A full historical preservation audit remains separate.

## Prior milestone record (historical, not a fresh audit)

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
