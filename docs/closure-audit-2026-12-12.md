# Whole-backlog closure audit — 2026-12-12

39 PRs closed earlier on evidence that was later found unsound. Each was
re-audited with three independent tests, in order of strength:

1. `git cherry` per commit (detects squash false negatives — it reported
   NOT-LANDED for 5 PRs that had in fact landed)
2. per-path blob identity at the current target
3. **blob presence anywhere in the target's path history** — distinguishes
   "content landed then superseded" from "content never landed"

## Result: 38 of 39 justified, 1 duplicate, 0 lost

| Verdict | Count | Evidence |
|---|---|---|
| ALL-LANDED per commit | 34 | every commit patch-equivalent on target |
| landed then superseded | 4 | PR blobs found in target history, later replaced |
| duplicate of an open PR | 1 | #404 ≡ #420 (identical branch patch-id), #420 still OPEN |

Plus from the earlier per-PR audits: **#416** (full historical delta matches,
code+tests intact, progress entry preserved) and **#690/#691/#692, #149/#150**
reopened because their 1,958–1,962-commit ranges were never covered.

## The three-test discipline

`git cherry` alone is not sufficient. It answers "is each commit patch-equivalent
somewhere on the target's first-parent history" and is blind to squash merges —
measured 5 false NOT-LANDED out of 39. The false negatives were resolved by
asking a different question: **does the PR's blob for this path appear anywhere
in the target's history of that path?** That separates supersession (fine) from
absence (not fine).

`#404` is the instructive case: `git cherry` said NOT-LANDED, blob identity said
0/2, blob history said NEVER. All three were right — the content genuinely never
landed. But it was closed as a duplicate of #420, which is still open and carries
an identical diff. The correct verdict came from checking the duplicate claim,
which no single-command test could give.

## Method recorded

    # 1. per-commit
    git cherry <target> refs/pr/<n> $(git merge-base <target> refs/pr/<n>)
    # 2. per-path identity
    git rev-parse <target>:<path>  vs  refs/pr/<n>:<path>
    # 3. did the PR's blob ever exist at <path> on the target?
    git log --format=%H <target> -- <path>   # check each commit's blob

Never conclude "lost" from test 1 or 2 alone, and never conclude "safe" from a
patch-id match alone.
