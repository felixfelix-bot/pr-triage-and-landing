#!/usr/bin/env bash
# Safety containment only. No argument parsing, subprocesses or bypass.
# See docs/merge-result-gate.md before proposing a replacement.
printf '%s\n' 'DISABLED for safety: land-test is blocked pending an isolated runner; no verification was performed.' >&2
exit 2
