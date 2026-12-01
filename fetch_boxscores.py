"""שליפת בוקס-סקור מה-API של היורוליג וחישוב ניקוד פנטזי ספורט 5.
שימוש: python3 fetch_boxscores.py E2026 [E2025 ...]
פלט: data/player_games_<season>.csv  (קבצי JSON גולמיים נשמרים ב-data/raw כדי לא למשוך שוב)
ספרייה סטנדרטית בלבד (Python 3.9+).
"""
import csv, json, os, subprocess, sys, time

GAMES_URL = "https://api-live.euroleague.net/v2/competitions/E/seasons/{s}/games"
BOX_URL = "https://api-live.euroleague.net/v3/competitions/E/seasons/{s}/games/{g}/stats"  # v3: פחות הגבלות קצב + עמדה
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "data", "raw_v3")


def get_json(url, cache_path, refresh=False):
    if os.path.exists(cache_path) and not refresh:
        with open(cache_path, encoding="utf-8") as f:
            return json.load(f)
    for attempt in range(3):
        try:
            # curl במקום urllib: ב-Python של macOS יש לפעמים בעיית תעודות SSL
            raw = subprocess.run(["curl", "-s", "-f", "-m", "30", url], capture_output=True, check=True).stdout
            data = json.loads(raw.decode("utf-8"))
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            time.sleep(0.3)
            return data
        except Exception as e:  # noqa
            print("retry", url, e)
            time.sleep(15 * (attempt + 1))  # 429 = הגבלת קצב
    print("FAILED (skipping):", url)
    return None


def minutes(m):
    if not m or m in ("DNP",):
        return 0.0
    try:
        mm, ss = str(m).split(":")
        return int(mm) + int(ss) / 60
    except ValueError:
        return 0.0


def sport5_points(p, missed_includes_ft=True):
    reb, ast, pts = p["TotalRebounds"], p["Assistances"], p["Points"]
    stl, blk = p["Steals"], p["BlocksFavour"]
    missed = (p["FieldGoalsAttempted2"] - p["FieldGoalsMade2"]) + (p["FieldGoalsAttempted3"] - p["FieldGoalsMade3"])
    if missed_includes_ft:
        missed += p["FreeThrowsAttempted"] - p["FreeThrowsMade"]
    score = pts + 2 * reb + 2 * ast + 3 * stl + 3 * blk + p["FoulsReceived"] - 2 * p["Turnovers"] - missed - p["FoulsCommited"]
    tens = sum(1 for v in (pts, reb, ast, stl, blk) if v >= 10)
    if tens >= 3:
        score += 20
    elif tens == 2:
        score += 10
    return score


def v3_to_rows(box, home, away):
    """ממיר את מבנה v3 למבנה הישן (שמות שדות כמו ב-live.euroleague.net)."""
    out = []
    for side, code in (("local", home), ("road", away)):
        for pl in box[side]["players"]:
            st, pr = pl["stats"], pl["player"]
            tp = st.get("timePlayed") or 0
            out.append({
                "Player_ID": "P" + pr["person"]["code"], "Player": pr["person"]["name"], "Team": code,  # לפי צד המגרש, לא לפי המועדון הנוכחי של השחקן
                "Dorsal": str(pr.get("dorsal", "")), "IsStarter": int(bool(st.get("startFive"))),
                "Minutes": f"{int(tp // 60)}:{int(tp % 60):02d}", "Position": pr.get("positionName", ""),
                "Points": int(st["points"]), "FieldGoalsMade2": int(st["fieldGoalsMade2"]), "FieldGoalsAttempted2": int(st["fieldGoalsAttempted2"]),
                "FieldGoalsMade3": int(st["fieldGoalsMade3"]), "FieldGoalsAttempted3": int(st["fieldGoalsAttempted3"]),
                "FreeThrowsMade": int(st["freeThrowsMade"]), "FreeThrowsAttempted": int(st["freeThrowsAttempted"]),
                "TotalRebounds": int(st["totalRebounds"]), "Assistances": int(st["assistances"]), "Steals": int(st["steals"]),
                "Turnovers": int(st["turnovers"]), "BlocksFavour": int(st["blocksFavour"]), "FoulsCommited": int(st["foulsCommited"]),
                "FoulsReceived": int(st["foulsReceived"]), "Valuation": int(st["valuation"]),
            })
    return out


def run(season):
    os.makedirs(os.path.join(RAW, season), exist_ok=True)
    games = get_json(GAMES_URL.format(s=season), os.path.join(RAW, season, "_games.json"), refresh=REFRESH)["data"]
    played = [g for g in games if g.get("played")]
    rows, skipped = [], []
    for g in sorted(played, key=lambda x: x["gameCode"]):
        code = g["gameCode"]
        box = get_json(BOX_URL.format(g=code, s=season), os.path.join(RAW, season, f"{code}.json"))
        if box is None:
            skipped.append(code)
            continue
        home, away = g["local"]["club"]["code"], g["road"]["club"]["code"]
        hs, as_ = g["local"]["score"], g["road"]["score"]
        for p in v3_to_rows(box, home, away):
            if True:
                tc = p["Team"].strip()
                is_home = tc == home
                opp = away if is_home else home
                ts, os_ = (hs, as_) if is_home else (as_, hs)
                rows.append({
                    "season": season, "phase": g["phaseType"]["code"], "round": g["round"], "game_code": code,
                    "date": g["date"][:10], "team": tc, "opponent": opp, "home": int(is_home),
                    "team_score": ts, "opp_score": os_, "win": int(ts > os_),
                    "player_id": p["Player_ID"].strip(), "player": p["Player"], "dorsal": p["Dorsal"], "position": p["Position"],
                    "starter": p["IsStarter"], "minutes": round(minutes(p["Minutes"]), 2),
                    "pts": p["Points"], "reb": p["TotalRebounds"], "ast": p["Assistances"], "stl": p["Steals"],
                    "blk": p["BlocksFavour"], "tov": p["Turnovers"], "pf": p["FoulsCommited"], "fd": p["FoulsReceived"],
                    "fg2m": p["FieldGoalsMade2"], "fg2a": p["FieldGoalsAttempted2"], "fg3m": p["FieldGoalsMade3"],
                    "fg3a": p["FieldGoalsAttempted3"], "ftm": p["FreeThrowsMade"], "fta": p["FreeThrowsAttempted"],
                    "pir": p["Valuation"],
                    "s5_pts": sport5_points(p, True), "s5_pts_noft": sport5_points(p, False),
                })
    out = os.path.join(HERE, "data", f"player_games_{season}.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print(season, "games:", len(played), "rows:", len(rows), "skipped:", skipped, "->", out)


REFRESH = "--refresh" in sys.argv  # למשוך מחדש את לוח המשחקים (לעונה שרצה)

if __name__ == "__main__":
    for s in [a for a in sys.argv[1:] if not a.startswith("--")] or ["E2026"]:
        run(s)
