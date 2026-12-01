"""Court Vision – injury details: when it happened, expected return, and what it means for the next round.
Reads the parsed status file (status_round<N>.csv) + the Eurohoops HTML (for the publish date) + the season schedule,
and adds: injury, since_round, since_date, return_from, return_to, return_note, next_round, next_status.
Usage: python3 injury_details.py [N]   (default: latest status file)  – rewrites the status CSV in place.
"""
import datetime as dt, glob, json, os, re, sys
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, "data")
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "a few": 2}
BODY = r"(achilles|knee|ankle|hamstring|calf|thigh|quadriceps|meniscus|adductor|groin|hip|back|shoulder|wrist|hand|finger|foot|toe|oblique|abdominal|psoas|concussion|illness|virus|flu|health problem|muscle|tendon|ligament|acl|fracture)"


def round_dates():
    g = json.load(open(os.path.join(D, "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]
    rd = {}
    for x in g:
        if x["phaseType"]["code"] != "RS":
            continue
        d = dt.date.fromisoformat(x["utcDate"][:10]); r = x["round"]
        rd[r] = min(rd.get(r, d), d)
    nxt = min(x["round"] for x in g if x["phaseType"]["code"] == "RS" and not x["played"])
    return rd, nxt


def report_date(rnd):
    f = os.path.join(D, "injury", f"eurohoops_round{rnd}.html")
    try:
        m = re.search(r'article:published_time" content="(\d{4}-\d\d-\d\d)', open(f, encoding="utf-8", errors="ignore").read())
        return dt.date.fromisoformat(m.group(1))
    except Exception:
        return None


def num(s):
    s = s.lower().strip()
    return int(s) if s.isdigit() else NUM.get(s)


def details(text, status, rd, nxt, rep):
    t = text.replace("’", "'"); low = t.lower(); yr = rep.year if rep else dt.date.today().year
    out = {"injury": None, "since_round": None, "since_date": None, "return_from": None, "return_to": None, "return_note": None}
    sm = re.search(r"surgery on his (?:left |right )?" + BODY, low)
    if sm:
        extra = re.search(r"torn (meniscus|acl|ligament|tendon)", low)
        out["injury"] = f"{sm.group(1)} surgery" + (f" ({extra.group(0)})" if extra else "")
    m = None if sm else re.search(r"\((" + BODY + r"[^)]*)\)", low) or re.search(r"(?:with|after|suffered|has|dealing with)\s+(?:an?\s+)?(?:[a-z-]+\s){0,4}?" + BODY + r"(?:\s(?:injury|surgery|tear|sprain|strain|problem))?", low)
    if m:
        inj = re.sub(r"^(with|after|suffered|has|dealing with)\s+(an?\s+)?", "", m.group(0).strip("() ")).strip()
        out["injury"] = re.sub(r"^(been sidelined with|been out with|had)\s+(an?\s+)?", "", inj)
    # since when
    since = []
    for pat, shift in [(r"(?:suffered|sustained|injur\w+)[^.|]*?\bin round (\d+)", 0), (r"last played in round (\d+)", 1),
                       (r"(?:before|ahead of) round (\d+)", 0), (r"ruled out (?:for|in) round (\d+)", 0),
                       (r"missed rounds? (\d+)", 0), (r"not on the gameday roster in rounds? (\d+)", 0)]:
        since += [int(x) + shift for x in re.findall(pat, low)]
    ann = re.search(r"announced on (" + "|".join(MONTHS) + r") (\d{1,2})", low)
    ann_date = dt.date(yr, MONTHS[ann.group(1)], int(ann.group(2))) if ann else None
    if ann_date and rep and ann_date > rep:
        ann_date = ann_date.replace(year=yr - 1)
    if since:
        r0 = min(since); out["since_round"] = r0; out["since_date"] = rd.get(r0).isoformat() if rd.get(r0) else None
    elif re.search(r"(not (played|featured).{0,30}this season|so far this season)", low):
        out["return_note"] = "Has not played this season"
    base = ann_date or (rd.get(out["since_round"]) if out["since_round"] else None) or rep
    # expected return
    m = re.search(r"(?:for|out|sidelined)[^.|]{0,25}?\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)(?:\s*-\s*(\d+))?\s*(week|month)s?", low)
    if m and base:
        a = num(m.group(1)); b = int(m.group(2)) if m.group(2) else a; unit = 7 if m.group(3) == "week" else 30.4
        out["return_from"] = (base + dt.timedelta(days=round(a * unit))).isoformat()
        out["return_to"] = (base + dt.timedelta(days=round(b * unit))).isoformat()
        out["return_note"] = f"{m.group(1)}{'-' + m.group(2) if m.group(2) else ''} {m.group(3)}s from {base:%b %d}"
    m = re.search(r"until (?:the )?(end of |mid-|early |late )?(" + "|".join(MONTHS) + ")", low)
    if m and not out["return_from"]:
        mo = MONTHS[m.group(2)]; y = yr + (1 if rep and mo < rep.month - 3 else 0); part = (m.group(1) or "").strip()
        d1 = {"end of": 24, "late": 20, "mid-": 12, "early": 1, "": 1}.get(part, 1); d2 = {"early": 10, "mid-": 20}.get(part, 28)
        out["return_from"] = dt.date(y, mo, d1).isoformat(); out["return_to"] = dt.date(y, mo, d2).isoformat()
        out["return_note"] = f"Until {part + ' ' if part else ''}{m.group(2).title()}"
    m = re.search(r"reevaluated in (\w+) weeks?", low)
    if m and not out["return_from"] and rep:
        w = num(m.group(1)) or 2
        out["return_from"] = (rep + dt.timedelta(days=7 * w)).isoformat(); out["return_note"] = f"Re-evaluated in {w} weeks"
    if re.search(r"rest of the season|season-ending|out for the season", low):
        out["return_from"] = out["return_to"] = None; out["return_note"] = "Out for the season"
    avail = [int(x) for x in re.findall(r"available for rounds? (\d+)", low)] + [int(x) for x in re.findall(r"(?:debut|return) in round (\d+)", low)]
    # next-round relevance
    nd = rd.get(nxt)
    rf = dt.date.fromisoformat(out["return_from"]) if out["return_from"] else None
    rt = dt.date.fromisoformat(out["return_to"]) if out["return_to"] else rf
    only_current = bool(re.search(r"(ruled out|sidelined) for (?:[a-z'‘’ ]+?game|round " + str(nxt - 1) + r")", low))
    if out["return_note"] == "Out for the season":
        ns = "Out"
    elif rf and nd:
        ns = "Out" if rf > nd else ("Doubtful" if rt and rt >= nd else "Likely back")
    elif (ret := [int(x) for x in re.findall(r"returned to action in round (\d+)", low)]) and max(ret) >= (out["since_round"] or 0):
        ns = "Available"
    elif status == "RETURN" or any(a >= nxt - 1 for a in avail):
        ns = "Available"
    elif status == "OUT" and re.search(r"(ever since|surgery|tear\b|torn|fracture)", low):
        ns = "Out"
    elif status == "OUT" and (only_current or (re.search(r"did (?:play|feature) in the [a-z ]+league this past weekend", low) and not re.search(r"did not (?:play|feature) in the", low))):
        ns = "Doubtful"
    elif status == "OUT":
        ns = "Out"
    elif status == "GTD":
        ns = "Doubtful"
    elif status == "INACTIVE":
        ns = "Unlikely" if re.search(r"(not on the gameday roster|last played|missed|didn't play in round)", low) else "Watch"
    else:
        ns = "Watch"
    out["next_round"] = nxt; out["next_status"] = ns
    return out


def enrich(rnd=None):
    files = sorted(glob.glob(os.path.join(D, "injury", "status_round[0-9]*.csv")), key=lambda f: int(re.findall(r"\d+", os.path.basename(f))[0]))
    f = os.path.join(D, "injury", f"status_round{rnd}.csv") if rnd else files[-1]
    rnd = rnd or re.findall(r"\d+", os.path.basename(f))[0]
    df = pd.read_csv(f); rd, nxt = round_dates(); rep = report_date(rnd)
    det = pd.DataFrame([details(str(t), s, rd, nxt, rep) for t, s in zip(df["text"], df["status"])])
    df = pd.concat([df.drop(columns=[c for c in det.columns if c in df.columns]), det], axis=1)
    df["report_date"] = rep.isoformat() if rep else None
    df.to_csv(f, index=False, encoding="utf-8-sig")
    return df


if __name__ == "__main__":
    out = enrich(sys.argv[1] if len(sys.argv) > 1 else None)
    print(out["next_status"].value_counts().to_string())
    print(out[["player", "status", "injury", "since_round", "return_from", "return_to", "next_status"]].to_string(index=False))
