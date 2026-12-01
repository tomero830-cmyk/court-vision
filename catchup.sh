#!/bin/bash
# Court Vision catch-up (launchd, ~/Library/LaunchAgents/com.courtvision.catchup.plist).
# Runs at 09:55, 16:40 and 23:30; if the Mac was asleep, macOS runs the missed slot as soon as it wakes.
# 1) heartbeat for the cloud backup  2) the full data refresh if the last one is older than 20h  3) push to GitHub
cd "$(dirname "$0")"
LOG=/tmp/courtvision_catchup.log; echo "== $(date)" >> $LOG
.venv/bin/python heartbeat.py >> $LOG 2>&1
STAMP=data/.last_full_run
if [ ! -f $STAMP ] || [ $(( $(date +%s) - $(stat -f %m $STAMP) )) -gt 72000 ]; then
  bash run_round.sh >> $LOG 2>&1 && touch $STAMP
  .venv/bin/python heartbeat.py >> $LOG 2>&1
fi
cd ../../..
git add ideas/basketball/prototype/data ideas/basketball/prototype/recommendations >> $LOG 2>&1
printf 'Court Vision: automatic catch-up %s\n' "$(date +%F\ %H:%M)" > .git/CLAUDE_COMMIT_MSG
git commit -q -F .git/CLAUDE_COMMIT_MSG >> $LOG 2>&1
git push -q >> $LOG 2>&1 && echo "pushed" >> $LOG
