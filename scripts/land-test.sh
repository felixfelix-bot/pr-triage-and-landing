#!/usr/bin/env bash
# Land-test: does the PR actually leave the target GREEN once merged?
#
# Neither disposition.py (content presence) nor a PR's own CI answer this.
# A PR can be 100% new content, green on its own stale base, and still break
# the default branch the moment it merges — because the target moved under it.
# Observed: installer #167 added the first CI that runs the suite, and its
# merge result failed a live test that passes on its base. #172 did not even
# compile against the current main (duplicate symbol declarations).
#
# Method: merge the PR head into the CURRENT upstream default branch in a
# throwaway branch, then run the caller's gate command on the MERGE RESULT.
#
# Usage:
#   land-test.sh --worktree PATH --target up/main --prs 150,151,152 \
#                --gate 'go build ./... && go test ./...'
#
# Exit: 0 all tested PRs green, 1 any red, 2 cannot run (bad input/refs).
set -u

WT=""; TARGET=""; PRS=""; GATE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --worktree) WT=$2; shift 2 ;;
    --target)   TARGET=$2; shift 2 ;;
    --prs)      PRS=$2; shift 2 ;;
    --gate)     GATE=$2; shift 2 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done
[ -n "$WT" ] && [ -n "$TARGET" ] && [ -n "$PRS" ] && [ -n "$GATE" ] || {
  echo "usage: land-test.sh --worktree PATH --target REF --prs N,N --gate CMD" >&2; exit 2; }

cd "$WT" || { echo "no such worktree: $WT" >&2; exit 2; }
git rev-parse --verify --quiet "$TARGET" >/dev/null || {
  echo "cannot resolve target ref: $TARGET" >&2; exit 2; }

BASE=$(git rev-parse "$TARGET")
echo "target=$TARGET base=$(git rev-parse --short "$BASE")"

# BASELINE FIRST. A gate whose environment is wrong fails on the UNMODIFIED
# target exactly as it fails on every PR — and a run that reports 7/7 red
# because the host lacks a tag or a port is worse than no run: it manufactures
# a red verdict for work nobody tested.
#
# Measured twice on 2026-12-12:
#   * module-basic-go: gate ran `go test ./...` without `-tags testenv`, so the
#     root package tried to bind :2121, which the host already held. All 7 PRs
#     "red" in 0.01s. With the repo's own flags the base is green (41.5s).
#   * PRTA: host python is 3.11, the repo needs 3.12 — an f-string in
#     lib/cloud_lab/worker/conwrt_deploy.py is a SyntaxError on 3.11. All 8
#     "red" before any PR code executed.
echo "== baseline gate on the target (must be green before any PR is judged)"
git checkout -q --detach "$BASE" || { echo "cannot detach at $BASE" >&2; exit 2; }
bash -c "$GATE" >/tmp/land-baseline.log 2>&1
baseline_rc=$?
if [ $baseline_rc -ne 0 ]; then
  echo "  BASELINE RED (rc=$baseline_rc) — the gate does not pass on the untouched"
  echo "  target, so no PR verdict below would be attributable to the PR."
  echo "  Fix the environment/gate command first. First failures:"
  grep -E '^(---|FAIL|Error|ERROR)|\.go:[0-9]+|E   |SyntaxError' /tmp/land-baseline.log \
    | head -8 | sed 's/^/    /'
  exit 2
fi
if ! grep -qE 'ok |PASS|passed|Success' /tmp/land-baseline.log; then
  echo "  BASELINE VOID — gate exited 0 on the target but printed no test signal."
  echo "  A 'green' PR measured this way is unverified. Choose a gate that reports."
  exit 2
fi
echo "  baseline GREEN — every verdict below is attributable to its PR"

# DETACH FIRST. On an attached HEAD, `git reset --hard` moves the caller's
# branch ref and `git merge` commits onto it — so land-test would rewrite the
# very branch it is supposed to be testing against. Measured: the worktree was
# left on a merge commit and the local `main` ref had advanced to it.
git checkout -q --detach "$BASE" || { echo "cannot detach at $BASE" >&2; exit 2; }

restore() { git checkout -q --detach "$BASE" >/dev/null 2>&1; }
trap restore EXIT

red=0
for n in ${PRS//,/ }; do
  echo "----- PR #$n"
  git reset -q --hard "$BASE" || { echo "  RESET-FAIL"; red=$((red+1)); continue; }
  # untracked build artefacts from a previous PR must not leak into this one.
  # The patterns are GLOBS on purpose: `-e .venv` left `.venv312` to be
  # deleted, so with a venv named `.venv312` every PR after the first returned
  # 127 (command not found) while the baseline was green. Measured 2026-12-12
  # on PRTA: 8/8 "red" with an empty failure list, entirely self-inflicted.
  git clean -qfd -e '.venv*' -e node_modules -e vendor -e __pycache__ 2>/dev/null

  if ! git merge -q --no-edit --no-ff "refs/pr/$n" -m "land-test #$n" >/tmp/land-$n.log 2>&1; then
    echo "  CONFLICT ($(grep -c '^CONFLICT' /tmp/land-$n.log) file(s)) — cannot be judged without a rebase:"
    grep '^CONFLICT' /tmp/land-$n.log | sed 's/^/    /' | head -8
    git merge --abort 2>/dev/null
    git reset -q --hard "$BASE"
    red=$((red+1)); continue
  fi

  MERGED=$(git rev-parse --short HEAD)
  # run the gate on the merge result; capture the REAL status, never a tail's
  bash -c "$GATE" >/tmp/gate-$n.log 2>&1
  rc=$?
  echo "  merged=$MERGED gate_rc=$rc"
  # 126/127 mean the gate command could not be invoked at all — a broken
  # environment, not a broken PR. Reporting it per-PR hides the real cause and
  # invents a verdict; abort the run instead.
  if [ $rc -eq 126 ] || [ $rc -eq 127 ]; then
    echo "  ABORT: gate command not executable (rc=$rc). The baseline passed but a"
    echo "  merge removed the tool — check that your exclusions preserve it"
    echo "  (e.g. a venv named .venv312 against an exclusion of -e .venv)."
    head -3 /tmp/gate-$n.log | sed 's/^/    /'
    exit 2
  fi
  if [ $rc -ne 0 ]; then
    echo "  RED — first failures:"
    grep -E '^(---|FAIL|Error|ERROR)|\.go:[0-9]+|E   |assert' /tmp/gate-$n.log \
      | head -8 | sed 's/^/    /'
    # a red with no recognisable failure line means the output format defeated
    # the classifier; point at the log rather than imply it is understood.
    if ! grep -qE '^(---|FAIL|Error|ERROR)|\.go:[0-9]+|E   |assert' /tmp/gate-$n.log; then
      echo "    (no failure line matched — unclassified; see /tmp/gate-$n.log)"
    fi
    red=$((red+1)); continue
  fi
  # a gate that produced no recognisable signal is not a pass
  if ! grep -qE 'ok |PASS|passed|Success|clean|^$' /tmp/gate-$n.log; then
    echo "  VOID — gate exited 0 but produced no test signal; treat as unverified"
    red=$((red+1)); continue
  fi
  echo "  GREEN"
done

echo "== red/blocked: $red / $(echo "$PRS" | tr ',' ' ' | wc -w)"
[ $red -eq 0 ] || exit 1
