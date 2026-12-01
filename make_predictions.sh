#!/bin/bash
# Court Vision – predictions for a set of rounds (past rounds = "as if before the round", for the learning loop; future rounds = planning horizon)
# usage: ./make_predictions.sh 6 7 8 ...   → data/predictions_round<N>.csv
cd "$(dirname "$0")"
S5=$(ls -1 ../materials/sport5-players-raw-20*.json | tail -1 | xargs basename)
for R in "$@"; do S5_FILE="$S5" .venv/bin/python predict_next.py "$R" > "data/pred_round$R.log" 2>&1 && echo "round $R ok" || echo "round $R failed"; done
