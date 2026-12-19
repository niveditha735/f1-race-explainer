import json
from pathlib import Path

here = Path(__file__).resolve().parent
r = json.load(open(here / "race.json"))
L = {x["lap"]: x for x in r["laps"]}

print("tyres at lap 57:", len(L[57]["tyres"]), "drivers (expect 20)")
print("driver 2 at lap 57:", L[57]["tyres"]["2"])
print("lap 12 pits:", [(p["driver"], p["from"], p["to"]["compound"]) for p in L[12]["pits"]])
print("lap 10 events:", [(e["kind"], e["text"][:50]) for e in L[10]["events"]])
