# Testing resources — fleet inventory

Referenced by every repo's `AGENTS.md`. This is the single place capabilities are
declared, so adding a router or a VM happens once.

**Rules:** a resource that needs a lock is acquired before use and released after,
even on failure. A check that says "unavailable" goes in the report. Never claim a
test you did not run — "not run: board locked" is a complete answer.

---

## Tier 0 — local, always available

| Resource | Check | Use for |
|---|---|---|
| Unit tests | `python3 -m pytest -q` | Required before any merge |
| Repo layout / generated-file gates | `make check` (or the repo's hook) | Root allow-list, SSOT registry, claim gates |
| Lint / type checks | repo-specific | Style and type regressions |

## Tier 1 — host simulators, no hardware needed

| Resource | Check | Use for |
|---|---|---|
| QEMU VM 1 | `systemctl is-active <unit>` | End-to-end service tests, OS-level behaviour |
| QEMU VM 2 | `systemctl is-active <unit>` | Multi-node / mesh / failover tests |
| Docker compose stack | `docker compose ps` | Integration against real DB / broker |

Two VMs matter because a large class of bugs (failover, split brain, reconnection,
routing) cannot appear on a single host.

## Tier 2 — physical lab grid

| Resource | Check | Lock | Use for |
|---|---|---|---|
| OpenWrt routers (lab grid) | `labgrid-client -p <place> show` | **mandatory** | Real WAN/DHCP/Wi-Fi behaviour |
| ESP32-S3 boards | board-lock tool in the repo | **mandatory** | Firmware flash + serial |
| SDR / radio hardware | `lsusb` / driver probe | **mandatory** | RF measurement |

Physical hardware answers questions no simulator can: an antenna keep-out, a
regulator's thermal behaviour, an actual radio's calibration registers. Use it
when the question is physical, not when a unit test suffices.

**Locking is not advisory.** A held lock blocks every other agent in the fleet,
and concurrent flashing corrupts boards. The lock is chmod-000 on the device, so a
bypass fails with "Permission denied" rather than corrupting hardware.

## Tier 3 — remote compute

| Resource | Check | Use for |
|---|---|---|
| Fleet nodes | `fleet-status` / SSH probe | Heavy builds, long test suites |

---

## How to use this file

1. Start at the **lowest tier that can answer the question**. A unit test that
   answers it beats a router that answers it.
2. Check availability **before** planning around a resource.
3. Release locks in a `finally` — including on interruption.
4. Report the tier you used, and the tiers you skipped and why.

## Anti-patterns

| Anti-pattern | Consequence |
|---|---|
| Inventing a resource name | Wasted run; looks like a test was attempted |
| Claiming a hardware test from a simulator run | False verification |
| Holding a lock after a crash | Every other agent blocked |
| Using a physical router for a pure function | Wastes a scarce shared resource |
| Silently skipping a tier and saying "tests pass" | Reader assumes coverage that did not happen |
