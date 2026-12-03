#!/usr/bin/env bash
# The Data room's calibration run on this server (plan 2026-11-24 §2.3, decision D2): one run of the Data room's agents on
# the made-up Exampleamide delivery, with the key that is active in Admin → Keys, behind a hard cap; it prints the cost
# and how many of the delivery's 60 values it got right. Paid: run it only when the owner asks.
#
#   calibrate_dataroom.sh --dry                  the models, the estimate and this month's spend; no call
#   calibrate_dataroom.sh                        the "Claude demo" preset, capped at $5.50
#   calibrate_dataroom.sh --preset free          the same run on the free models ($0), to compare
#   calibrate_dataroom.sh --show <run folder>    what a finished run's room holds (its studies, lots, answers); no call
#   calibrate_dataroom.sh --again <run folder>   that run's delivery again as a new project of its store: the answers it
#                                                cached are reused, so it should make 0 model calls (it is a run:
#                                                the lock applies).
#                                                The preset is the first run's (its report.json; --preset is not read), --out does
#                                                not apply, and --cap defaults to $0 with --again: a cache miss stops the run;
#                                                pass --cap to allow paid calls
#
# One run at a time: a second start while one runs stops at once (two runs would share the model, spoil each other's
# timings and, on Claude, pay twice). `--dry` and `--show` call nothing and are never blocked.
set -euo pipefail
. "$(dirname "$(readlink -f "$0")")/_env.sh"
cd "$REPO"
if [[ " $* " != *" --dry "* && " $* " != *" --show "* ]]; then
  exec 9>"$LOGS/calibration.lock"
  flock -n 9 || { echo "calibrate_dataroom.sh: a calibration run is already running (one at a time). See it with:" >&2
                  echo "  pgrep -af calibrate_dataroom" >&2; exit 1; }
fi
exec uv run python deploy/dev/calibrate_dataroom.py "$@"
