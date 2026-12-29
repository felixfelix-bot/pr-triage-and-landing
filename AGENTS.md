# PR Triage & Landing — how to land what's real and close what's already done

## SAFETY STOP — closure automation disabled

**All closure/dedupe scripts refuse `--apply` until an independent full-PR
audit is complete. There is no override.** Default read-only/dry-run operation
remains available, but its labels and proposed actions are untrusted heuristics,
not permission to close a PR manually.

Historical patch presence (including a matching tip or aggregate patch), line
multisets, and similarity do **not** prove current complete PR equivalence.
They can miss other commits, ordering, short lines, deletions, metadata, or later
reverts. Previously published counts and closure claims require independent
audit; they are not established facts or evidence that no work was lost.

This warning supersedes all contrary safety claims, closure instructions,
examples, and automation recommendations below and in the remaining documents.
Do not resume closures on the strength of these scripts. Re-enabling writes
requires a separately reviewed change after the independent full-PR audit.


A working method for clearing a backlog of stale pull requests across many
repositories *without* reading hundreds of diffs by hand, without losing work,
and without merging something that is already on the default branch.

This repository is the operating manual for an agent (or a human) that does
this work. It exists because the same mistakes get made repeatedly:

- **Reviewing PRs whose content already landed.** Measured on one repo:
  **median 87 %** of every open PR's added lines were already on master. Full
  review effort spent on a merge that would be a no-op.
- **Closing a PR and losing the 2 % that mattered.** A PR can be 98 % superseded
  and still contain the one fix nobody else has.
- **Merging a red gate** because the PR "looked docs-only".
- **Reporting a number that was never measured**, then building decisions on it.

---

## The one rule that prevents most of this

> **Dispose before you review.**

Never read a diff first. Compute, from git objects, what of it already exists at
the destination. Only PRs that survive that filter deserve reading.

**Ask the cheapest decisive question first: is this commit already merged?**

```
git patch-id --stable < <(git show <pr-head> --format=)     # the PR's diff
# then look for that patch-id among the target's recent commits
```

This is strictly stronger than comparing lines. If the PR's exact diff is
already a commit on the target — squashed, reworded, or as-is — the PR cannot
hold unique work, whatever a line comparison says. Text comparison fails on
*superseded* files: it reports lines as "missing" when they are simply the older
revision of a line the target has since improved, which makes a dead PR look
like fresh work.

Measured: one PR looked like **110 lines of new work** by every text measure; its
patch-id was already on the target. On the same backlog, **26 of 118 open PRs**
were already merged this way, including three that were duplicates of one another
(one commit, three PRs).

Only when patch-id and ancestry both say "not merged" is the line measurement
worth running.

The measurement that does the rest of the work:

```
# fraction of a PR's substantive added lines that are already on the target
git diff master...refs/pr/<n> -- <path>     # the PR's added lines
git show  master:<path>                     # the target's current content
```

Count lines from the first list that appear verbatim in the second. A PR at
**100 %** carries **no new content at all** — closing it loses nothing, and that
is a fact you can print in the closing comment rather than an opinion.

**Use exact equality, never a rounded ratio.** A PR at 1552/1553 is *not*
100 %; one line short is a line nobody else has. Bucket boundaries must not be
able to round a residue away.

---

## Three tiers, three different tools

Do not treat a backlog as one list. Ask in this order, stopping at the first
decisive answer:

| # | Question | Evidence | Action |
|---|---|---|---|
| 1 | Is the commit already on the target? | `git patch-id`, ancestry | **close**, nothing to extract |
| 2 | Is every added line already there, with no deletion unapplied? | multiset equality per path | **close** with proof |
| 3 | Is the absent residue *newer* than the target, or older? | `stale-residue.py` similarity | older → **close**; newer → extract |
| 4 | How much is genuinely new? | ratio of present to added | B/C/D → review or extract |

Only steps 4 for PRs that reach it deserves a human reading a diff.

