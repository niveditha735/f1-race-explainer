"""Read-only peek at raw/ data for the whole season. No internet needed."""
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
season = json.loads((HERE / "season.json").read_text())


def load(folder, ep):
    p = folder / f"{ep}.json"
    return json.loads(p.read_text()) if p.exists() else []


# ---- 1. shape of session_result ----
print("===== session_result shape =====")
first = load(RAW / str(season[0]["session_key"]), "session_result")
if first:
    print("columns:", sorted(first[0].keys()))
    for row in first[:3] + first[-3:]:
        print("  ", row)

# ---- 2. one line per race ----
print("\n===== PER RACE =====")
compounds = Counter()
messages = {"SAFETY CAR": Counter(), "RED": Counter(), "RESTART": Counter()}

for row in season:
    f = RAW / str(row["session_key"])
    laps = load(f, "laps")
    stints = load(f, "stints")
    pits = load(f, "pit")
    pos = load(f, "position")
    rc = load(f, "race_control")
    res = load(f, "session_result")
    drivers = load(f, "drivers")

    max_lap = max((l.get("lap_number") or 0 for l in laps), default=0)
    winner = next((r for r in res if r.get("position") == 1), {})
    winner_laps = winner.get("number_of_laps")
    dnf = sum(1 for r in res if r.get("dnf"))
    dns = sum(1 for r in res if r.get("dns"))
    dsq = sum(1 for r in res if r.get("dsq"))

    sc = vsc = red = 0
    for m in rc:
        text = (m.get("message") or "").upper()
        if "VIRTUAL SAFETY CAR DEPLOYED" in text:
            vsc += 1
        elif "SAFETY CAR DEPLOYED" in text:
            sc += 1
        if "RED FLAG" in text:
            red += 1
        for key, bucket in messages.items():
            if key in text:
                bucket[m.get("message")] += 1

    lap1 = [l for l in laps if l.get("lap_number") == 1]
    lap1_starts = sum(1 for l in lap1 if l.get("date_start"))
    grid_cars = len({p["driver_number"] for p in pos})
    gap = (len(stints) - len(drivers)) - len(pits)

    for s in stints:
        compounds[s.get("compound")] += 1

    print(f"{row['round']:>2} {row['meeting_name']:<28} laps={max_lap} winnerLaps={winner_laps} "
          f"dnf={dnf} dns={dns} dsq={dsq} SC={sc} VSC={vsc} red={red} "
          f"lap1starts={lap1_starts}/{len(lap1)} cars={grid_cars} drivers={len(drivers)} "
          f"stintVsPitGap={gap}")

# ---- 3. tyre compounds ----
print("\n===== TYRE COMPOUNDS (stints) =====")
for c, n in compounds.most_common():
    print(f"  {c!r}: {n}")

# ---- 4. exact message wording ----
print("\n===== RACE CONTROL WORDING =====")
for key, bucket in messages.items():
    print(f"\n-- containing '{key}' --")
    for text, n in bucket.most_common(25):
        print(f"  x{n}  {text}")
