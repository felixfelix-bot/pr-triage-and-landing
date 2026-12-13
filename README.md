# PR Triage & Landing

A field-tested method for clearing a backlog of stale pull requests across many
repositories: land what's real, close what's already done, and never lose the
one line that mattered.

Written from measurements on a real backlog of 144 open PRs, where **the median
PR was 87 % already merged**.

## The problem

Stale PRs cost you twice:

- **Unexpensive review.** You read them again, or an agent does, and the merge
  changes almost nothing.
- **Repeated work.** When a PR is never landed, the next person reimplements it —
  and nobody sees the latest state of the work.

The naive fix (review every PR, merge the green ones) burns effort on no-ops and
still loses the residue. This method fixes the ordering: **dispose before you
review**.

## The three tiers

| Tier | Signal | Action |
|---|---|---|
| **A — Superseded** | 100 % of added content already on the target (exact) | Close with proof |
| **B — Partial** | 70–99 % present | **Extract the residue**, then close with a pointer |
| **C/D — Unique** | < 70 % present | Genuine review — the only tier worth reading |

On the measured backlog: **A=26, B=16, C=6, D=27** out of 75. Reviewing them all
the same way spends most of the effort on merges that would change nothing.

## Start here

1. Read [`AGENTS.md`](AGENTS.md) — the operating manual, including when to push
   back on a green PR that is substantively wrong.
2. Run `scripts/disposition.py` against your repo. It needs no LLM and finishes
   in seconds per PR.
3. Close the `A` bucket with `scripts/close-superseded.py` (dry-run first — it
   is dry-run by default for a reason).
4. For `B`, follow [`docs/extraction.md`](docs/extraction.md). Closing without
   extracting is data loss.
5. Schedule [`docs/periodic-runner.md`](docs/periodic-runner.md) so nobody has
   to remember.

## What makes this different

- **Exact equality, never a rounded ratio.** A PR at 1552/1553 is not 100 %;
  one line short is a line nobody else has. A threshold that can round a residue
  to zero is a data-loss bug.
- **Real merge ancestry.** `git merge-tree --merge-base <target>` forces the
  target as the base, so nothing can ever conflict — it reported 144/144 clean
  while a real merge conflicted immediately. This repo uses the honest form and
  treats any unexpected return code as *unknown*, never as *clean*.
- **Dispose before review.** The measurement runs in git, not in a model. The
  expensive part is reserved for the tier that needs it.
- **Every claim is reproducible.** Each number in these docs has the command that
  produces it.
- **A failure catalogue.** [`docs/failure-catalogue.md`](docs/failure-catalogue.md)
  lists all twelve mistakes made building this — nine of them the same defect:
  a component reporting success about something it never verified.

## Repository layout

```
AGENTS.md                  operating manual for the agent/human doing the work
docs/disposition.md        the measurement, with exact commands
docs/extraction.md         preserving residue from a superseded PR
docs/periodic-runner.md    cron/watchdog design and its pitfalls
docs/testing-resources.md  making lab/emulator/hardware discoverable to an agent
docs/merge-result-gate.md  the gate the measurements above do not perform
docs/target-selection.md   which branch to measure against, and why origin is wrong
docs/failure-catalogue.md  every mistake, and the check that catches it
docs/fleet-testing-inventory.md tiered lab/VM/hardware inventory
docs/measured-example.txt  a real 119-PR run, the numbers this method produced
agent/SOUL.md              the agent's operating brief
scripts/disposition.py     bucket every open PR (no LLM)
scripts/land-test.sh       merge each PR into the target and run the gates on the result
scripts/close-superseded.py close the provably-landed ones, with proof
```

## Requirements

- `git` (2.38+ for `merge-tree --write-tree`)
- `gh` (authenticated) for the GitHub API
- Python 3.9+

## Applying it to your own repos

Point `disposition.py` at any repo with a local clone:

```bash
./scripts/disposition.py owner/repo --worktree ~/repos/repo --json out.json
./scripts/close-superseded.py out.json --worktree ~/repos/repo          # dry run
./scripts/close-superseded.py out.json --worktree ~/repos/repo --apply
```

Then, before anyone merges, verify the merge result actually builds and passes:

```bash
./scripts/land-test.sh --worktree ~/repos/repo --target up/main \
    --prs 150,151,152 --gate 'go build ./... && go test ./... -count=1'
```

## Choose the target branch deliberately

`disposition.py` resolves the default branch from `origin/HEAD`. **When `origin`
is your fork, that is the wrong tree** — measured on four repos, three were
comparing against a stale fork branch, one by 178 commits, and every PR then
looked like unique work. Name the canonical remote (`up`/`upstream`) and set
`origin/HEAD` to it in the triage clone, or pass a worktree whose `origin` is
the canonical repo:

```bash
git remote add up https://github.com/OWNER/REPO.git
git fetch up main
git remote set-head origin -a           # only when origin IS canonical
git -C <worktree> rev-list --count up/main..origin/main   # 0 = safe to measure
```

See [`docs/target-selection.md`](docs/target-selection.md). A measurement tool
that silently picks its own baseline is worse than no tool: its output carries
false precision.

Nothing is hard-coded to one organisation.

## Licence

MIT.