| Tier | Signal | Correct action |
|---|---|---|
| **Superseded** | 100 % of added content already on target | Close with proof. Mechanical, safe to automate. |
| **Partial** | 70–99 % present, small residue | **Extract the residue** into a fresh branch off the target, close the original with a pointer. |
| **Unique** | < 70 % present | Genuine review. This is the only tier that deserves reading a diff. |

On the measured repo this split 26 / 16 / 27 out of 75. Reviewing all 75 the
same way wastes most of the effort; reviewing only the 27 unique ones is where
the value is.

---

## Extracting residue — the part that actually prevents loss

Closing a 98 %-superseded PR without extracting its 2 % **is** losing work, and
it is the most common way this process goes wrong.

1. Branch from the **current target**, never from the stale PR head.
2. Re-apply only the lines that are *not* already present.
3. The result must pass the target's own gates. A residue that breaks CI is not
   preserved work, it is a new bug.
4. In the closing comment, name the replacement branch or commit. "Closed as
   superseded" with nothing to point at is indistinguishable from "lost".

If the residue is a single line in a large file, extract it manually and say so.
Do not force a merge to preserve one line.

---

## Gates that catch the specific mistakes

### Already-landed check (before any review)
Per path: is the PR's blob identical to the target's blob? All identical → the
PR has no new content. Print the counts.

### Root-file / generated-file gate
Many repos allow-list files at the repository root (entry points only). A PR
adds `REPORT.md`; the allow-list test fails on every commit; merging reddens the
default branch. **Check the target's own layout test before merging a "safe"
docs PR.** A docs-only PR can still break the build.

Note the trap measured here: `git diff --name-status` reports `M` for a file the
target does not track at all. "Modifies a report" and "creates a report at the
root" look different and behave identically. Resolve it against the target's
tree, not against the status letter.

### Exact-head CI
Merge only on the conclusion **at the head SHA you are merging**, not on a
workflow that ran eight commits ago. If CI is red, first ask whether the PR
touched the failing area at all — a stale-base failure is usually not the
author's bug, and the fix is a rebase, not a code change.

### Merge cleanliness — computed correctly
```
git merge-tree --write-tree <target> <head>     # rc 0 clean, 1 conflict, else error
```
**Never pass `--merge-base <target>`.** It force-feeds the target as the merge
base, so one side always equals the base and nothing can conflict — every
divergent PR reports clean. This exact bug reported a genuinely conflicting PR
as mergeable. Verified:

```
OLD  merge-tree --write-base $M $M $S  → rc=0   (says CLEAN)   ← wrong
NEW  merge-tree $M $S                  → rc=1   (says CONFLICT) ← right
```

Treat any return code other than 0 or 1 as **unknown**, never as clean.

---

## Critical thinking — when to push back

Clearing a backlog is not "merge everything mergeable". The dangerous failure is
a PR that is technically green and substantively wrong.

Push back when:

- **The claim and the diff disagree.** Read the PR body, then the diff. If the
  body says "enforce X" and the diff only touches a constant definition, the
  enforcement is not implemented. A title is not evidence.
- **A number appears without a measurement.** If a PR asserts "67 % success" or
  "~€10 saving" and the source does not contain it, the number is fabricated
  until someone checks. Check by opening the source, not the summary of it.
- **A correction is duplicated rather than referenced.** Two independently
  worded copies of the same correction in two files is a drift hazard: one will
  be updated, the other will keep asserting the superseded thing. Prefer one
  authority plus pointers.
- **The fix treats the symptom.** Red CI that everyone wants to "just fix" by
  editing the assertion usually indicates the PR changed behaviour, not the test.
- **The author's own test cannot fail.** A test that passes against the broken
  code proves nothing. Reproduce the bug, then show the new code refusing it.

Do not push back on style. Push back on claims that will mislead the next reader.

### Verifying a claim you are about to repeat

Reproduce it. Measured examples where a summary was wrong and the artefact was
right:

