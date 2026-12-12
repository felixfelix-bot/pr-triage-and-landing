# Failure catalogue

Every mistake made while building this method, with the check that now catches
it. Most were made **twice** — once in the work, once in the tooling that judged
the work. That pattern is itself the lesson: a checker needs checking.

---

## 1. Reported a merge as clean when it conflicted

**What happened.** The disposition script used
`git merge-tree --write-tree --merge-base <target> <target> <head>`. Forcing the
target as the merge base makes one side always equal the base, so nothing can
conflict. It reported **0 conflicting PRs out of 144**. A real `git merge`
conflicted on two files immediately.

**Root cause.** `--merge-base` overrides computed ancestry with a stated one.
Used with the target as the base, it tests "can this merge if we pretend nothing
diverged", which is always yes.

**Check.** `merge-tree --write-tree <target> <head>`, no `--merge-base`. Return
code 0 clean, 1 conflict, anything else unknown — never clean.

**How it was caught.** A reviewer contradicted the tool. The contradiction was
resolved by building a throwaway repo with a genuine conflict and running both
forms:

```
OLD  merge-tree --write-base $M $M $S  → rc=0   (says CLEAN)   ← wrong
NEW  merge-tree $M $S                  → rc=1   (says CONFLICT) ← right
```

**Reusable rule.** When two components disagree about a fact, reproduce it in the
smallest possible fixture. Do not pick the one you prefer.

---

## 2. Rounded a residue away

**What happened.** A PR at 1552/1553 present lines has `ratio = 0.99936`, which
formatted as **100 %** and landed in the "fully landed, close it" bucket. Closing
it would have dropped one real assertion.

**Root cause.** Bucketing on a float, then formatting it for humans. The closer
separately re-verified with exact equality and *refused* the PR — so two
components disagreed and the display lost.

**Check.** `on_master == added`, exact integer equality. Never a ratio, never a
round.

**Reusable rule.** A threshold that can round a residue to zero is a data-loss
bug, not a formatting issue.

---

## 3. A selector that could never see new work

**What happened.** The pending set came only from the review ledger. The ledger
had 111 pending rows; GitHub had 126 open PRs. Two PRs had been opened after the
last ledger write and were absent, so they would never have been reviewed — not
"later", **never**.

**Root cause.** Treating a cache as the source of truth.

**Check.** `pending = union(ledger_pending, open_prs - ledger_known)`.

**Reusable rule.** A ledger records history. The API records reality. Select on
the union.

---

## 4. A failed request reported as an empty result

**What happened.** `gh pr list` failed (proxy EOF / 502) and the script printed
`open 0` with a clean exit. A plausible-looking, completely false result — the
worst kind, because it looks like good news.

**Root cause.** `json.loads("")` on empty stdout, unguarded; and no assertion
that a successful call returns anything.

**Check.** Retry, then assert the response parses **and** is non-empty; if not,
refuse to report rather than reporting zero.

**Reusable rule.** "No results" and "could not ask" must never share a code path.

---

## 5. A gate wired into a hook that never ran

**What happened.** A pre-commit guard was added to
`scripts/git-hooks/pre-commit-board-gates.py`, but `core.hooksPath` pointed at
`.githooks/`, whose `pre-commit` called a different script entirely. The guard
was green and unreachable — the same "a guard nobody runs is not a guard" failure
the guard existed to prevent.

**Check.** After wiring any hook, stage a deliberately bad input and confirm the
commit is refused. Observe the refusal, do not infer it.

**Reusable rule.** Test the *invocation path*, not the guard's logic.

---

## 6. A test whose premise was already committed

**What happened.** A probe concluded the hook "didn't fire" because nothing was
committed — but the probe file was already committed from an earlier attempt, so
there was nothing staged to trigger it. The conclusion was invalid.

**Check.** Assert the preconditions of the experiment (`git status --short` shows
a staged change) before believing the outcome.

**Reusable rule.** Before concluding "X did not happen", prove X was possible.

---

## 7. Reported a number nobody measured

**What happened.** Across several documents: "5–7 days" bound where the source
said up to 9; "2 hydrogen flights" where the log narrated more; "only
ultra-pure helium had long flights" where a 507-day flight predated ultra-pure
helium entirely. Each was plausible, none was checked.

