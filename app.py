"""Court Vision – ממשק משתמש (Streamlit).
הרצה (במק): .venv/bin/streamlit run app.py   → נפתח בדפדפן ב-http://localhost:8501
הכלי ממליץ בלבד – לא מבצע שום שינוי בחשבון ספורט 5.
"""
import glob, os, subprocess
import pandas as pd
import streamlit as st

import optimizer as O
from explain import reasons, TEAM_HE

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
st.set_page_config(page_title="Court Vision", page_icon="🏀", layout="wide")
st.markdown("""<style>
div[data-testid="stMainBlockContainer"], div[data-testid="stSidebarContent"] {direction: rtl; text-align: right;}
section[data-testid="stSidebar"] {min-width: 300px;}
</style>""", unsafe_allow_html=True)
st.title("🏀 Court Vision")
st.caption("ראיית מגרש למחזור הבא · פנטזי יורוליג ספורט 5 · ממליץ בלבד – ההחלטה שלך")


@st.cache_data(ttl=60)
def load():
    pred = pd.read_csv(os.path.join(DATA, "predictions_next.csv"))
    own_p = os.path.join(DATA, "ownership.csv")
    if os.path.exists(own_p):
        pred = pred.merge(pd.read_csv(own_p), on="s5_id", how="left")
    squads = pd.read_csv(os.path.join(DATA, "squads.csv"))
    return pred, squads


def apply_overrides(df):
    p = os.path.join(DATA, "overrides.csv")
    if os.path.exists(p):
        ov = pd.read_csv(p)
        df = df.merge(ov[["s5_id", "mult"]], on="s5_id", how="left")
        df["pred"] = df["pred"] * df["mult"].fillna(1.0)
        df = df.drop(columns="mult")
    return df


pred, squads = load()
pred = apply_overrides(pred)

# ---------------- סרגל צד ----------------
with st.sidebar:
    st.header("הגדרות")
    team_name = st.selectbox("קבוצה", squads["team"].tolist())
    row = squads[squads["team"] == team_name].iloc[0]
    ids_txt = st.text_area("הסגל הנוכחי (s5 ids)", row["s5_ids"], help="9 מספרים מופרדים בפסיק – 8 שחקנים + מאמן")
    current = [int(x) for x in ids_txt.replace(" ", "").split(",") if x]
    if ids_txt.replace(" ", "") != str(row["s5_ids"]).replace(" ", "") and st.button("💾 שמירת הסגל (אחרי שעשית חילופים)"):
        squads.loc[squads["team"] == team_name, ["s5_ids", "updated"]] = [ids_txt.replace(" ", ""), pd.Timestamp.now().strftime("%Y-%m-%d")]
        squads.to_csv(os.path.join(DATA, "squads.csv"), index=False)
        st.cache_data.clear(); st.success("הסגל נשמר – ההרצה האוטומטית תשתמש בו.")
    names = pred.set_index("s5_id")["name"]
    st.caption("בסגל: " + ", ".join(str(names.get(i, i)) for i in current))
    max_tr = st.slider("חילופים מותרים", 0, 9, 3, help="9 = בונוס '9 חילופים'")
    chase = st.slider("רדיפה / בידול", -0.5, 1.0, 0.5, 0.1, help="0 = מקסימום תוחלת · חיובי = מבדל מהליגה · שלילי = שמירה על יתרון")
    coach_cap = st.slider("מחיר מקסימלי למאמן (M)", 5, 14, 7)
    others = squads[squads["team"] != team_name]
    avoid = []
    if len(others) and st.checkbox(f"לבדל מ-{', '.join(others['team'])}", value=True):
        for s in others["s5_ids"]:
            avoid += [int(x) for x in s.split(",")]
    st.divider()
    if st.button("🔄 רענון נתונים (משחקים, פציעות, חיזוי)"):
        with st.spinner("מושך נתונים ומריץ חיזוי… (1–3 דק׳)"):
            r = subprocess.run(["bash", "run_round.sh"], cwd=HERE, capture_output=True, text=True)
            st.code((r.stdout or "")[-1500:] + (r.stderr or "")[-800:])
        st.cache_data.clear()
    st.caption(f"חיזוי עודכן: {pd.Timestamp(os.path.getmtime(os.path.join(DATA, 'predictions_next.csv')), unit='s', tz='UTC').tz_convert('Asia/Jerusalem'):%d.%m %H:%M}")

