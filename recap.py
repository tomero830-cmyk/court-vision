"""Court Vision – weekly recap card for the friends league (image + WhatsApp text).
Reads the newest materials/friends-league-*.json (after_round N, each team's round score) and the EuroLeague
box scores for round N. Writes ui/recaps/round<N>.png (1080×1080, rendered by macOS Quick Look) + round<N>.json.
Usage (on the Mac): .venv/bin/python recap.py
"""
import glob, html, json, os, random, subprocess, tempfile
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, "data"); OUT = os.path.join(HERE, "ui", "recaps")
MINE = {"TP8", "TP23"}


def nice(el):
    last, _, first = el.partition(",")
    fix = lambda w: w.upper() if len(w) <= 2 else w.title()
    return " ".join(fix(w) for w in f"{first.strip()} {last.strip()}".split())


def build():
    L = json.load(open(sorted(glob.glob(os.path.join(HERE, "..", "materials", "friends-league-*.json")))[-1], encoding="utf-8"))
    n = L["after_round"]; t = pd.DataFrame(L["teams"]); t["name"] = t["name"].str.strip()
    t["prev_rank"] = t["lastRoundTotal"].rank(ascending=False, method="min").astype(int)
    t["rank"] = t["total"].rank(ascending=False, method="min").astype(int)
    t = t.sort_values("total", ascending=False)
    best = t.loc[t["round"].idxmax()]; worst = t.loc[t["round"].idxmin()]; avg = t["round"].mean()
    mover = t.assign(d=t["prev_rank"] - t["rank"]).sort_values("d", ascending=False).iloc[0]
    pg = pd.read_csv(os.path.join(D, "player_games_E2026.csv")); r = pg[pg["round"] == n]
    potr = r.loc[r["s5_pts"].idxmax()] if len(r) else None
    leader = t.iloc[0]
    rnd = random.Random(n)
    if leader["name"] == "the leader":
        trx = rnd.choice([f"the leader still on the throne – {int(leader['round'])} this round. Someone stop him.",
                          f"the leader: {int(leader['round'])} points and zero mercy.",
                          f"The crown stays with the leader ({int(leader['total']):,}). For now."]) if leader["round"] >= avg else \
              rnd.choice([f"the leader blinked: only {int(leader['round'])}. The door is open.", f"First crack in the the leader wall: {int(leader['round'])} this round."])
    else:
        trx = f"New king: {leader['name']}. the leader, your move."
    card = {"round": int(n), "league": L.get("name", ""), "winner": {"team": best["name"], "pts": int(best["round"])},
            "flop": {"team": worst["name"], "pts": int(worst["round"])}, "avg": round(float(avg), 1),
            "mover": {"team": mover["name"], "up": int(mover["prev_rank"] - mover["rank"])} if mover["prev_rank"] > mover["rank"] else None,
            "potr": {"name": nice(potr["player"]), "team": potr["team"], "pts": int(potr["s5_pts"])} if potr is not None else None,
            "table": [{"rank": int(x["rank"]), "team": x["name"], "total": int(x["total"]), "round": int(x["round"]), "mine": x["name"] in MINE} for _, x in t.iterrows()],
            "trx_line": trx}
    w = card["winner"]; f = card["flop"]
    card["text_en"] = (f"🏀 Round {n} recap – {card['league']}\n"
                       f"👑 Round king: {w['team']} – {w['pts']}\n🧱 Flop of the round: {f['team']} – {f['pts']}\n"
                       + (f"⭐ Player of the round: {card['potr']['name']} ({card['potr']['team']}) – {card['potr']['pts']}\n" if card["potr"] else "")
                       + (f"📈 Climber: {card['mover']['team']} (+{card['mover']['up']})\n" if card["mover"] else "")
                       + f"🔥 {trx}\n\nTable: " + " · ".join(f"{x['rank']}. {x['team']} {x['total']:,}" for x in card["table"][:4]))
    card["text_he"] = (f"🏀 סיכום מחזור {n} – {card['league']}\n"
                       f"👑 מלך המחזור: {w['team']} – {w['pts']}\n🧱 הפלופ של המחזור: {f['team']} – {f['pts']}\n"
                       + (f"⭐ שחקן המחזור: {card['potr']['name']} ({card['potr']['team']}) – {card['potr']['pts']}\n" if card["potr"] else "")
                       + (f"📈 הטיפוס הגדול: {card['mover']['team']} (+{card['mover']['up']})\n" if card["mover"] else "")
                       + "\nטבלה: " + " · ".join(f"{x['rank']}. {x['team']} {x['total']:,}" for x in card["table"][:4]))
    return card


def svg(card):
    e = html.escape
    rows = ""
    for i, x in enumerate(card["table"][:6]):
        y = 640 + i * 56
        col = "#E0894A" if x["mine"] else "#F7EFE8"
        rows += (f'<text x="96" y="{y}" class="r">{x["rank"]}</text><text x="150" y="{y}" class="t" fill="{col}">{e(x["team"].upper())}</text>'
                 f'<text x="760" y="{y}" class="t" text-anchor="end" fill="#B49C8A">+{x["round"]}</text><text x="984" y="{y}" class="t" text-anchor="end" fill="{col}">{x["total"]:,}</text>')
    p = card["potr"]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1080" viewBox="0 0 1080 1080">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1C120C"/><stop offset="1" stop-color="#0B0705"/></linearGradient>