- A PR claimed a merge was clean; a real `git merge` conflicted on two files.
- A review summary listed "the two longest flights" to support a conclusion;
  a longer flight existed with a different gas, which inverted the argument.
- A doc claimed a directory held PCB files; `find` returned nothing.

**A green test suite says nothing about whether the prose is true.** They are
independent checks and both are needed.

---

## Surfacing what needs a human

Automation should be silent by default and loud about exactly three things:

1. **Judgement calls** — an architecture or policy decision the agent should not
   make alone. State the options, state the recommendation, do not pick silently.
2. **Irreversible actions** — closing a PR that might hold unique work, or
   merging anything the agent cannot verify. Ask first.
3. **A stuck loop** — the same failure twice. Repeated retries are not progress.

Everything else (routine closes, routine merges) should be reported as a short
summary with links, in a batch, not as a stream of individual notifications.

**Never** report a number you did not measure, and never report an action you
did not observe succeed. "Commented and closed" requires the comment URL and the
closed state read back from the API.

---

## Running this periodically

The failure mode without automation is that a human has to remember. The failure
mode with naive automation is worse: a cron that reviews PRs already merged.

A correct periodic runner:

1. **Quota/cost gate first.** No work if the budget is exhausted. Silent exit.
2. **Selector script, no LLM.** Compute the pending set and the disposition
   buckets from git objects. The cheap, deterministic part must never burn
   inference.
3. **Silent when there is nothing to do.** Empty output = no message. Otherwise
   every tick becomes noise and gets ignored.
4. **Bounded batch per tick.** A handful of PRs, so one bad run cannot touch
   hundreds.
5. **Ledger as state, but not as truth.** The ledger records what was reviewed.
   It must be **unioned with the live API** every tick, because a PR opened after
   the last ledger write is invisible to a ledger-only selector — measured: 111
   ledger rows vs 126 open PRs, two PRs that would never have been reviewed.
6. **Fail closed.** If the API cannot answer "what is open", fall back to the
   ledger and say so — never conclude "nothing new" from a failed request.
7. **Idempotent.** Re-running must not double-comment or double-merge.

---

## Testing resources must be discoverable, not assumed

An agent cannot use a lab it does not know about. Two rules:

- **Declare the resources in the repo the agent reads** — a file listing hosts,
  simulators, emulators, hardware, credentials location and how to check
  availability. An unlisted resource is an unused resource.
- **Require the agent to state what it used and what it did not.** "Tests: local
  unit only; integration not run because X was unavailable" is honest. Silence
  about a lab that exists is a false impression of verification.

See `docs/testing-resources.md` for the pattern.

---

## Definition of done for this work

A PR is finished when **one** of these is true, and the evidence is in the PR:

- merged, with the merge SHA;
- closed as superseded, with the count of already-present lines and the target
  SHA;
- closed with residue extracted, naming the replacement branch/commit;
- open with a specific, actionable reason it cannot land yet.

"It was reviewed" is not a disposition.

---

## Files

| File | Purpose |
|---|---|
| `AGENTS.md` | Operating manual for the agent (this document) |
| `docs/disposition.md` | The measurement, with the exact commands |
| `docs/extraction.md` | Preserving residue from a superseded PR |
| `docs/periodic-runner.md` | Cron/watchdog design and pitfalls |
| `docs/testing-resources.md` | How to declare lab/hardware for the agent |
| `docs/failure-catalogue.md` | Every mistake made building this, and its check |
| `scripts/commit-identity.py` | patch-id / ancestry check — run this FIRST |
| `scripts/close-by-commit-identity.py` | Close PRs whose commit is already merged |
| `scripts/disposition.py` | Compute buckets for every open PR |
| `scripts/close-superseded.py` | Close the provably-landed ones, with proof |
| `scripts/stale-residue.py` | Classify residue as stale (superseded) or new |

## Licence

MIT. Use it, fork it, adapt it to your own fleet.