**Check.** Open the primary source. Count. Quote it. A summary of a source is not
the source.

**Reusable rule.** Every number in a deliverable carries the command or citation
that produces it, or it is deleted.

---

## 8. Trusted a reviewer's suggested fix that contradicted their own evidence

**What happened.** A review recommended replacing a false claim with "the two
longest flights were 528 d and 175 d". Its own report listed a **507-day** flight
elsewhere. Applying the suggestion would have swapped one false claim for
another that looked more precise.

**Check.** Verify the replacement against the evidence before applying it. The
reviewer is a source of *findings*, not of *conclusions*.

**Reusable rule.** Apply a fix only after re-deriving it. A correction inherits
none of the reviewer's authority.

---

## 9. A gate that could not say why it failed

**What happened.** A CI gate printed `build exit=1/1 sha256=n/a` and discarded
the subprocess's stderr. Three root causes were guessed over five CI round trips;
two were wrong. Keeping twelve lines of stderr named the real cause immediately
(missing `kicad-symbols` package).

**Check.** On failure, print the tail of the wrapped command's stderr. A count is
not a cause.

**Reusable rule.** A gate that cannot explain its refusal will be ignored, then
disabled.

---

## 10. Let 300k-line PRs stall the selector

**What happened.** Line-level comparison in Python for every PR hung for 25+
minutes on consolidation PRs with 300 000-line diffs, producing nothing.

**Check.** Blob-level first (`git ls-tree`, one call per revision), line-level
only for files that actually differ. Two stages, cheapest first.

**Reusable rule.** Any per-line loop over a diff needs a size guard.

---

## 11. Reviewed PRs that were already merged

**What happened.** Full review effort — diff reading, CI checks, source
verification — on PRs whose content was already on the target. Median 87 % of
every pending PR's added lines were already present.

**Check.** Disposition before review. Read a diff only in bucket D.

**Reusable rule.** The cheapest review is the one you do not do.

---

## 12. Closing without a pointer

**What happened (avoided, but close).** The close comment states the count and
the target SHA, and invites a specific correction. Without that, a close reads as
loss and gets reopened, re-litigated, or silently re-implemented by someone else.

**Check.** Every close names: lines present / lines added, the target SHA, and
how to dispute it.

**Reusable rule.** A disposition without evidence is an opinion, and opinions get
overruled.

---

## 13. Measured "already present" with substring containment

**What happened.** The disposition and close scripts computed
`present += sum(1 for x in added if x in body)` — `x in body` is **substring
containment anywhere in the file**, not line equality, despite the docs claiming
"appear verbatim". Two independent red-team reviewers found this in the same
hour; the measurement the whole method rests on was measuring the wrong thing.

What it would have closed as "already landed":

- a line **moved** from one branch of an `if` to another (behaviour change);
- **reordered** side effects (behaviour change);
- a duplicated added line scored against one target occurrence;
- a **deletion** — never counted at all, so "this PR removes the bad line"
  scored 0 % relevant and the PR's entire purpose was invisible.

