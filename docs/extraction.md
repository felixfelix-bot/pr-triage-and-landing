# Extracting residue — how not to lose the 2 %

Closing a superseded PR is only safe if the part that is *not* superseded is
preserved. This is the step most implementations skip, and skipping it turns a
tidy-up into data loss.

> **Read this first: a missing line is not automatically a valuable line.**
> Measured on a real backlog, **six of the first six** bucket-B PRs sampled had
> residue that was exclusively the *older* wording of text the target had since
> refined or decided. Extracting it would have reverted a fix. See
> "Stale vs new residue" below — it is the difference between recovering work and
> undoing it.

## The failure this prevents

A PR at 98 % is one commit away from being worthless — but that 2 % is often the
reason the branch was opened: a one-line fix, a corrected constant, a test that
catches a real regression. Close it without extracting and the next person
re-derives it from scratch, or worse, never finds it.

Measured case: a PR whose every added line was already on the target, except a
single 30-character assertion. That one line was the entire value.

## Stale vs new residue — decide this BEFORE extracting

"A line absent from the target" has two completely different meanings:

| Meaning | Example (measured) | Correct action |
|---|---|---|
| **Never applied** | a test that was never merged | extract it |
| **Superseded** | `VIA_D = max(0.50, VIA_DRILL + 0.25)` where target has `+ 2.0 * ring + 0.04` | **close, do not extract** |

Real examples from one backlog, all of which would have *reverted* work:

- `--window-pad default=5.0` where the target has `12.0`
- `**Status:** PROPOSED — awaiting operator decision` where the target has
  `ACCEPTED — operator decision 2026-11-03`
- `E28-2G4M27SX_UserManual_v1.0.pdf` where the target has `v1.2.pdf`
- `print("-- 6. NOT answered here")` where the target has `7.` (a renumber)

**Test:** for each residue line, find the closest line in the target's copy of
the same file (`difflib.SequenceMatcher` ratio). A high similarity plus a
difference means the target has a *newer revision of the same statement* — the
residue is stale, not missing. No close match means genuinely new.

`scripts/stale-residue.py` does this and prints both texts side by side, so the
judgement is visible rather than asserted. **Never extract without running it.**
The similarity score is a hint: read the two lines and decide.

Old PRs are the dangerous case, because the target has had longer to move past
them. A 99 %-present PR from four months ago is more likely to be stale-only than
an 80 %-present PR from last week.

## Procedure

### 1. Branch from the target, never from the PR head

```
git worktree add ~/worktrees/extract-<n> --detach origin/main
git -C ~/worktrees/extract-<n> switch -c fix/residue-<n>
```

Branching from the stale head re-introduces everything the stale base carried —
usually the whole reason the PR was stale. Branch from the target and add only
the new.

### 2. Compute the residue precisely

```
target=$(git rev-parse origin/main)
head=$(git rev-parse refs/pull/<n>/head)

for path in $(git -C <repo> diff --name-status "$target...$head" | cut -f2); do
    # One `git show` per FILE, not per line, and a size guard.
    # This loop used to call `git show` inside a per-line `while read`, which is
    # O(added_lines) subprocesses: measured, it runs for HOURS on a 300 000-line
    # PR and never finishes. grep -vxF does the same comparison in one pass.
    target_body=$(git -C <repo> show "$target:$path" 2>/dev/null) || continue
    [ "$(printf '%s' "$target_body" | wc -l)" -gt 60000 ] && {
        printf 'SKIP %s: >60000 lines, extract by hand\n' "$path" >&2; continue; }

    git -C <repo> diff "$target...$head" -- "$path" \
      | grep '^+' | grep -v '^+++' | cut -c2- \
      | grep -vxF -- "$target_body" \
      | sed "s|^|$path\t|"
done
```

Anything printed is residue. Anything not printed is already there — do not
re-add it.

**Two properties of that loop that matter more than it looks:**

1. **`grep -vxF` is a whole-line, fixed-string comparison** — not a substring
   test. `grep -F` alone would match a shorter line inside a longer one, which is
   the containment bug that makes a *moved* line look landed.
2. **A file larger than the guard is skipped and named.** Do not silently scan
   part of it: an unmeasured remainder that is not announced reads as "clean".

### 3. Re-apply only the residue

Apply by hand or with a targeted patch. **Do not** take the PR's whole version of
the file: it will silently revert everything the target has gained since the
branch was cut. That is a regression dressed up as a merge.

### 4. The residue must pass the target's gates

A preserved line that breaks CI is not preserved work. Run the target's tests,
linters and layout gates on the extraction branch.

If the residue cannot pass, say so explicitly in the closing comment: "line X
appears unique to this PR but fails <gate> on current main; not extracted,
needs a human decision." That is a finding, not a failure.

### 5. Open a small PR that says what it is

Title it for the residue, not the original: `fix(x): preserve the one assertion
from #1234`. In the body, state:

- the source PR and the count (`1 of 84 added lines was unique`);
- the target SHA it was measured against;
- what was intentionally **not** carried over.

Small, single-purpose PRs merge; "salvage everything" PRs do not.

### 6. Close the original with a pointer

```
Closed as superseded — 83 of 84 substantive added lines already exist on
main at <sha>. The one unique line (the CRC-failure assertion) is preserved
in #<new> / commit <sha>.

Re-measure with: <the command>
```

A close with no pointer is indistinguishable from a loss, so it will be
re-litigated. A close with a pointer is finished.

## When the residue is large (bucket C)

At 30–70 % present, "residue" may be most of the PR. Do not extract piecemeal —
that is a rewrite with extra steps. Instead:

- If the change is still desirable: ask the author to rebase, or re-implement it
  fresh against the target with the original PR linked for context.
- If it is not: close with the ratio and the reason, inviting a specific
  correction.

## What cannot be extracted

- **Commit history / messages.** If the value was in the reasoning recorded in
  the commits, preserve it by quoting the relevant message in the new PR body.
- **Discussion.** Quote the decisive comment; the thread dies with the PR.
- **Intent.** If nobody can say what the residue was for, it goes to a human, not
  into a merge.

## Anti-patterns

| Anti-pattern | Why it fails |
|---|---|
| Merging the whole stale PR to "preserve" one line | Reverts newer work on the target |
| Closing with no pointer | Reads as data loss; gets reopened or re-done |
| Extracting into a giant "salvage" PR | Nobody reviews it; it becomes the next stale PR |
| Editing the target's tests to accommodate the residue | Converts a preservation into a regression |
| Assuming 100 % means nothing valuable | The valuable thing may be a decision, not a line |
