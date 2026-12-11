# The agent

`SOUL.md` is the operating brief for a dedicated agent that performs this kind of
work. It is written to be used as the system prompt (`SOUL.md`) of a Hermes
profile, or as the first message to any capable agent.

## What it enforces

| Section | Prevents |
|---|---|
| **Order of operations** | Auditing a stale checkout; reviewing before disposing |
| **The measurement** | Reviewing PRs that already landed; rounding a residue away |
| **When to push back** | Merging a green PR that is substantively wrong |
| **Merge discipline** | Merging on stale CI; trusting a forced-merge-base probe |
| **Unattended table** | An agent merging code or closing unique work without a human |
| **Testing resources** | Concluding "untestable" while a lab sits unused |
| **Reporting** | Claiming an action without a URL/SHA; noise that trains the operator to ignore alerts |

## Using it

```bash
mkdir -p ~/.hermes/profiles/<name>
cp agent/SOUL.md   ~/.hermes/profiles/<name>/SOUL.md
cp agent/config.yaml ~/.hermes/profiles/<name>/config.yaml
# then provide provider credentials in ~/.hermes/profiles/<name>/.env
```

`config.yaml` is a starting point: it points at a local proxy and inherits the
manager's skill library. Change the model/provider for your setup.

## What makes it safe to run unattended

The brief forbids the three things that actually cause damage:

1. **Merging code** unattended — recommend instead. Code review stays human or a
   different model family.
2. **Closing a PR with unique content** unattended — extract first, or ask.
3. **Force-push, branch deletion, history rewrite** — never, under any
   conditions.

And it requires the thing that makes a report trustworthy: state what you
observed (a URL, a SHA, a read-back state), never what you attempted.

## Why the testing-tiers section exists

An agent that does not know the lab exists will report "not testable" and mean it
honestly. Declaring resources is not enough — the brief has to *oblige* the agent
to read the declaration and to state which tiers it skipped. See
`docs/testing-resources.md` and `docs/fleet-testing-inventory.md`.
