# Making testing resources discoverable

An agent cannot use a lab it does not know exists. Most "the agent didn't test
it properly" failures are really "the agent had no idea a simulator was
available".

## The rule

> **Every capability the agent may use must be declared in a file the agent
> reads, with the command that checks its availability.**

An unlisted resource is an unused resource. A resource listed without a
health-check command becomes a resource the agent claims to have used.

## Put the inventory in the repo the agent works in

`docs/testing-resources.md` (or `TESTING.md`) at the repo root, referenced from
`AGENTS.md`. Not in a private wiki — the agent reads the repo.

```markdown
# Testing resources

## Tier 0 — always available, run these first
| Resource | Command | Notes |
|---|---|---|
| Unit tests | `pytest -q` | ~40 s. Required before any merge. |
| Lint / layout gates | `make check` | Root-file allow-list lives here. |

## Tier 1 — host simulators (no hardware)
| Resource | Check availability | Use for |
|---|---|---|
| QEMU VM #1 | `systemctl is-active qemu-lab1` | End-to-end service tests |
| QEMU VM #2 | `systemctl is-active qemu-lab2` | Multi-node / mesh tests |
| Docker compose stack | `docker compose ps` | Integration with real DB |

## Tier 2 — physical hardware
| Resource | Check availability | Locking | Use for |
|---|---|---|---|
| Router A (OpenWrt) | `labgrid-client -p ra place show` | **mandatory lock** | Real WAN/DHCP behaviour |
| Router B | `labgrid-client -p rb place show` | **mandatory lock** | Multi-hop routing |
| Board X (ESP32) | `labgrid-client -p bx place show` | **mandatory lock** | Firmware flash + serial |

## Rules
- A resource that needs a lock MUST be acquired before use and released after,
  even on failure. A held lock blocks every other agent.
- If a check says unavailable, say so in the report. Do **not** silently fall
  back to Tier 0 and imply full verification.
- Never claim a hardware test you did not run. "Not run: Router A locked by
  another agent" is a complete and acceptable answer.
```

## What each row needs

| Column | Why |
|---|---|
| Resource | A name a human recognises |
| Check command | Turns "is it available?" into one deterministic call |
| Locking | Prevents two agents corrupting a shared board |
| Use for | Stops the agent using a sledgehammer for a unit test |

## Require a statement of what was used

Every review or PR report ends with one line:

```
Tests: pytest 41/41 pass (local); integration NOT run — QEMU lab1 down.
```

This does two things: it makes gaps visible, and it makes an agent that *could*
have tested and didn't stand out.

## Anti-patterns

| Anti-pattern | Consequence |
|---|---|
| Inventory only in a private wiki | Agent never sees it; tests "not available" |
| Inventory with no health check | Agent asserts availability and fails mid-run |
| No locking convention | Two agents flash one board; both think it worked |
| Listing hardware with no purpose | Agent uses a physical router to test a pure function |
| Reporting "tests pass" without saying which tier | Reader assumes full coverage that did not happen |

## Fleet-level version

For a fleet with many repos, keep one shared inventory and reference it from each
repo's `AGENTS.md`, so capabilities are added once:

```markdown
## Testing resources
This repo shares the fleet lab. See
`hermes-orchestration/docs/testing-resources.md` for hosts, simulators,
hardware, locks and health checks. Local gates are listed below.
```

A per-repo copy drifts; a pointer does not.
