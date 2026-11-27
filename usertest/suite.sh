#!/usr/bin/env bash
# Run the whole deepend user test in the background. You can close the Terminal window.
# The Mac stays awake until the run ends (caffeinate). A notification says when it is done.
#   bash usertest/suite.sh ai-prompting-for-everyone
set -euo pipefail
COURSE="${1:?give a course name or folder, for example: bash usertest/suite.sh ai-prompting-for-everyone}"
shift || true
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="${USERTEST_HOME:-$HOME/.deepend-usertest}"
PY="$HOME_DIR/venv/bin/python"
LOG="$HOME_DIR/suite.log"
[ -x "$PY" ] || { echo "usertest: install first (see usertest/README.md, step 1)."; exit 1; }
mkdir -p "$HOME_DIR"
AWAKE=""
command -v caffeinate >/dev/null 2>&1 && AWAKE="caffeinate -i"
cd "$HERE"
nohup $AWAKE "$PY" -m usertest.run --suite --course "$COURSE" "$@" > "$LOG" 2>&1 &
echo "usertest: the suite runs in the background (process $!)."
echo "usertest: follow it with: tail -f $LOG"
echo "usertest: the report will be at: $HOME_DIR/runs/latest/report.md"
