import json
import pandas as pd

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 90)

rc = pd.DataFrame(json.load(open("raw/race_control.json")))
rc = rc[rc["date"] >= "2024-03-02T15:00:00"]
print(rc[["date", "lap_number", "category", "flag", "driver_number", "message"]].to_string())

pos = pd.DataFrame(json.load(open("raw/position.json")))
print("\nposition rows per timestamp before 15:00:")
print(pos[pos["date"] < "2024-03-02T15:00:00"].groupby("date").size())
