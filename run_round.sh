#!/bin/bash
# Court Vision – השגרה לפני מחזור: נתונים → פציעות → חיזוי → המלצות לשתי הקבוצות (המלצה בלבד, בלי שינוי בחשבון)
# שימוש (במק): ./run_round.sh
set -e
cd "$(dirname "$0")"
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/120 Safari/537.36'
python3 -u fetch_boxscores.py E2026 --refresh | tail -1
D=$(date +%F)
curl -s -m 30 -o "../materials/sport5-players-raw-$D.json" "https://dreamteam.sport5.co.il/api/Players/GetTeamsAndPlayers?seasonId=11"
./fetch_injury.sh | head -1 || true
.venv/bin/python odds.py > /dev/null 2>&1 && echo "odds: $( [ -f data/odds_api_key.txt ] && echo fetched || echo no key)"
S5_FILE="sport5-players-raw-$D.json" .venv/bin/python predict_next.py | head -1
# learning loop + planning horizon: pre-round snapshot of this round, the next two rounds, then re-learn from played rounds
R=$(.venv/bin/python -c "import json;g=json.load(open('data/raw_v3/E2026/_games.json'))['data'];print(min(x['round'] for x in g if x['phaseType']['code']=='RS' and not x['played']))")
./make_predictions.sh "$R" $((R+1)) $((R+2))
.venv/bin/python learn.py > /dev/null && echo "learning updated"
# re-check engine 2.0 and re-tune the anti winner's-curse setting on all played rounds (a few minutes)
.venv/bin/python model2.py > /dev/null 2>&1 && echo "engine 2.0 re-tested"
.venv/bin/python backtest_system.py 6 $((R-1)) > /dev/null 2>&1 && echo "system backtest re-tuned"
.venv/bin/python bonus_planner.py > /dev/null
OUT="recommendations/$(date +%F)"
mkdir -p "$OUT"
TP23=$(grep '^TP23' data/squads.csv | cut -d'"' -f2); TP8=$(grep '^TP8' data/squads.csv | cut -d'"' -f2)
for T in TP23 TP8; do
  C=$([ $T = TP23 ] && echo $TP23 || echo $TP8); A=$([ $T = TP23 ] && echo $TP8 || echo $TP23)
  { echo "# $T"; for TR in 0 3; do echo "## עד $TR חילופים"; .venv/bin/python optimizer.py --current $C --max-transfers $TR --ownership ownership.csv --avoid $A --chase 0.5 --coach-max-price 7 --save "rec_${T}_${TR}.csv" 2>&1; done; } > "$OUT/$T.txt"
done
echo "done → $OUT"