tab_rec, tab_players, tab_bonus, tab_inj, tab_ov, tab_league = st.tabs(
    ["⭐ המלצה", "🔎 שחקנים", "🎁 בונוסים", "🩹 פציעות", "✍️ ההתאמות שלי", "🏆 ליגת החברים"])

ROLE_ORDER = {"קפטן": 0, "חמישייה": 1, "ספסל": 2, "מאמן": 3}
MULT = {"קפטן": 2, "חמישייה": 1, "ספסל": 0.5, "מאמן": 1}


def lineup_table(team):
    t = team.copy()
    t["למה"] = [reasons(r) for _, r in t.iterrows()]
    t["יריבה"] = t["opponent"].map(TEAM_HE).fillna("")
    t["טווח"] = [f"{l:.0f}–{h:.0f}" if pd.notna(l) else "" for l, h in zip(t["low"], t["high"])]
    return t[["role", "name", "position", "price_m", "יריבה", "pred", "טווח", "למה"]].rename(
        columns={"role": "תפקיד", "name": "שחקן", "position": "עמדה", "price_m": "מחיר", "pred": "חיזוי"})


with tab_rec:
    cur_team, _, _ = O.solve(pred, current, 0, 0.0)
    rec, _, status = O.solve(pred, current, max_tr, chase, avoid, 0.15, coach_cap)
    if status != "Optimal":
        st.error(f"לא נמצא הרכב חוקי ({status}). נסה להעלות את מחיר המאמן או את מספר החילופים.")
    else:
        e_cur = (cur_team["pred"] * cur_team["role"].map(MULT)).sum()
        e_rec = (rec["pred"] * rec["role"].map(MULT)).sum()
        c1, c2, c3 = st.columns(3)
        c1.metric("הסגל הנוכחי (סידור מיטבי)", f"{e_cur:.1f}")
        c2.metric("עם ההמלצה", f"{e_rec:.1f}", f"{e_rec - e_cur:+.1f}")
        c3.metric("תקציב", f"{rec['price_m'].sum():.0f}M / 100M")
        outs = pred[pred["s5_id"].isin(current) & ~pred["s5_id"].isin(rec["s5_id"])]
        ins = rec[~rec["s5_id"].isin(current)]
        if len(ins):
            st.subheader("החילופים המוצעים")
            st.markdown("**יוצאים:** " + " · ".join(f"{r.name} ({r.pred:.1f})" for r in outs.itertuples()))
            st.markdown("**נכנסים:** " + " · ".join(f"{r.name} ({r.pred:.1f})" for r in ins.itertuples()))
        else:
            st.info("בלי חילופים – רק סידור חמישייה/ספסל/קפטן.")
        st.subheader("ההרכב")
        st.dataframe(lineup_table(rec), hide_index=True, use_container_width=True)
        # בדיקת חוקיות
        stt = rec[rec["role"].isin(["קפטן", "חמישייה"])]; bn = rec[rec["role"] == "ספסל"]
        checks = {
            "תקציב ≤ 100M": rec["price_m"].sum() <= 100,
            "חמישייה: 1-3 G, 1-3 F, 1-2 C": all(O.START_BOUNDS[p][0] <= (stt["position"] == p).sum() <= O.START_BOUNDS[p][1] for p in O.START_BOUNDS),
            "ספסל: G+F+C": sorted(bn["position"]) == ["C", "F", "G"],
            "עד 2 מכל קבוצה (כולל מאמן)": rec.groupby("team_id").size().max() <= 2,
            f"חילופים: {len(ins)} (מותר {max_tr})": len(ins) <= max_tr,
        }
        st.caption(" · ".join(("✅ " if v else "❌ ") + k for k, v in checks.items()))
        st.caption("המחירים בספורט 5 קבועים כל העונה, כך שמכירה מחזירה בדיוק את מחיר הקנייה.")

