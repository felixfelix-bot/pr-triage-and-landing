# The merge-result gate

Every measurement in this repository answers *"does this PR contain new
content?"* None answers *"is the default branch still green after this merges?"*

Those are different questions, and the gap is where a green PR reddens `main`.

## Why content presence cannot answer it

1. **The base moved.** A PR's own CI ran against the tree its author branched
   from. By review time the default branch has advanced, and the merged tree is
   one nobody has ever built.
2. **Compilation is not additive.** Two branches can each add a function named
   `commandRunner`, each be 100 % new content, and jointly fail to compile. No
   per-PR line comparison can see this — the conflict is in the *interaction*.
3. **The PR may be the first thing to execute the code.** A PR that adds CI can
   be the first thing that ever runs a live test. The test fails on the merge
   result while passing on the base, because the PR is what turned the test on.
4. **`mergeable: MERGEABLE` is not a build.** GitHub reports a textually clean
   merge, not a compiling or passing one.

## Measured: tollgate-installer, target `866608b`, 2026-12-12

Eight land-ready PRs, each tested by merging into `up/main` and running
`go build ./... && go vet ./... && go test ./... -count=1` on the result.

| PR | own-base verdict | merge-result verdict |
|---|---|---|
| #150 branding / gatewaydomainname | green | green |
| #151 rebrand-literal gutter | green | green |
| #152 COMFAST flashable | green | green |
| #158 flash image from table | green | green |
| #162 tester wifi drop | green | green |
| #163 credential copy claim | green | green |
| #167 "ci: run go build, vet and test" | green | **red** |
| #172 ESP32 flash + Bitaxe | green | **does not compile** |

Six were genuinely landable. Two would have broken `main`, and neither would
have been caught by content measurement, merge cleanliness, or the PR's own CI.

- **#167** adds the repository's first `go build/vet/test` workflow. Its merge
  result fails `TestLivePackageDigestRejectsCorruptedBytes`, which asserts that
  the pinned feed's digest is an *independent* anchor. The failure is a real
  product finding that #167 merely exposes — but merging it as-is reddens the
  default branch, so the fix must land first or alongside.
- **#172** collides with `device_serial.go` on `commandRunner`/`execRunner` and
  passes a `string` where `[]byte` is expected. It needs a rebase, not a review.

## Use

```
scripts/land-test.sh --worktree ~/worktrees/triage-<repo> \
                     --target up/main --prs 150,151,152 \
                     --gate 'go build ./... && go vet ./... && go test ./... -count=1'
```

Exit 0 when every tested PR is green; 1 when any is red, conflicting or void;
2 when the input cannot be resolved (bad worktree, unknown target ref).

## Rules the script enforces, each because it was violated first

| Rule | What went wrong without it |
|---|---|
| **Baseline first** | A gate whose environment is wrong fails on the *untouched* target exactly as it fails on every PR. Measured twice in one session: `go test ./...` without the repo's `-tags testenv` made all 7 module PRs "red" in 0.01 s (the root package tried to bind `:2121`, held by another process; with the repo's own flags the base is green in 41.5 s), and running PRTA's suite under the host's Python 3.11 instead of the required 3.12 made all 8 "red" before any PR code executed. Both runs manufactured confident red verdicts for code that never ran. The script now tests the target first and exits 2 rather than judge a single PR. |
| **Detach before merging** | On an attached HEAD, `git reset --hard` moves the caller's branch ref and `git merge` commits onto it — the tool rewrites the very branch it is testing. Caught by `test_worktree_is_restored_to_the_target_afterwards`, which failed on the first implementation. |
| **A conflict is not a red test** | They need different actions: red means "read the diff", conflict means "rebase, then re-test". Reporting both as "failed" hides an unjudgeable PR among real failures. |
| **Void is not green** | Exit 0 with no `ok`/`PASS`/`passed` line proves the command ran. A gate that produced no signal has verified nothing. |
| **Clean between PRs** | Untracked artefacts from the previous merge leak into the next and produce a failure that belongs to nobody. |
| **Report the merge SHA** | "Green" is meaningless without the tree it was measured on. The base moves; the SHA is what makes the claim recheckable. |
| **Restore the worktree** | A triage run must not leave the tree on a merge result, or the next command operates on a tree nobody chose. |

## The baseline check is not optional

The first version of this tool had no baseline step, and produced two
all-red runs that were entirely its own fault. The lesson generalises past this
script:

> **A harness that cannot distinguish "the code is broken" from "I am running it
> wrongly" will report the second as the first, confidently, for every item in
> the batch.**

Any batch verdict needs a control. The control here is the unmodified target:
if it is not green under the same command, the command is wrong — not the PRs.
This is why `land-test.sh` refuses the whole run (exit 2) instead of reporting
per-PR failures it cannot attribute.

## Where this sits in the pipeline

Land-test is the **last** gate, not the first. Run the disposition measurement
first: land-testing 100 PRs in order to skip the 26 whose content already
landed is the wrong order and the wrong cost.

```
disposition.py  →  buckets (A close, B extract, C/D review)
      ↓
land-test.sh    →  for the C/D/borderline set: green on the merge result?
      ↓
review          →  only for PRs that survive both
```

A PR that fails land-test is not necessarily wrong — it is **not yet
landable**, and the comment should say which: a real failing test, a compile
collision, or a conflict. That distinction is what the author needs.

## Limits

- The gate command is caller-supplied and therefore caller-trusted. Passing
  `true` yields VOID, not green, but passing a narrow command (e.g.
  `go build ./...` alone) will rightly pass a tree whose tests are red. Choose
  the command that matches the repo's own required checks.
- It tests PRs one at a time against the *current* target. It does not model
  landing several PRs together, where two individually-green PRs can conflict.
  For a batch that must land as a unit, land them in one throwaway branch and
  run the gate once on the combined result.
- Hardware-only behaviour is out of scope. A green merge result says the tree
  builds and its automated tests pass; it says nothing about a router, a radio,
  or a power-pull.

## A single red is not a verdict

Measured the hard way: the first installer run reported `#167` red, and the same
merge result passed on re-run. The gate it ran was flaky — a GitHub API rate
limit, surfaced as "this release has no independent anchor". The harness was
faithfully reporting what the gate said; the gate was wrong.

Rules that follow:

- **Re-run a red before concluding.** One red means *something* is wrong; it
  does not say what. Two reds on the same merge SHA do.
- **Report the merge SHA with the verdict.** It is what makes a re-run
  comparable — same tree, second opinion.
- **A flaky gate is a defect worth fixing, not a PR to block.**
  `OpenTollGate/tollgate-installer#178` is that fix: the resolver now
  distinguishes "the release publishes only same-origin data" from "I could not
  reach the API to check", so a rate limit surfaces as *unverified* instead of
  as a defect in the release.

A harness that cannot tell "the code is broken" from "I could not verify it"
will report the second as the first — the same class as the missing baseline,
and it is the reason `land-test.sh` prints the SHA next to every verdict.
