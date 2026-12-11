# Running it periodically — cron / watchdog design

The goal: no human has to remember to clear the backlog, and no tick wastes
inference on work that is already done.

## Architecture: deterministic selector + bounded agent

```
cron tick
   │
   ├─ quota gate ......... fail → exit silent, no spend
   ├─ selector script .... no LLM. Computes the batch from git objects.
   │                       empty output → exit silent (nothing to do)
   └─ agent .............. handles ONLY the batch, bounded, comments + ledger
```

The split matters. The selector is the part that must never be wrong, so it is
plain code with tests. The agent is the part that needs judgement, so it sees a
small, pre-filtered batch and cannot wander.

Doing the selection inside the agent is the common mistake: it costs tokens to
rediscover facts that git already knows, and it is non-deterministic about the
one thing that must be deterministic.

## The seven requirements

### 1. Gate before spend

```bash
~/.hermes/profiles/manager/scripts/zai-quota-gate.sh || exit 1
```

No work on an exhausted budget. Exit with **no output** — a quota message every
tick is noise.

### 2. Silent when there is nothing to do

Empty stdout means no notification. Every tick that says "nothing new" trains
the operator to ignore the channel, and then a real alert is missed too.

### 3. Bounded batch

Three to five PRs per tick. One bad tick cannot touch a hundred PRs, and an
interrupted run leaves a small resumable remainder.

### 4. Ledger for state, live API for truth

The ledger records what was reviewed and is the resume point. It is **not** the
definition of what exists.

Measured failure: a ledger with 111 pending rows against 126 open PRs. Two PRs
had been opened after the last ledger write and were absent from it — a
ledger-only selector would *never* have reviewed them. Not "later": never.

```python
pending = union(ledger_pending_rows, open_prs_not_in_ledger)
```

The union is cheap and closes the hole permanently.

### 5. Fail closed on a failed request

If the API cannot answer "what is open", the correct behaviour is to fall back
to the ledger and **say so** — never to treat the empty response as "nothing
new". A 500 that reads as "all clear" is how work silently stops.

```python
live = open_numbers()
if live is None:            # API failed
    use ledger only, and print a warning
else:
    include (live - known)
```

Also assert the response is non-empty before believing it. Measured: a `gh pr
list` failure produced `0` and the report cheerfully printed "open 0" — a
plausible-looking, completely false result.

### 6. Idempotent

Re-running a tick must not double-comment or double-merge. Check for an existing
comment from this bot with the same head SHA before posting again; skip if the PR
is already closed.

### 7. Escalate exactly three things

1. Judgement calls the agent should not make alone.
2. Irreversible actions it cannot verify (closing work that might be unique).
3. A repeated failure — twice is a stuck loop, not progress.

Everything else is a batch summary at the end of a successful run.

## Cadence

- **Fast enough to matter, slow enough to be cheap.** Every 3 hours is a
  reasonable default: a 120-PR backlog clears in about three days without
  competing with interactive work.
- **Off-peak preferred.** If the fleet has cheap windows, schedule into them.
- **Do not run two ticks concurrently.** A lock file, or the ledger write will
  race. The selector should take a lock and exit silently if held.

## What the agent is allowed to do unattended

| Action | Unattended | Notes |
|---|---|---|
| Comment with findings | yes | Must include head SHA and evidence |
| Close provably-100 %-landed PR | yes | Only with `on_master == added`, exact |
| Merge docs, gate-green, no residue | yes, if repo policy allows | Exact-head CI + no root-file breach |
| Merge code | **no** | Needs review by a different family, or a human |
| Close a PR with unique content | **no** | Extract first, or ask |
| Force-push | never | |
| Delete branches | never | |

Anything in the "no" column becomes a recommendation in the run summary, not an
action.

## Self-check after each run

The cron must report what it *observed*, not what it attempted:

- comment URLs actually returned by the API;
- merge SHAs actually present on the default branch;
- closed states read back.

"It was commented and closed" without a URL is a claim, not evidence. If a call
returns 5xx, retry once, then skip that PR and say so — do not report success.

## Instrumentation worth keeping

- Counts per bucket per run (A/B/C/D), to see the backlog actually shrinking.
- Number of PRs skipped because the ref disappeared (closed elsewhere) — a
  high number means the ledger is stale.
- Time per run, to catch a selector that has started doing line-level work on
  huge PRs again.
