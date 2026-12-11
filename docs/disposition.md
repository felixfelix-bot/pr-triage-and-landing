# The disposition measurement

Every number here is reproducible. If a claim in this repo cannot be reproduced
by a command, treat it as false.

## What to measure

For each open PR, against the repository's default branch:

1. **What of it already exists at the destination.** The decisive number.
2. **How far behind it is.** `git rev-list --count <head>..<target>`.
3. **Whether it merges.** `git merge-tree` without a forced base.
4. **Its size.** Files and lines, to know whether reading it is cheap.

## The already-present fraction

```
target=$(git rev-parse origin/main)
head=$(git rev-parse refs/pull/<n>/head)

# the PR's changes relative to the merge base
git diff "$target...$head" --name-status

# for each changed path, the lines the PR ADDS
git diff "$target...$head" -- "$path" | grep '^+' | grep -v '^+++'

# and the destination's current content
git show "$target:$path"
```

Count the added lines (trim whitespace, ignore lines ≤20 chars — they are
braces, imports, separators, and match trivially) that appear verbatim in the
destination's file.

```
ratio = present / added
```

### Why exact equality, not a rounded ratio

Measured failure: a PR showed `1552/1553` → `ratio = 0.99936`, which rounds to
100 %. Closing it on that basis would have dropped **one real line** nobody else
has. The bucket must be `on_master == added`, not `ratio >= 0.999`.

A separate bug in the same family: bucketing on a ratio put that PR in the
"100 % landed → close" list while the closer — which re-verifies exactly —
correctly refused it. Two components disagreeing about the same fact is how a
false close happens. **One definition, used by both.**

## Performance: blob-level first, line-level second

Line-by-line comparison is O(lines) in subprocess calls and dies on consolidation
PRs with 300 000-line diffs (measured: one run stalled for 25 minutes on a
handful of such PRs).

Two-stage, fast first:

```
# stage 1 — O(files), seconds even for huge PRs
for each changed path:
    pr_blob  = git rev-parse <head>:<path>
    tgt_blob = git rev-parse <target>:<path>
    differing if the blobs are not equal
```

- **No differing blob** → the PR carries nothing new. Already landed. Close.
- **Any differing blob** → unique content exists. Only now is per-line worth it,
  and only for the files that actually differ.

`git ls-tree -r <rev>` gives every blob hash in one call, so stage 1 is a couple
of git calls per PR, not one per line.

## Buckets

| Bucket | Condition | Action |
|---|---|---|
| A | `on_master == added` (exact) | Close with proof |
| B | `0.70 ≤ ratio < 1.0` | Extract residue, then close |
| C | `0.30 ≤ ratio < 0.70` | Review; often extract |
| D | `ratio < 0.30` | Genuine review |

Measured on 75 PRs of one repo: A=26, B=16, C=6, D=27. Median ratio **87 %**.

That median is the whole argument for this repository. Reviewing everything
equally spends most of the effort on merges that would change almost nothing.

## The measurement is about content, not intent

A PR at 100 % may still be worth reading if it demonstrates something the
destination lacks — a test that would catch a regression, a doc that explains a
decision. Content-presence answers "will merging this change anything?" It does
**not** answer "should this exist?".

So: use it to *skip reading*, never as an automatic authority to *dismiss*. The
close comment must always invite a specific correction, and must name the target
SHA it was measured against so the claim can be rechecked later.

## Recording the result

Persist one row per PR: number, head SHA, target SHA measured, added count,
present count, bucket, disposition, and a link to the evidence (comment or merge).
A ledger without the target SHA is worthless in a week — the target moves.