with tab_players:
    c1, c2, c3 = st.columns(3)
    posf = c1.multiselect("עמדה", ["G", "F", "C", "Coach"], ["G", "F", "C"])
    maxp = c2.slider("מחיר עד", 5, 17, 17)
    q = c3.text_input("חיפוש שם")
    v = pred[pred["position"].isin(posf) & (pred["price_m"] <= maxp)]
    if q:
        v = v[v["name"].str.contains(q)]
    v = v.assign(ערך_למיליון=(v["pred"] / v["price_m"]).round(2), יריבה=v["opponent"].map(TEAM_HE))
    cols = ["name", "team", "position", "price_m", "יריבה", "pred", "low", "high", "ערך_למיליון"] + (["own"] if "own" in v else []) + ["why_last3", "why_season", "why_min5", "injury"]
    st.dataframe(v.sort_values("pred", ascending=False)[[c for c in cols if c in v.columns]], hide_index=True, use_container_width=True, height=420)
    st.subheader("כושר שחקן")
    pick = st.selectbox("שחקן", v.sort_values("pred", ascending=False)["name"].tolist()[:200])
    el = pred.loc[pred["name"] == pick, "el_player"].iloc[0] if pick else None
    if isinstance(el, str):
        pg = pd.read_csv(os.path.join(DATA, "player_games_E2026.csv"))
        g = pg[(pg["player"] == el) & (pg["minutes"] > 0)].sort_values("round")
        st.line_chart(g.set_index("round")[["s5_pts", "minutes"]])
        st.caption(f"ממוצע עונה {g['s5_pts'].mean():.1f} · 3 אחרונים {g['s5_pts'].tail(3).mean():.1f} · דקות אחרונות {g['minutes'].tail(3).round(0).tolist()}")

with tab_bonus:
    p = os.path.join(HERE, "bonus-plan.md")
    if os.path.exists(p):
        txt = open(p, encoding="utf-8").read()
        st.markdown(txt.split("## הטבלה המלאה")[0])
    bp = os.path.join(DATA, "bonus_plan.csv")
    if os.path.exists(bp):
        st.dataframe(pd.read_csv(bp), hide_index=True, use_container_width=True)

with tab_inj:
    files = sorted(glob.glob(os.path.join(DATA, "injury", "status_round*.csv")))
    if files:
        f = files[-1]
        st.caption(os.path.basename(f) + " · מקור: Eurohoops / הדוח הרשמי של היורוליג")
        inj = pd.read_csv(f)
        stf = st.multiselect("סטטוס", ["OUT", "GTD", "RETURN", "INACTIVE", "INFO"], ["OUT", "GTD", "RETURN"])
        st.dataframe(inj[inj["status"].isin(stf)], hide_index=True, use_container_width=True)
    else:
        st.info("עוד לא נמשך דוח פציעות. לחץ 'רענון נתונים'.")

with tab_ov:
    st.markdown("הידע שלך נכנס לחיזוי: **mult** = כפולה לחיזוי (0 = לא לבחור בכלל, 0.6 = פחות דקות, 1.2 = מאמין בו).")
    p = os.path.join(DATA, "overrides.csv")
    ov = pd.read_csv(p) if os.path.exists(p) else pd.DataFrame(columns=["s5_id", "mult", "note"])
    ov = ov.merge(pred[["s5_id", "name"]], on="s5_id", how="left")
    edited = st.data_editor(ov[["s5_id", "name", "mult", "note"]], num_rows="dynamic", hide_index=True, use_container_width=True)
    if st.button("💾 שמירה"):
        edited[["s5_id", "mult", "note"]].dropna(subset=["s5_id"]).to_csv(p, index=False)
        st.cache_data.clear(); st.success("נשמר. ההמלצה מתעדכנת.")

with tab_league:
    p = os.path.join(HERE, "..", "materials")
    fl = sorted(glob.glob(os.path.join(p, "friends-league-*.md")))
    if fl:
        st.markdown(open(fl[-1], encoding="utf-8").read())
