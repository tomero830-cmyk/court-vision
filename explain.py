"""Court Vision – נימוקים לכל שחקן (עברית), כדי שההחלטה תישאר אצלך.
שימוש: python3 explain.py 3944,4720,...   → טבלת markdown
"""
import os, sys
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM_HE = {"IST": "אפס", "BAS": "באסקוניה", "RED": "הכוכב", "DUB": "דובאי", "MIL": "מילאנו", "BAR": "ברצלונה", "MUN": "באיירן",
           "ULK": "פנרבחצ'ה", "HTA": "הפועל ת״א", "ASV": "וילרבאן", "TEL": "מכבי ת״א", "OLY": "אולימפיאקוס", "PAN": "פנאתינייקוס",
           "PRS": "פריז", "PAR": "פרטיזן", "MAD": "ריאל", "PAM": "ולנסיה", "VIR": "וירטוס", "ZAL": "ז'לגיריס", "BES": "בשיקטאש"}


def reasons(r):
    out = []
    if pd.notna(r.get("why_last3")) and pd.notna(r.get("why_season")):
        d = r["why_last3"] - r["why_season"]
        if d >= 4: out.append(f"בכושר: {r['why_last3']:.0f} לאחרונה מול {r['why_season']:.0f} בעונה")
        elif d <= -4: out.append(f"בירידה: {r['why_last3']:.0f} לאחרונה מול {r['why_season']:.0f} בעונה")
        else: out.append(f"יציב: ~{r['why_season']:.0f} בממוצע")
    if pd.notna(r.get("why_opp")):
        if r["why_opp"] >= 1.05: out.append("יריבה שנותנת הרבה")
        elif r["why_opp"] <= 0.95: out.append("יריבה קשוחה")
    if r.get("why_home") == 1: out.append("בבית")
    if r.get("vs_ex_team") == 1: out.append("נגד האקסית 🔥")
    if r.get("why_derby") == 1: out.append("דרבי (היסטורית קצת פחות)")
    if (r.get("why_stars_missing") or 0) > 0: out.append("כוכב בקבוצה חסר → יותר כדורים")
    inj = r.get("injury")
    if isinstance(inj, str):
        out.insert(0, {"OUT": "⛔ בחוץ לפי דוח הפציעות", "GTD": "⚠️ בספק (דוח פציעות)", "RETURN": "✅ חזר / זמין", "INACTIVE": "⚠️ לא שיחק לאחרונה"}.get(inj, ""))
    if pd.notna(r.get("own")):
        out.append(f"בעלות {r['own']*100:.0f}%" + (" – מבדל" if r["own"] < 0.08 else (" – פופולרי" if r["own"] > 0.2 else "")))
    o = r.get("why_odds")
    if pd.notna(o) and abs(float(o) - 1) >= 0.03:
        out.append(f"סוכנויות ההימורים צופות לקבוצה שלו {'יותר' if o > 1 else 'פחות'} נקודות מהרגיל ({(float(o) - 1) * 100:+.0f}%)")
    return "; ".join(out)


def reasons_en(r):
    """English one-liners for the UI (same logic as reasons())."""
    out = []
    inj = r.get("injury")
    if isinstance(inj, str):
        t = {"OUT": "Out per the injury report", "GTD": "Doubtful per the injury report", "RETURN": "Back / available", "INACTIVE": "Hasn't played lately"}.get(inj)
        if t: out.append(t)
    if pd.notna(r.get("why_last3")) and pd.notna(r.get("why_season")):
        d = r["why_last3"] - r["why_season"]
        if d >= 4: out.append(f"In form: {r['why_last3']:.0f} lately vs {r['why_season']:.0f} season avg")
        elif d <= -4: out.append(f"Cooling off: {r['why_last3']:.0f} lately vs {r['why_season']:.0f} season avg")
        else: out.append(f"Steady: ~{r['why_season']:.0f} per game")
    if pd.notna(r.get("why_opp")):
        if r["why_opp"] >= 1.05: out.append("Soft opponent")
        elif r["why_opp"] <= 0.95: out.append("Tough opponent")
    if r.get("why_home") == 1: out.append("Home game")
    if r.get("vs_ex_team") == 1: out.append("Facing his ex-team")
    if r.get("why_derby") == 1: out.append("Derby")
    if (r.get("why_stars_missing") or 0) > 0: out.append("A teammate star is missing → more touches")
    o = r.get("why_odds")
    if pd.notna(o) and abs(float(o) - 1) >= 0.03:
        out.append(f"Bookmakers expect his team to score {abs(float(o) - 1) * 100:.0f}% {'more' if o > 1 else 'less'} than usual")
    if pd.notna(r.get("own")):
        out.append(f"Owned by {r['own']*100:.0f}%" + (" – a differentiator" if r["own"] < 0.08 else (" – popular" if r["own"] > 0.2 else "")))
    return " · ".join(out)


def table(ids):
    d = pd.read_csv(os.path.join(HERE, "data", "predictions_next.csv"))
    own = os.path.join(HERE, "data", "ownership.csv")
    if os.path.exists(own):
        d = d.merge(pd.read_csv(own), on="s5_id", how="left")
    d = d.set_index("s5_id").loc[[i for i in ids if i in set(d["s5_id"])]].reset_index()
    lines = ["| שחקן | עמדה | מחיר | יריבה | חיזוי (טווח) | למה |", "|---|---|---|---|---|---|"]
    for _, r in d.iterrows():
        rng = f"{r['pred']:.1f} ({r['low']:.0f}–{r['high']:.0f})" if pd.notna(r.get("low")) else f"{r['pred']:.1f}"
        opp = TEAM_HE.get(r.get("opponent"), "") if isinstance(r.get("opponent"), str) else ""
        lines.append(f"| {r['name']} | {r['position']} | {r['price_m']:.0f}M | {opp} | {rng} | {reasons(r)} |")
    return "\n".join(lines)


if __name__ == "__main__":
    print(table([int(x) for x in sys.argv[1].split(",")]))
