"""Writes data/heartbeat.json: proof the Mac was awake + everything the cloud backup needs if it isn't
(next deadline, both squads with names, latest injury status). Pushed to GitHub by catchup.sh."""
import datetime as dt, json, os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, "data")


def main():
    g = json.load(open(os.path.join(D, "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]
    rs = [x for x in g if x["phaseType"]["code"] == "RS" and not x["played"]]
    r = min(x["round"] for x in rs); games = sorted([x for x in rs if x["round"] == r], key=lambda x: x["utcDate"])
    first = dt.datetime.fromisoformat(games[0]["utcDate"].replace("Z", "+00:00"))
    p = pd.read_csv(os.path.join(D, "predictions_next.csv")).drop_duplicates("s5_id").set_index("s5_id")
    sq = pd.read_csv(os.path.join(D, "squads.csv"))
    teams = {}
    for _, row in sq.iterrows():
        ids = [int(x) for x in str(row["s5_ids"]).split(",")]
        teams[row["team"]] = [{"s5_id": i, "name_he": p.at[i, "name"] if i in p.index else None,
                               "el": p.at[i, "el_player"] if i in p.index and isinstance(p.at[i, "el_player"], str) else None,
                               "team": p.at[i, "team"] if i in p.index else None, "pos": p.at[i, "position"] if i in p.index else None,
                               "injury": p.at[i, "injury"] if i in p.index and isinstance(p.at[i, "injury"], str) else None,
                               "p_play": float(p.at[i, "p_play"]) if i in p.index and pd.notna(p.at[i, "p_play"]) else None} for i in ids]
    hb = {"mac_last_seen": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "round": r,
          "deadline_utc": (first - dt.timedelta(minutes=30)).isoformat(), "first_game_utc": first.isoformat(),
          "games": [f'{x["local"]["club"]["name"]} vs {x["road"]["club"]["name"]} {x["utcDate"]}' for x in games], "squads": teams}
    json.dump(hb, open(os.path.join(D, "heartbeat.json"), "w"), ensure_ascii=False, indent=1)
    print("heartbeat", hb["mac_last_seen"], "round", r, "deadline", hb["deadline_utc"])


if __name__ == "__main__":
    main()
