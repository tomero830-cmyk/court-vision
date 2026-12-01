# Court Vision

A personal decision engine for the **Sport5 Fantasy EuroLeague** game (Israel): it predicts every player's points for the next round, builds the best legal squad under Sport5's real rules, and explains each recommendation. It only recommends – it never logs in or changes anything in a fantasy account.

## What it does
- **Predictions** – per-game expected Sport5 points for every player and coach, from EuroLeague box scores (2019–today): recent form, minutes and role, opponent strength, home/away, rest, betting odds (spreads and totals), injuries. Engine 2.0 blends a linear model with gradient boosting and shrinks extreme picks to avoid the winner's curse.
- **Optimizer** – integer programming (PuLP/CBC) under Sport5 rules: 100M budget, 5 starters + 3 bench (G/F/C) + coach, max 2 per club, captain ×2, bench 50%, automatic bench substitution and vice-captain credit, transfer limits.
- **Goals** – most points, beat a rival, or *win the title*: picks are chosen for the chance to gain the needed pace on the national leaders, using effective ownership (how many leaders own and captain each player).
- **Two teams, one plan** – a joint Monte Carlo picks captains so that at least one of two teams has the best chance to gain ground.
- **Trust layer** – confidence label and range per pick, a "second opinion – the case against", and the model's track record.
- **Ghost of #1 / live mode** – the national leader's likely lineup vs yours, the swing players, and live Sport5 scoring from the EuroLeague live box scores.
- **Planning** – a season planner (fixture difficulty, double-round weeks, best bonus rounds), streak research (minutes-driven streaks persist, shooting streaks fade), and a full-system backtest.
- **Jarvis** – an optional voice assistant (macOS `say`) with a wake word and spoken briefings.

## Run it (macOS)
```bash
python3 -m venv .venv && .venv/bin/pip install pandas numpy scikit-learn pulp
python3 fetch_boxscores.py E2025 E2026        # EuroLeague box scores → data/
bash run_round.sh                             # injuries, odds, predictions, learning, backtest
.venv/bin/python server.py                    # http://localhost:8502
```
Optional: `data/odds_api_key.txt` (The Odds API key), `config.json` (`{"my_teams": {"TEAM": sport5_user_id}}`), and your squads in `data/squads.csv`.

## Notes
- Built for personal use and learning. Not affiliated with Sport5, EuroLeague Basketball or any fantasy operator.
- Data in `data/` is not included in this repository.
