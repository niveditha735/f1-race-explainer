"""build_season.py - builds data/<NN-race-name>.json for every race in season.json,
plus data/index.json (season menu) and data/warnings.json (everything odd we noticed).

Reads only raw/<session_key>/*.json. No internet needed.
Same structure as race.json, plus: result, retirements, did_not_start, disqualified,
periods (safety car / virtual safety car / red flag), notes, and per lap: status, out.
"""
import json
import re
import traceback
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

YEAR = 2024
ONLY = []  # e.g. [1, 8] builds only those rounds (handy for testing). [] = whole season.

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
OUT = HERE / "data"
OUT.mkdir(exist_ok=True)

DRV_RE = re.compile(r"\b(\d{1,2}) \([A-Z]{3}\)")
SC_MSGS = {"SAFETY CAR DEPLOYED", "SAFETY CAR IN THIS LAP", "VIRTUAL SAFETY CAR DEPLOYED",
           "VIRTUAL SAFETY CAR ENDING"}


def ts(series):
    try:
        return pd.to_datetime(series, utc=True, format="ISO8601")
    except (ValueError, TypeError):
        return pd.to_datetime(series, utc=True)


def clean(v):
    """NaN/None -> None, otherwise unchanged."""
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def text(v):
    return v if isinstance(v, str) else ""


