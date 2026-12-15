# Merge-result gate — BLOCKED / containment only

`scripts/land-test.sh` is **not a usable verification runner**. Every invocation
exits 2 with a safety refusal on stderr and no verdict on stdout. It does not
parse arguments, inspect repositories, run git, execute gates, or create logs.
There is no bypass option. Do not interpret this exit as a PR test failure.

## Why it is disabled

The previous runner detached the caller's HEAD, reset tracked/staged work and
cleaned untracked files in the caller's checkout. The restore trap was installed
after the baseline gate and did not restore the caller's original branch or
work. Predictable `/tmp` log paths were unsafe. Grep-based classification could
accept a blank line as GREEN. Stale refs were not validated and missing PR refs
could be reported as conflicts. A passing historical suite did not establish
caller safety or trustworthy verdicts.

Containment removes that implementation rather than putting an optional guard
in front of it. This change does not implement a replacement or certify any PR
as ready to merge.

## Current tests

`python3 -m pytest tests -q` exercises the refusal contract in disposable tiny
repositories, with an attached branch, staged and unstaged tracked changes, and
an untracked sentinel. Byte snapshots include files, index, HEAD and refs.
Command sentinels detect attempted git/shell/API subprocesses; a gate sentinel
must never be written. The invocation receives a minimal environment with no
inherited API credentials, shell startup configuration or user Git settings.
Valid, missing, malformed and attempted-bypass arguments all refuse identically.

The regression was observed RED against the old entrypoint: the valid case
attempted git, and the other cases lacked the unconditional safety refusal.
The git sentinel stopped execution before destructive operations or predictable
log writes. This is a containment regression, not a destructive end-to-end
reproduction and not evidence for a new merge-result runner.

`python3 tests/test_exact_landed.py` is a separate standalone existing check.

## Archived rationale (not executable tests or current feature claims)

The former `tests/test_land_test.py` feature tests were removed. They exercised
additive/failed/conflicting merges, empty output, broken baseline environments,
missing gate tools and missing refs. Their restore assertion only compared
commit IDs, not branch attachment or dirty caller state. Retaining those tests
as active GREEN/RED verdict contracts would falsely imply the disabled runner
still supports them. Historical code and tests remain in Git history, not as
an executable alternate entrypoint.

Merge-result verification is still necessary: a PR passing on its old base can
fail after merging with a newer target (for example duplicate declarations).
Historical installer measurements motivated this work but are not current
readiness evidence. A baseline failure, flaky test, infrastructure failure or
missing input cannot establish that a PR is defective; repeated failures alone
do not prove attribution either.

## Required redesign before re-enabling (not implemented here)

- Own a uniquely allocated isolated checkout/worktree and cleanup only owned
  resources; never detach/reset/clean or otherwise mutate the caller.
- Validate canonical target and PR identities, freshness and complete pinned
  SHAs before judging anything; distinguish missing inputs from conflicts.
- Install cleanup before fallible work and use private unpredictable log paths.
- Define structured, explicit gate evidence; blank output or substring matches
  must never imply success. Preserve baseline, conflict, failed, unavailable and
  unverified outcomes separately with target/head/merge provenance.
- Test dirty caller preservation, early failures, signals, concurrent runs,
  missing/stale refs and dishonest/empty gate output before independent review.

Until that work is reviewed and verified, this entrypoint stays disabled.
