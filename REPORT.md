# Closure containment report

## Test-only follow-up: reachable read-only CLI coverage

Verified local HEAD, remote feature branch and live PR #1 head were all
`ffab627571f7102f953170606a87eb0323de490c` before edits; both exact-head
containment checks were SUCCESS. This milestone changes only this report and
`tests/test_closure_containment.py`; production scripts and safety guards are
unchanged. No original scratch checkout, balloon PR, or live GitHub write path
was exercised. No merges or write re-enablement; disposition remains DEFER.

Added real-subprocess tests for `--app` refusal before input reads, missing
inputs/required arguments, unknown options, invalid JSON/integer arguments,
failed/closed PR state reads, empty candidate sets, limits, missing Git refs,
absent/short content, unapplied deletion and distinct full-branch diffs. The
recording offline gh executable now rejects every command other than pr view.
The dedupe missing-ref case documents an existing read-only TypeError from
slicing a None patch-id; it is not fixed or endorsed as correct behavior.
No production helper was copied and no guard was bypassed. Test-first RED is
not applicable to this characterization-only change: no new behavior was added.

Verification: `python3 -m unittest discover -s tests -v` passed **13 tests**;
`python3 tests/test_exact_landed.py` passed its **3 legacy copied-helper cases**
(not production equivalence evidence); `git diff --check` passed. The same 13
CLI tests passed again under Coverage.py 7.17.2 subprocess instrumentation.
A fresh-context diff reviewer returned APPROVED; model-family independence
was not verified, so this does not discharge the independent cross-family gate.

Coverage denominator is the **complete three guarded CLI files**, not the whole
repository. Statements: **182/216 (84.26%)**; branches: **70/94 (74.47%)**;
combined: **252/310 (81.29%)**, up from 223/310 (71.94%). Per-file combined:
close-by-commit-identity 54/75 (72.00%), close-superseded 102/122 (83.61%),
dedupe-by-patch-id 96/113 (84.96%). The combined 80% target is met, not a
per-file or branch-only 80% target. **Zero excluded lines**; no omit or partial
branch exclusions were added. Dormant write blocks remain in the denominator
and unexecuted: identity lines 82–98, superseded 115–124 and 128, dedupe
111–121. Other uncovered lines: superseded 68 (malformed name-status record),
dedupe 56 (patch-id subprocess failure). Missing branches also include all
three module-import exits and superseded's absent-deletion outcome. Both
outcomes of all three early apply guards remain covered.

Reproduction configuration (outside repository):
`~/.hermes/profiles/manager/cache/scratch/containment-followup.rc`; raw JSON:
`containment-followup.json` in that directory. Config sets `branch=True`,
`parallel=True`, `patch=subprocess`, source to this worktree's scripts,
report include to the three complete CLIs and an empty `exclude_lines`.
Commands: set `COVERAGE_RCFILE` to that config; `python3 -m coverage erase`;
`python3 -m coverage run -m unittest discover -s tests -p test_closure_containment.py -v`;
`python3 -m coverage combine`; `python3 -m coverage report -m`; `python3 -m coverage json`.
The parent runner's no-data warning is expected: source is scripts, while
combined child-process data records the actual CLIs. Hosted CI for this new
milestone must be checked at its pushed SHA, not inferred from the previous head.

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
