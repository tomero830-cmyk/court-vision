"""אימות נוסחת הניקוד: השוואה בין פירוק הניקוד של ספורט 5 (מחזור אחרון) לבין בוקס-סקור היורוליג.
התאמה: קבוצה + מספר חולצה. ספורט5 roundId 247 = מחזור 1.
"""
import csv, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
S5_TEAM = {216: "IST", 218: "BAS", 219: "RED", 220: "DUB", 221: "MIL", 222: "BAR", 223: "MUN", 224: "ULK",
           225: "HTA", 226: "ASV", 227: "TEL", 228: "OLY", 229: "PAN", 230: "PRS", 231: "PAR", 232: "MAD",
           233: "PAM", 234: "VIR", 235: "ZAL", 295: "BES"}
ROUND_OFFSET = 246

s5 = json.load(open(os.path.join(HERE, "..", "materials", "sport5-players-raw.json"), encoding="utf-8"))["data"]
el = list(csv.DictReader(open(os.path.join(HERE, "data", "player_games_E2026.csv"), encoding="utf-8")))
idx = {}
for r in el:
    idx.setdefault((int(r["round"]), r["team"], r["dorsal"].strip().lstrip("0") or "0"), []).append(r)

n = match_total = match_ft = match_noft = 0
bad = []
for t in s5:
    for p in t["players"]:
        l = p.get("lastRoundPlayerStats")
        if not l or p["position"] == 4:
            continue
        rnd = l["roundId"] - ROUND_OFFSET
        sd = json.loads(l["statsData"])
        if sd["MinutesPlayed"]["Count"] == 0:
            continue
        key = (rnd, S5_TEAM[t["id"]], str(p["shirtNumber"]))
        rows = idx.get(key)
        if not rows or len(rows) != 1:
            continue
        r = rows[0]; n += 1
        missed_fg = int(r["fg2a"]) - int(r["fg2m"]) + int(r["fg3a"]) - int(r["fg3m"])
        missed_ft = int(r["fta"]) - int(r["ftm"])
        mc = sd["MissedShots"]["Count"]
        match_ft += mc == missed_fg + missed_ft
        match_noft += mc == missed_fg
        # ניקוד ספורט5 לשחקן = סכום רכיבים (ללא Win/Loss/PointDifference שהם למאמן)
        s5_total = sum(v["Points"] for k, v in sd.items() if k not in ("Win", "Loss", "PointDifference"))
        ok = s5_total == int(r["s5_pts"])
        match_total += ok
        if not ok and len(bad) < 8:
            bad.append((p["name"], r["player"], rnd, s5_total, r["s5_pts"], r["s5_pts_noft"], l["points"]))
print(f"matched players: {n}")
print(f"MissedShots = FG+FT misses: {match_ft}/{n} | = FG misses only: {match_noft}/{n}")
print(f"total points equal to our formula (with FT): {match_total}/{n}")
for b in bad:
    print("diff:", b)