def slugify(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def classify(cat, flag, msg):
    if cat == "Flag":
        if flag in ("YELLOW", "DOUBLE YELLOW"):
            return "yellow"
        if flag == "BLUE":
            return "blue"
        if flag == "CHEQUERED":
            return "chequered"
        if flag == "BLACK AND WHITE":
            return "warning_flag"
        if flag == "RED":
            return "red_flag"
        return None  # GREEN, CLEAR
    if cat in ("Drs", "SessionStatus"):
        return None
    if cat == "CarEvent":
        return "car_event"
    if "DRS" in msg:
        return None
    if cat == "SafetyCar" or msg in SC_MSGS:
        return "safety_car"
    if "TRACK LIMITS" in msg and "DELETED" in msg:
        return "track_limits"
    if "INCIDENT" in msg:
        return "incident"
    return "info"


def build_race(row):
    key = row["session_key"]
    folder = RAW / str(key)
    W = []  # (level, message)
    debug = []

    def warn(msg, level="warn"):
        W.append((level, msg))

    def load(ep):
        p = folder / f"{ep}.json"
        return json.loads(p.read_text()) if p.exists() else []

    laps = pd.DataFrame(load("laps"))
    stints = pd.DataFrame(load("stints"))
    drivers_raw = pd.DataFrame(load("drivers"))
    pos = pd.DataFrame(load("position"))
    pits = pd.DataFrame(load("pit"))
    rc = pd.DataFrame(load("race_control"))
    sr = load("session_result")
    for name, df in (("laps", laps), ("stints", stints), ("drivers", drivers_raw),
                     ("position", pos), ("race_control", rc)):
        if df.empty:
            raise ValueError(f"{name} data is empty")
    if pits.empty:
        pits = pd.DataFrame(columns=["driver_number", "lap_number", "pit_duration"])
        warn("No pit rows at all")

    # ---------- official result ----------
    sr_by = {int(r["driver_number"]): r for r in sr if r.get("driver_number") is not None}
    winner_row = next((r for r in sr if r.get("position") == 1), None)
    laps = laps[laps["lap_number"].notna()].copy()
    laps["lap_number"] = laps["lap_number"].astype(int)
    if winner_row and winner_row.get("number_of_laps"):
        total_laps = int(winner_row["number_of_laps"])
    else:
        total_laps = int(laps["lap_number"].max())
        warn("No official winner/lap count in session_result; used the largest lap number")
    laps = laps[laps["lap_number"] <= total_laps].drop_duplicates(["driver_number", "lap_number"]).copy()

    drivers_raw = drivers_raw.drop_duplicates("driver_number")
    raw_ids = {int(x) for x in drivers_raw["driver_number"]}
    ids = set(sr_by) if sr_by else raw_ids
    if sr_by and ids != raw_ids:
        warn(f"session_result drivers differ from drivers list: {sorted(ids ^ raw_ids)}")

    def flag_of(d, k):
        return bool(sr_by.get(d, {}).get(k))

    dns_ids = {d for d in ids if flag_of(d, "dns")}
    dsq_ids = {d for d in ids if flag_of(d, "dsq")}
    dnf_ids = {d for d in ids if flag_of(d, "dnf") and d not in dns_ids}
    grid_ids = ids - dns_ids
    nlaps = {d: int(sr_by[d].get("number_of_laps") or 0) for d in sr_by}
    out_after = {d: nlaps[d] for d in dnf_ids if nlaps[d] < total_laps}

    def srpos(d):
        p = sr_by.get(d, {}).get("position")
        return p if isinstance(p, (int, float)) else 99

    # ---------- lap cutoffs ----------
    laps["start"] = ts(laps["date_start"])
    laps["dur"] = pd.to_timedelta(laps["lap_duration"], unit="s")
    laps["end_calc"] = laps["start"] + laps["dur"]
    nxt = laps[["driver_number", "lap_number", "start"]].copy()
    nxt["lap_number"] = nxt["lap_number"] - 1
    nxt = nxt.rename(columns={"start": "next_start"})
    laps = laps.merge(nxt, on=["driver_number", "lap_number"], how="left")
    laps["end"] = laps["next_start"].fillna(laps["end_calc"])
    cut = laps.groupby("lap_number")["end"].min().reindex(range(1, total_laps + 1))
    arr = np.array([x.value if pd.notna(x) else np.nan for x in cut], dtype="float64")
    nbad = int(np.isnan(arr).sum())
    if nbad == len(arr):
        raise ValueError("No lap has a usable end time")
    if nbad:
        warn(f"{nbad} lap(s) had no end time; interpolated: {[int(i) + 1 for i in np.where(np.isnan(arr))[0]]}")
        arr = pd.Series(arr).interpolate(limit_direction="both").to_numpy()
    if (np.diff(arr) < 0).any():
        warn("Lap cutoffs went backwards at laps "
             f"{[int(i) + 2 for i in np.where(np.diff(arr) < 0)[0]]}; forced increasing")
        arr = np.maximum.accumulate(arr)
    cuts = pd.DatetimeIndex(pd.to_datetime(arr.astype("int64"), utc=True))

    start1 = laps.loc[laps["lap_number"] == 1, "start"].min()
    rc["t"] = ts(rc["date"])
    if pd.isna(start1):
        start1 = rc.loc[rc["message"] == "SESSION STARTED", "t"].min()
        warn("Lap 1 had no start time; used SESSION STARTED instead")
    if pd.isna(start1):
        raise ValueError("Cannot find the race start time")

    def lap_of(t):
        i = int(cuts.searchsorted(t, side="left"))
        return total_laps if i >= len(cuts) else i + 1

    # ---------- drivers ----------
    drivers = {}
    by_num = {int(r["driver_number"]): r for _, r in drivers_raw.iterrows()}
    for d in sorted(ids):
        r = by_num.get(d)
        if r is None:
            warn(f"Driver {d} not in drivers list")
            drivers[str(d)] = {"code": str(d), "name": None, "team": None, "colour": None}
        else:
            drivers[str(d)] = {"code": clean(r.get("name_acronym")), "name": clean(r.get("full_name")),
                               "team": clean(r.get("team_name")), "colour": clean(r.get("team_colour"))}
        drivers[str(d)]["status"] = ("dns" if d in dns_ids else "dsq" if d in dsq_ids
                                     else "dnf" if d in dnf_ids else "finished")

    # ---------- stints ----------
    stint_map = {}
    for drv, g in stints.sort_values(["driver_number", "stint_number"]).groupby("driver_number"):
        drv = int(drv)
        rows = []
        for _, s in g.iterrows():
            ls = int(s["lap_start"]) if pd.notna(s["lap_start"]) else (1 if not rows else None)
            default_end = max(out_after.get(drv, total_laps), 1)
            le = int(s["lap_end"]) if pd.notna(s["lap_end"]) else default_end
            if pd.isna(s["tyre_age_at_start"]):
                warn(f"Driver {drv} stint {s['stint_number']}: no tyre_age_at_start, assumed 0", "info")
            age0 = int(s["tyre_age_at_start"]) if pd.notna(s["tyre_age_at_start"]) else 0
            if ls is None:
                warn(f"Driver {drv} stint {s['stint_number']}: no lap_start, skipped")
                continue
            comp = s["compound"] if isinstance(s["compound"], str) and s["compound"] else "UNKNOWN"
            if comp == "UNKNOWN":
                warn(f"Driver {drv} stint {s['stint_number']}: tyre compound unknown", "info")
            rows.append({"start": ls, "end": le, "compound": comp, "age0": age0})
        stint_map[drv] = rows

    def stint_at(drv, lap):
        for s in stint_map.get(drv, []):
            if s["start"] <= lap <= s["end"]:
                return s
        return None

    # ---------- positions ----------
    pos["t"] = ts(pos["date"])
    pos = pos.sort_values("t")

    def order_at(t, L):
        alive = [d for d in grid_ids if not (d in out_after and L > out_after[d])]
        gone = sorted((d for d in grid_ids if d not in alive), key=lambda d: (-nlaps.get(d, 0), srpos(d)))
        snap = pos[pos["t"] <= t].groupby("driver_number").last()
        have = [d for d in alive if d in snap.index]
        miss = [d for d in alive if d not in snap.index]
        sn = snap.loc[have].sort_values("position")
        if miss:
            warn(f"Lap {L}: no position data yet for {miss}; put last")
        if sn["position"].duplicated().any():
            warn(f"Lap {L}: duplicate positions among running cars", "info")
        return [int(d) for d in sn.index] + sorted(miss) + gone

    # ---------- pits ----------
    pit_by_lap = {}
    pits["pit_s"] = pd.to_numeric(pits["pit_duration"], errors="coerce")
    for _, p in pits.iterrows():
        if pd.isna(p["driver_number"]) or pd.isna(p["lap_number"]):
            warn("Pit row without driver or lap, skipped")
            continue
        drv, lap = int(p["driver_number"]), int(p["lap_number"])
        rows_d = stint_map.get(drv, [])
        j = next((k for k in range(1, len(rows_d)) if rows_d[k]["start"] == lap + 1), None)  # lap = in-lap
        if j is None:
            j = next((k for k in range(1, len(rows_d)) if rows_d[k]["start"] == lap), None)  # lap = out-lap
            if j is not None:
                warn(f"Pit driver {drv} lap {lap}: lap number is the out-lap; counted on lap {lap - 1 if lap > 1 else 1}",
                     "info")
        if j is None:
            warn(f"Pit driver {drv} lap {lap}: cannot match to any stint change")
            continue
        old, new = rows_d[j - 1], rows_d[j]
        lap = max(new["start"] - 1, 1)  # the lap the car came in
        pit_by_lap.setdefault(lap, []).append({
            "driver": drv,
            "pit_seconds": None if pd.isna(p["pit_s"]) else round(float(p["pit_s"]), 1),
            "from": {"compound": old["compound"], "age": old["age0"] + (lap - old["start"]) + 1},
            "to": {"compound": new["compound"], "age_at_fit": new["age0"]},
        })
    notes = []
    pit_counts = pits.groupby("driver_number").size().to_dict()
    mism = [(d, len(r) - 1, int(pit_counts.get(d, 0))) for d, r in stint_map.items()
            if len(r) - 1 != pit_counts.get(d, 0)]
    if mism:
        warn("Stint changes vs pit rows differ: " + ", ".join(f"car {d}: {a} vs {b}" for d, a, b in mism))
        notes.append("Pit-stop data is incomplete for this race: some tyre changes have no pit record "
                     "(or the reverse), so the pit-stop count may be off.")

    # ---------- race control: periods ----------
    rcs = rc.sort_values("t").to_dict("records")
    periods, opened = [], {}

    def close(kind, t, why, inferred=False):
        p = opened.pop(kind, None)
        if p is None:
            return
        p["end_lap"] = max(lap_of(t), p["start_lap"])
        p["end_text"] = why
        if inferred:
            p["inferred_end"] = True
            warn(f"{kind} period starting lap {p['start_lap']} had no end message; "
                 f"ended at lap {p['end_lap']} by: {why}", "warn" if why == "race end" else "info")
        periods.append(p)

    def open_(kind, t, why):
        if kind not in opened:
            opened[kind] = {"kind": kind, "start_lap": lap_of(t), "start_text": why}

    for i, r in enumerate(rcs):
        t = r["t"]
        msg, cat, flag = text(r.get("message")).strip().upper(), text(r.get("category")), text(r.get("flag"))
        if t < start1 and not ("RED" in opened or (cat == "Flag" and flag == "RED")):
            continue  # red flags before the (re)start still count
        scope = text(r.get("scope")) or "Track"
        if cat == "Flag" and flag == "RED":
            close("SC", t, "red flag")
            close("VSC", t, "red flag")
            open_("RED", t, msg)
            debug.append([(text(x.get("category")), text(x.get("flag")), text(x.get("scope")),
                           text(x.get("message"))[:70]) for x in rcs[i + 1:i + 11]])
        elif cat == "Flag" and flag == "CHEQUERED":
            for k in list(opened):
                close(k, t, "chequered flag")
        elif "RED" in opened and ("RACE WILL RESUME" in msg or "ORDER FOR RESTART" in msg
                                  or (cat == "SessionStatus" and ("STARTED" in msg or "RESUM" in msg))):
            close("RED", t, msg)
        elif msg == "SAFETY CAR DEPLOYED":
            close("RED", t, msg, inferred=True)
            close("VSC", t, msg, inferred=True)
            open_("SC", t, msg)
        elif msg == "SAFETY CAR IN THIS LAP":
            if "SC" in opened:
                close("SC", t, msg)
            else:
                warn(f"'{msg}' with no open safety car")
        elif msg == "VIRTUAL SAFETY CAR DEPLOYED":
            open_("VSC", t, msg)
        elif msg == "VIRTUAL SAFETY CAR ENDING":
            if "VSC" in opened:
                close("VSC", t, msg)
            else:
                warn(f"'{msg}' with no open VSC")
        elif cat == "Flag" and flag in ("GREEN", "CLEAR") and scope == "Track":
            close("VSC", t, "green flag", inferred=True)
            close("RED", t, "green flag", inferred=True)
    for k in list(opened):
        close(k, cuts[-1], "race end", inferred=True)
    periods.sort(key=lambda p: (p["start_lap"], p["kind"]))

    def status_at(L):
        ks = {p["kind"] for p in periods if p["start_lap"] <= L <= p["end_lap"]}
        for k in ("RED", "SC", "VSC"):
            if k in ks:
                return k
        return "GREEN"

    n_red_pits = 0
    red_laps = {L for L in range(1, total_laps + 1) if status_at(L) == "RED"}
    for lap, lst in pit_by_lap.items():
        if lap in red_laps:
            for pp in lst:
                pp["red_flag"] = True
                n_red_pits += 1
    if n_red_pits:
        notes.append(f"{n_red_pits} pit-lane tyre change(s) happened under a red flag; they are marked "
                     "red_flag=true and are free changes, not normal pit stops.")
    if any(p["kind"] == "RED" for p in periods):
        notes.append("The race was red-flagged; lap times and the lap containing the red flag include the stoppage.")

    # ---------- race control: events ----------
    events_by_lap = {}
    for r in rcs:
        msg = text(r.get("message"))
        kind = classify(text(r.get("category")), text(r.get("flag")), msg)
        if kind is None or (r["t"] < start1 and kind != "red_flag"):
            continue
        drvs = []
        dn = clean(r.get("driver_number"))
        if dn is not None:
            drvs.append(int(dn))
        drvs += [int(x) for x in DRV_RE.findall(msg) if int(x) not in drvs]
        idx = int(cuts.searchsorted(r["t"], side="left"))
        late = idx >= len(cuts)
        lap = total_laps if late else idx + 1
        ev = {"kind": kind, "text": msg, "drivers": drvs, "time": r["t"].isoformat()}
        if late:
            ev["after_finish"] = True
        events_by_lap.setdefault(lap, []).append(ev)

    retirements = []
    for d, n in sorted(out_after.items(), key=lambda kv: (kv[1], kv[0])):
        rl = n + 1
        retirements.append({"driver": d, "lap": rl, "laps_completed": n})
        t0 = start1 if n == 0 else cuts[n - 1]
        code = drivers[str(d)]["code"]
        events_by_lap.setdefault(rl, []).append({
            "kind": "retirement", "text": f"{code} retired", "drivers": [d],
            "time": t0.isoformat(), "approx": True})

    # ---------- official final order ----------
    final_order = None
    if sr_by:
        fin = sorted((d for d in grid_ids if d not in dnf_ids and d not in dsq_ids), key=srpos)
        dsq = sorted(d for d in grid_ids if d in dsq_ids)
        dnf = sorted((d for d in grid_ids if d in dnf_ids), key=lambda d: (-nlaps.get(d, 0), srpos(d)))
        final_order = fin + dsq + dnf
    else:
        warn("No session_result: final order comes from tracking data and may be off")

    # ---------- assemble ----------
    missing_stint = set()
    laps_out = []
    for L in range(0, total_laps + 1):
        t = start1 if L == 0 else cuts[L - 1]
        order = order_at(t, L)
        if L == total_laps and final_order:
            fin_set = {d for d in grid_ids if d not in dnf_ids and d not in dsq_ids}
            tracked = [d for d in order if d in fin_set]
            official = [d for d in final_order if d in fin_set]
            if tracked != official:
                diff = [i + 1 for i, (a, b) in enumerate(zip(tracked, official)) if a != b]
                warn(f"Tracking order at the finish differs from official result at places {diff}; "
                     "used the official result", "info")
            order = final_order
        tyres = {}
        for drv in order:
            eff = max(L, 1)
            if drv in out_after:
                eff = max(1, min(eff, out_after[drv]))
            s = stint_at(drv, eff)
            if s is None and stint_map.get(drv) and eff > stint_map[drv][-1]["end"]:
                s = stint_map[drv][-1]
            if s is None:
                if drv not in missing_stint:
                    missing_stint.add(drv)
                    warn(f"Driver {drv}: no stint data from lap {L}")
                continue
            last_lap = min(eff, s["end"])
            age = s["age0"] if L == 0 else s["age0"] + (last_lap - s["start"]) + 1
            tyres[str(drv)] = {"compound": s["compound"], "age": age}
        laps_out.append({
            "lap": L, "order": order, "tyres": tyres,
            "pits": pit_by_lap.get(L, []), "events": events_by_lap.get(L, []),
            "status": "GREEN" if L == 0 else status_at(L),
            "out": [d for d in order if d in out_after and L > out_after[d]],
        })

    result = []
    for r in sorted(sr, key=lambda r: (srpos(int(r["driver_number"])), int(r["driver_number"]))):
        result.append({"position": clean(r.get("position")), "driver": int(r["driver_number"]),
                       "laps": clean(r.get("number_of_laps")), "dnf": bool(r.get("dnf")),
                       "dns": bool(r.get("dns")), "dsq": bool(r.get("dsq")),
                       "gap": clean(r.get("gap_to_leader")), "points": clean(r.get("points"))})

    race = {
        "race": {"name": f"{row['meeting_name']} {YEAR}", "round": row["round"], "session_key": key,
                 "total_laps": total_laps, "country": row.get("country"), "circuit": row.get("circuit"),
                 "date": row.get("date"), "source": "OpenF1 (api.openf1.org)"},
        "drivers": drivers, "result": result, "periods": periods, "retirements": retirements,
        "did_not_start": sorted(dns_ids), "disqualified": sorted(dsq_ids),
        "notes": notes, "laps": laps_out,
    }
    return race, W, debug


def main():
    season = json.loads((HERE / "season.json").read_text())
    index, all_warn, failures, debugs = [], {}, [], {}
    print(f"Building {'rounds ' + str(ONLY) if ONLY else 'all ' + str(len(season)) + ' races'}...\n")
    for row in season:
        if ONLY and row["round"] not in ONLY:
            continue
        name = row["meeting_name"]
        try:
            race, W, debug = build_race(row)
        except Exception as e:
            failures.append((row["round"], name, repr(e)))
            traceback.print_exc()
            print(f"{row['round']:>2} {name}: FAILED {e!r}")
            continue
        fname = f"{row['round']:02d}-{slugify(name)}.json"
        path = OUT / fname
        path.write_text(json.dumps(race, separators=(",", ":")))
        all_warn[name] = W
        if debug:
            debugs[name] = debug
        winner = next((r for r in race["result"] if r["position"] == 1), None)
        wd = race["drivers"].get(str(winner["driver"])) if winner else None
        n_warn = sum(1 for lv, _ in W if lv == "warn")
        n_info = len(W) - n_warn
        pc = {k: sum(1 for p in race["periods"] if p["kind"] == k) for k in ("SC", "VSC", "RED")}
        index.append({
            "round": row["round"], "name": race["race"]["name"], "file": f"data/{fname}",
            "country": row.get("country"), "circuit": row.get("circuit"), "date": row.get("date"),
            "total_laps": race["race"]["total_laps"],
            "winner": wd and {k: wd[k] for k in ("code", "name", "team", "colour")},
            "safety_cars": pc["SC"], "virtual_safety_cars": pc["VSC"], "red_flags": pc["RED"],
            "retirements": len(race["retirements"]),
            "warnings": n_warn,
        })
        print(f"{row['round']:>2} {name:<28} laps={race['race']['total_laps']:<3} {path.stat().st_size // 1024:>3} KB  "
              f"SC={pc['SC']} VSC={pc['VSC']} RED={pc['RED']} out={len(race['retirements'])} "
              f"dns={len(race['did_not_start'])} dsq={len(race['disqualified'])}  "
              f"winner={wd['code'] if wd else '?'}  warnings={n_warn} (+{n_info} info)")

    (OUT / "index.json").write_text(json.dumps({"year": YEAR, "races": sorted(index, key=lambda r: r["round"])},
                                               indent=1))
    (OUT / "warnings.json").write_text(json.dumps(
        {k: [{"level": lv, "msg": m} for lv, m in v] for k, v in all_warn.items()}, indent=1))

    print("\n===== SEASON REPORT =====")
    print("built:", len(index), "| failed:", len(failures))
    for f in failures:
        print("  FAILED:", f)
    print("\n-- WARNINGS (info-level ones are only in data/warnings.json) --")
    for name, W in all_warn.items():
        ws = [m for lv, m in W if lv == "warn"]
        if ws:
            print(f"{name}:")
            for m in ws[:8]:
                print("   ", m[:200])
            if len(ws) > 8:
                print(f"    ...and {len(ws) - 8} more")
    print("\n-- RED FLAGS: the 10 race-control rows that follow each one --")
    for name, lists in debugs.items():
        for rows in lists:
            print(f"{name}:")
            for r in rows:
                print("   ", r)
    print("\nDone. Output in:", OUT)


if __name__ == "__main__":
    main()
