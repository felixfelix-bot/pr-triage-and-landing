# Choose the target branch from the upstream remote, never from `origin`

## The failure

`disposition.py` resolved its target with:

```python
git symbolic-ref refs/remotes/origin/HEAD   # else refs/remotes/origin/main
```

In a fork-based workflow `origin` is **your fork**, not the repository whose
PRs you are triaging. The tool therefore measured every PR against a frozen
copy of the fork's default branch and reported confident, precise, wrong
numbers.

Measured on four repos on 2026-12-12, with the fork's `origin/main` as target:

| repo | fork `origin/main` | real upstream `main` | commits missing from the comparison |
|---|---|---|---|
| tollgate-ingress | `b045583` | `255ef0c` | 2 |
| physical-router-test-automation | `dff64ec` | `1765a18` | 41 |
| tollgate-module-basic-go | `95835413` | `959280db` | 178 |
| tollgate-installer | `866608b` | `866608b` | 0 (fork was current) |

Three of four were wrong. Module-basic-go was the worst: 178 commits of merged
work were invisible to the measurement, so **every** PR still looked like it
carried its full content and none could ever reach bucket A. The PRs that would
have been closed had already landed; the tool would have reported them as
unique work and sent them to review.

The output looks entirely plausible in all cases. There is no warning, no empty
result, no failing exit code — the numbers are simply measured against the
wrong tree.

## Why "origin is the fork" is not a bug to be fixed locally

Fork-first is the intended workflow (one open upstream PR per repo, `origin` =
your fork for pushing, `up`/`upstream` = the canonical repo). A tool that
assumes `origin` is canonical is wrong in that workflow by construction. The
fix belongs in the tool, not in every caller's remote layout.

## The rule

1. **Resolve the target from a remote you name explicitly.** `--target-remote
   up` (or `upstream`), defaulting to the remote whose URL matches the repo
   argument passed to the tool.
2. **Refuse when the target cannot be proven canonical.** If the remote's URL
   does not contain the `OWNER/REPO` passed on the command line, the tool must
   exit non-zero and say so. A silent fallback to "whatever `origin` points at"
   is how the wrong measurement above survived unnoticed.
3. **Print the remote, the ref and the SHA** in every run. A measured number
   without the tree it was measured against cannot be rechecked a week later.
4. **Never fall back to a hardcoded branch name.** `main` is a guess;
   `symbolic-ref refs/remotes/<remote>/HEAD` is a fact. When the symbolic ref is
   absent, set it (`git remote set-head <remote> -a`) rather than guessing.

## Checking a run

```bash
# what did the tool actually measure against?
git -C <worktree> rev-parse --short <target-remote>/main
# is that remote the canonical repo?
git -C <worktree> remote get-url <target-remote>
# does it match the repo you asked about?
git -C <worktree> rev-list --count <target-remote>/main..origin/main
```

That last command is the direct symptom check: a large count against `origin`
means `origin` is a stale fork and the measurement is worthless.

## The generalisable lesson

**A measurement tool that silently chooses its own baseline is more dangerous
than no tool**, because its output carries false precision. Prefer a loud
refusal over a plausible default every time the baseline is inferred rather
than stated.
