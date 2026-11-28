"""
Standalone demo script -- run this on your HOST machine (not inside Docker)
while the containers are up, to drive the end-to-end flow for your demo video.

    pip install requests
    python simulate_flood.py

It feeds in a rising water-level series for one barangay, then calls
/api/evaluate-trigger and prints the result at each step so you can screen
record the whole thing.
"""

import time

import requests

BASE_URL = "http://localhost:8000"
BARANGAY = "Brgy. Malanday"

# A rising flood-gauge series: starts low, climbs into the ambiguous zone,
# then crosses the hard threshold.
READING_SERIES_CM = [40, 65, 90, 105, 118, 135, 160]


def ingest(level_cm: float):
    resp = requests.post(
        f"{BASE_URL}/api/ingest-reading",
        json={"barangay": BARANGAY, "water_level_cm": level_cm, "rainfall_mm": 12.5},
    )
    resp.raise_for_status()
    print(f"  -> ingested reading: {level_cm}cm")


def evaluate(description: str = None):
    payload = {"barangay": BARANGAY}
    if description:
        payload["event_description"] = description
    resp = requests.post(f"{BASE_URL}/api/evaluate-trigger", json=payload)
    resp.raise_for_status()
    result = resp.json()
    print("  -> evaluation result:")
    for k, v in result.items():
        print(f"       {k}: {v}")
    return result


def main():
    print(f"Simulating rising flood readings for {BARANGAY}\n")

    for level in READING_SERIES_CM:
        print(f"Reading: {level}cm")
        ingest(level)

        if level >= 90:
            print("  Evaluating trigger...")
            evaluate(
                description=(
                    "Prolonged rainfall over several hours, water level creeping up "
                    "steadily in low-lying streets"
                )
            )
        time.sleep(1)

    print("\nFinal payouts for this barangay:")
    resp = requests.get(f"{BASE_URL}/api/payouts")
    for p in resp.json():
        print(f"  Payout #{p['id']}: tier={p['severity_tier']} amount={p['amount']}")

    print("\nAudit trail (most recent 10):")
    resp = requests.get(f"{BASE_URL}/api/audit-log")
    for entry in resp.json()[:10]:
        print(f"  [{entry['created_at']}] {entry['event_type']}: {entry['details']}")


if __name__ == "__main__":
    main()