<radialGradient id="pg" cx="0.1" cy="0" r="0.8"><stop offset="0" stop-color="#7B5CFF" stop-opacity="0.35"/><stop offset="1" stop-color="#7B5CFF" stop-opacity="0"/></radialGradient>
<radialGradient id="og" cx="1" cy="0.15" r="0.7"><stop offset="0" stop-color="#D9743A" stop-opacity="0.30"/><stop offset="1" stop-color="#D9743A" stop-opacity="0"/></radialGradient>
<linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#C8602A"/><stop offset="1" stop-color="#E8A25C"/></linearGradient>
<pattern id="wood" width="68" height="1080" patternUnits="userSpaceOnUse"><rect width="34" height="1080" fill="#3A2416"/><rect x="34" width="34" height="1080" fill="#41291A"/><rect x="33" width="1" height="1080" fill="#000" opacity=".25"/></pattern>
</defs>
<style>.h{{font-family:"Avenir Next Condensed","Helvetica Neue",sans-serif;font-weight:800}}.t{{font-family:"Avenir Next Condensed","Helvetica Neue",sans-serif;font-weight:700;font-size:34px}}.r{{font-family:"Avenir Next Condensed","Helvetica Neue",sans-serif;font-weight:700;font-size:30px;fill:#7D6656}}.l{{font-family:"Avenir Next","Helvetica Neue",sans-serif;font-weight:600;font-size:22px;letter-spacing:3px;fill:#B49C8A}}</style>
<rect width="1080" height="1080" fill="url(#bg)"/><rect width="1080" height="1080" fill="url(#pg)"/><rect width="1080" height="1080" fill="url(#og)"/>
<rect x="0" y="1000" width="1080" height="80" fill="url(#wood)" opacity=".9"/><rect x="0" y="1000" width="1080" height="2" fill="#F5E6D7" opacity=".6"/>
<g transform="translate(80,70) scale(0.9)" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="M70 20 A33 33 0 1 0 70 80" stroke="url(#g)" stroke-width="8"/><path d="M40 26 L55 66 L70 26" stroke="#FFF1E2" stroke-width="8"/><circle cx="55" cy="78" r="5" fill="#E8A25C" stroke="none"/></g>
<text x="190" y="118" class="h" font-size="40" fill="#F7EFE8" letter-spacing="2">COURT <tspan fill="#D9743A">VISION</tspan></text>
<text x="1000" y="118" text-anchor="start" font-family="Arial Hebrew, Helvetica Neue, sans-serif" font-size="26" font-weight="600" fill="#B49C8A" direction="rtl">{e(card["league"])}</text>
<text x="80" y="250" class="h" font-size="120" fill="#F7EFE8">ROUND {card["round"]}</text>
<text x="80" y="300" class="l">WEEKLY RECAP</text>
<rect x="80" y="340" width="440" height="190" rx="22" fill="none" stroke="#D9743A" stroke-opacity=".6" stroke-width="2"/>
<text x="110" y="385" class="l">ROUND KING</text><text x="110" y="450" class="h" font-size="54" fill="#E0894A">{e(card["winner"]["team"].upper())}</text><text x="110" y="505" class="t" fill="#F7EFE8">{card["winner"]["pts"]} pts</text>
<rect x="560" y="340" width="440" height="190" rx="22" fill="none" stroke="#8B6CFF" stroke-opacity=".6" stroke-width="2"/>
<text x="590" y="385" class="l">PLAYER OF THE ROUND</text><text x="590" y="450" class="h" font-size="44" fill="#B9A6FF">{e((p["name"] if p else "—").upper())}</text><text x="590" y="505" class="t" fill="#F7EFE8">{(str(p["pts"]) + " pts · " + p["team"]) if p else ""}</text>
<text x="80" y="590" class="l">FRIENDS LEAGUE · TOTAL</text><text x="760" y="590" class="l" text-anchor="end">ROUND</text>
{rows}
<text x="540" y="975" class="t" text-anchor="middle" fill="#E8B675" font-style="italic">{e(card["trx_line"])}</text>
</svg>'''


def main():
    os.makedirs(OUT, exist_ok=True)
    card = build(); n = card["round"]
    tmp = tempfile.mkdtemp(); sp = os.path.join(tmp, f"round{n}.svg")
    open(sp, "w", encoding="utf-8").write(svg(card))
    subprocess.run(["qlmanage", "-t", "-s", "1080", "-o", tmp, sp], capture_output=True, timeout=60)
    png = sp + ".png"
    if os.path.exists(png):
        os.replace(png, os.path.join(OUT, f"round{n}.png")); card["image"] = f"recaps/round{n}.png"
    open(os.path.join(OUT, f"round{n}.svg"), "w", encoding="utf-8").write(svg(card))
    json.dump(card, open(os.path.join(OUT, f"round{n}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(card["text_en"])


if __name__ == "__main__":
    main()
