"""Court Vision – קריאת דוח הפציעות של היורוליג (דרך Eurohoops) והפיכתו לסטטוס לכל שחקן.
שימוש: python3 injury_report.py data/injury/<file>.html [round]  → data/injury/status_round<N>.csv
(את ה-HTML מורידים במק עם curl; ראה README)
סטטוסים: OUT (לא משחק), GTD (בספק / החלטה ביום המשחק), RETURN (חזר / ערך הופעה), INACTIVE (לא שיחק לאחרונה), INFO
"""
import csv, html, os, re, sys
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = [  # (סטטוס, ביטויים) – לפי סדר עדיפות
    ("OUT", [r"\bruled out\b", r"\bis out\b", r"\bwill be out\b", r"\bout for\b", r"only absentee", r"\bsidelined\b",
             r"underwent surgery", r"had an operation", r"will miss", r"\bunavailable\b", r"not available"]),
    ("GTD", [r"questionable", r"game-time decision", r"\bdoubtful\b", r"\bGTD\b", r"will be monitored", r"day-to-day"]),
    ("RETURN", [r"returned to action", r"made his (season )?debut", r"\bis available\b", r"listed as available", r"\bis back\b", r"will return"]),
    ("INACTIVE", [r"last played in Round", r"was not on the gameday roster", r"did not (play|feature)", r"has not played", r"did not step onto the floor", r"missed"]),
]
DOMESTIC = re.compile(r"(domestic league|French League|ABA League|Spanish League|ACB|Greek League|Turkish League|Lithuanian League|Italian League|Israeli League|German League|BBL|LKL)", re.I)


def article_lines(path):
    t = open(path, encoding="utf-8", errors="ignore").read()
    m = re.search(r"<article.*?</article>", t, re.S)
    body = m.group(0) if m else t
    items = re.findall(r"<(p|li)[^>]*>(.*?)</\1>", body, re.S)
    return [html.unescape(re.sub(r"<[^>]+>", "", x[1])).strip() for x in items if x[1].strip()]


def roster_names():
    d = pd.read_csv(os.path.join(HERE, "data", "player_games_E2026.csv"))
    last = d.sort_values("round").groupby("player_id").tail(1)
    out = {}
    for pid, name, team in zip(last["player_id"], last["player"], last["team"]):
        if "," in name:
            lastn, first = [x.strip() for x in name.split(",", 1)]
            full = f"{first} {lastn}".title()
        else:
            full = name.title()
        out[full.lower()] = (pid, name, team, lastn.lower() if "," in name else full.lower())
    return out


def classify(sentence):
    for status, pats in RULES:
        if any(re.search(p, sentence, re.I) for p in pats):
            return status
    return "INFO"


def parse(path):
    names = roster_names()
    rows = []
    for s in article_lines(path):
        if len(s) > 600:  # page chrome, not a report line
            continue
        for clause in re.split(r"\bwhile\b|;", s):  # "A is questionable while B and C are ruled out"
            low = clause.lower()
            hit = [v for k, v in names.items() if k in low]
            if not hit:  # ניסיון לפי שם משפחה בלבד (חייב להיות ייחודי)
                cands = [v for v in names.values() if re.search(r"\b" + re.escape(v[3]) + r"\b", low)]
                hit = cands if len(cands) == 1 else []
            for pid, name, team, _ in hit:  # כל השחקנים שמוזכרים במשפט
                rows.append({"player_id": pid, "player": name, "team": team, "status": classify(clause),
                             "domestic": int(bool(DOMESTIC.search(s))), "text": s})
    # שחקן עם כמה משפטים: הסטטוס החמור ביותר קובע (OUT > GTD > RETURN > INACTIVE > INFO)
    rank = {"OUT": 0, "GTD": 1, "RETURN": 2, "INACTIVE": 3, "INFO": 4}
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["r"] = df["status"].map(rank)
    agg = df.sort_values("r").groupby("player_id").agg(player=("player", "first"), team=("team", "first"),
                                                         status=("status", "first"), domestic=("domestic", "max"),
                                                         text=("text", lambda x: " | ".join(x)))
    return agg.reset_index()


if __name__ == "__main__":
    src = sys.argv[1]
    out = parse(src)
    rnd = sys.argv[2] if len(sys.argv) > 2 else "latest"
    dst = os.path.join(HERE, "data", "injury", f"status_round{rnd}.csv")
    out.to_csv(dst, index=False, encoding="utf-8-sig")
    print(out["status"].value_counts().to_string())
    print(out[["player", "team", "status", "domestic"]].head(40).to_string(index=False))