One real close (#710) was performed under this bug. It was subsequently
re-verified with strict multiset equality and independent counting: **299/299
added lines, 0 residue items, 0 unapplied deletions.** The close was correct — by
luck, not by construction.

**Check.** `Counter` per path, `present += min(added_count, target_count)`; count
deletions whose line is still on the target as residue; never `in` a file body.

**Reusable rule.** A containment test answers "does this string occur", never
"has this change been applied". Equality of change is a multiset question at a
path, and deletions are half the change.

---

## 14. Let partially-scanned PRs into actionable buckets

**What happened.** The size guard from #10 excluded oversized PRs from bucket A
but not from B/C/D. So #387 sat in "70–99 % → extract residue, then close" with
one file skipped, and #60 appeared in both C and the partially-scanned list. The
docs promised such PRs are "never presented as if the ratio covered every line";
the bucketing code did exactly that.

**Check.** A separate bucket **X**, non-actionable, for any PR whose scan hit the
guard. A ratio over part of a PR is not a ratio.

**Reusable rule.** An incomplete measurement must be excluded from *every*
decision, not just the most dangerous one.

---

## 15. Assumed the automation clears the backlog

**What happened.** The plan assumed 3 PRs/tick × 8 ticks/day = 24/day. In reality
each bucket-B PR needs a worktree, a residue extraction, a gate run, a new PR and
CI — roughly one per tick. Worse, each residue PR is a *code* PR under the same
autonomy table, so the agent may not merge it, meaning ~60 salvage PRs are
created that the agent cannot clear either.

**Check.** Budget the *actions the agent may take unattended*, not the ones it
can identify. Count the output artifacts (new PRs) as backlog too.

**Reusable rule.** Automation that can only create work has not reduced the
backlog; it has relabelled it.

---

## 16. Assumed any absent line is valuable residue

**What happened.** The extraction method's premise was: if a line is not on the
target, extract it. Measured on the first six bucket-B PRs, **all six** had
residue that was exclusively the *older* wording of a line the target had since
refined — so extraction would have reverted a fix in every single case:

| PR | Residue | Target |
|---|---|---|
| #360 | `VIA_D = max(0.50, VIA_DRILL + 0.25)` | `max(0.50, VIA_DRILL + 2.0 * ring + 0.04)` |
| #465 | `--window-pad default=5.0` | `default=12.0` |
| #461 | `**Status:** PROPOSED — awaiting operator decision` | `ACCEPTED — operator decision 2026-11-03` |
| #350 | `E28-2G4M27SX_UserManual_v1.0.pdf` | `v1.2.pdf` |
| #207 | `print("-- 6. NOT answered here")` | `print("-- 7. …")` |
| #348 | "a route-completion trial now gates sign-off" | "that is the defect" + "Accepted — effective immediately" |

**Root cause.** "Absent from target" was treated as one condition. It is two: the
line was never applied, or it was **superseded** by a better line. Older PRs are
worst, because the target has had longer to move past them — a 99 %-present PR
from four months ago is the *most* likely to be stale-only.

**Check.** `scripts/stale-residue.py`: for each residue line, find the closest
line in the target's copy of the same file (`difflib` ratio) and print both. High
similarity + a difference ⇒ stale. No close match ⇒ new.

**Reusable rule.** "Missing" and "outdated" look identical in a diff. Never
extract a line without asking what the target says in its place.

---

## 17. Treated a shared tip commit as a shared PR

**What happened.** Four PRs (#732/#734/#736/#738) reported the same tip
patch-id `2a91b1238f`, and I concluded they were duplicates and that three should
be closed. **That was wrong.** A single credential-scrub commit had been applied
to all four salvage branches, so they share a tip while carrying completely
different content:

| PR | files changed | insertions | branch-diff patch-id |
|---|---|---|---|
| #732 | 5 082 | 3 974 542 | `225c02556451` |
| #734 | 5 078 | 3 972 725 | `8007f7873125` |
| #736 | 4 970 | 3 942 317 | `5bc32d48d99b` |
| #738 | 5 082 | 3 974 379 | `137139f79c71` |

None contains another (`merge-base --is-ancestor` false). Closing three would
have destroyed roughly 4 million lines of work across unrelated salvage branches.

**Root cause.** `git show <ref> | git patch-id` answers *"was this commit
applied?"* — a question about one commit. It says nothing about *"is this branch
the same branch?"*. Using it for deduplication substitutes one question for
another that happens to share a word.

**Check.** Compare the **full branch diff**: `git diff <target>...<ref> | git
patch-id --stable`. Group on that, never on the tip. If tip commits match but
branch diffs differ, print "not duplicates, keeping all" — do not proceed.

**Reusable rule.** "Same commit" ≠ "same PR". Before closing anything as a
duplicate, prove the *content* is the same, not just the last step.

---

## The meta-lesson

Fourteen of these seventeen are the same defect in different clothes: **a component
reporting success about something it did not verify.** Clean merge, complete
ledger, empty backlog, passing gate, verified claim, correct ratio.

The countermeasure is uniform: make the component print the evidence that would
be different if it were wrong, and reproduce that evidence once by hand before
trusting the aggregate.

**And the sharpest instance was in this repository's own core measurement** (#13):
the check said "already present" while testing substring containment, so a moved
or reordered line scored as landed. A checker does not get credibility from being
written carefully; it gets it from being shown hostile input and refusing.
