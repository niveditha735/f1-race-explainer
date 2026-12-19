import json
import time
from pathlib import Path

import pandas as pd
import requests

BASE = "https://api.openf1.org/v1"
KEY = 9472  # Bahrain 2024 race (checked below)
RAW = Path("raw")
RAW.mkdir(exist_ok=True)


def get(endpoint, **params):
    """GET with a few polite retries on rate limiting or server errors."""
    for attempt in range(4):
        r = requests.get(f"{BASE}/{endpoint}", params=params, timeout=60)
        if r.status_code in (429, 500, 502, 503):
            wait = 3 * (attempt + 1)
            print(f"  HTTP {r.status_code}, retrying in {wait}s...")
            time.sleep(wait)
            continue
        return r
    return r


# 0. Make sure the session key is what we think it is
r = get("sessions", session_key=KEY)
print("=== session check -> HTTP", r.status_code)
if r.status_code == 200 and r.json():
    s = r.json()[0]
    print({k: s.get(k) for k in
           ["session_name", "session_type", "country_name",
            "circuit_short_name", "year", "date_start", "date_end"]})
else:
    print(r.text[:200])
time.sleep(2)

# 1. The endpoints we care about for running order
for endpoint in ["position", "pit", "intervals", "race_control"]:
    r = get(endpoint, session_key=KEY)
    print(f"\n=== {endpoint} -> HTTP {r.status_code}")
    if r.status_code != 200:
        print(r.text[:200])
        time.sleep(2)
        continue

    data = r.json()
    (RAW / f"{endpoint}.json").write_text(json.dumps(data))
    df = pd.DataFrame(data)
    print("rows:", len(df))
    if df.empty:
        time.sleep(2)
        continue
    print("columns:", list(df.columns))
    print(df.head(3).to_string())
    if "driver_number" in df.columns:
        print("drivers:", df["driver_number"].nunique())
    if "date" in df.columns:
        print("time range:", df["date"].min(), "->", df["date"].max())
    time.sleep(2)
