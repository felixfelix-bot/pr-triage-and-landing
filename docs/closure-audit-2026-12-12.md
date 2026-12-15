# Closure scan — 2026-12-12 (not a completed audit)

## Retraction and safety stop

The conclusion published in `001d71c8`, **"38 of 39 justified, 1 duplicate,
0 lost"**, is withdrawn as unsupported. The 39-case scan was heuristic only,
not an independent completed full-PR audit. It establishes neither that all
closures were justified nor that no work was lost. All three closure/dedupe
CLIs remain disabled for `--apply`, with no override; read-only classifications
are not authorization to close PRs manually.

## What the scan actually recorded

The earlier scan reported 34 "ALL-LANDED" labels, four "landed then
superseded" labels, and one proposed duplicate (#404/#420). These are historical
scanner outputs, **not verified closure verdicts**. In particular:

- `git cherry` compares patches of non-merge commits and skips merge commits.
  An empty unmatched set cannot establish preservation of the whole PR,
  including merge-resolution changes. It is not a first-parent-only audit.
  Squash/restructured changes can also produce unmatched patches without loss.
- Current per-path blob equality is scoped evidence about those paths at the
  compared revisions, not by itself a complete accounting of PR intent,
  deletions, metadata, or behavior.
- Finding a PR blob somewhere in target path history proves historical presence
  only. Later reverts or replacements may remove the intended behavior. It does
  not prove current intent or preservation, nor legitimate supersession.
- A matching branch patch-id and an earlier report that #420 was open do not
  certify the duplicate disposition of #404. Current state and the complete
  intended change still require independent review.

Neither the reported five unmatched cases nor subsequent historical-blob
matches resolve those limitations. Do not infer either loss or safety from a
single heuristic. No new backlog audit was performed for this correction.

## Separate, scoped prior evidence

The earlier #416 review recorded a full historical-delta match, code and tests
intact, and the progress entry preserved. Retain that **case-specific evidence**
separately; it is not evidence for the other 39 cases, and this correction does
not claim to have rerun or independently reviewed it.

The earlier record also reported #690/#691/#692 and #149/#150 reopened.
The large 1,958–1,962-commit salvage ranges concerned #690/#691/#692, **not**
#149/#150: #149 and #150 are small five-path and seven-path PRs respectively.
Their disposition must be assessed on those actual scopes. This document does
not assert fresh live-state verification or authorize any PR mutation.

## Historical method (heuristic only)

```sh
# Non-merge patch comparison, not whole-PR preservation proof:
git cherry <target> refs/pr/<n> $(git merge-base <target> refs/pr/<n>)
# Compare scoped current blobs:
git rev-parse <target>:<path>  # versus refs/pr/<n>:<path>
# Locate historical blobs, not proof of current intended behavior:
git log --format=%H <target> -- <path>
```

Independent full-PR source review and preservation accounting remain required.
Containment tests validate the write refusal, not these historical verdicts or
the equivalence algorithms. Re-enablement requires a separately reviewed change
following that audit.
