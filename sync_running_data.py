import os
import csv
import json
import requests
from datetime import datetime, timedelta, timezone

ATHLETE_ID = os.environ["INTERVALS_ATHLETE_ID"]
API_KEY = os.environ["INTERVALS_API_KEY"]
AUTH = ("API_KEY", API_KEY)
BASE_URL = f"https://intervals.icu/api/v1/athlete/{ATHLETE_ID}"

HISTORY_CSV = "strava_history_full.csv"
LAST_30_JSON = "last_30_days_details.json"
WELLNESS_CSV = "wellness_daily.csv"

CSV_FIELDS = [
    "id",
    "start_date_local",
    "name",
    "type",
    "source",
    "distance_m",
    "moving_time_s",
    "elapsed_time_s",
    "total_elevation_gain_m",
    "total_elevation_loss_m",
    "vam",
    "average_speed_mps",
    "max_speed_mps",
    "gap",
    "average_heartrate",
    "max_heartrate",
    "average_cadence",
    "icu_training_load",
    "icu_intensity",
    "icu_ctl",
    "icu_atl",
    "icu_tsb",
    "calories",
    "device_name",
    "polyline",
]

WELLNESS_FIELDS = [
    "id",
    "restingHR",
    "hrv",
    "hrvSDNN",
    "sleepSecs",
    "sleepScore",
    "sleepQuality",
    "readiness",
    "fatigue",
    "mood",
    "stress",
    "soreness",
    "weight",
    "vo2max",
    "steps",
    "comments",
]


def fetch_activities(oldest_str: str, newest_str: str) -> list[dict]:
    resp = requests.get(
        f"{BASE_URL}/activities",
        auth=AUTH,
        params={"oldest": oldest_str, "newest": newest_str},
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    return data if isinstance(data, list) else []


def fetch_wellness(oldest_str: str, newest_str: str) -> list[dict]:
    resp = requests.get(
        f"{BASE_URL}/wellness",
        auth=AUTH,
        params={"oldest": oldest_str, "newest": newest_str},
        timeout=60,
    )
    if resp.status_code == 404:
        return []
    resp.raise_for_status()
    data = resp.json()
    return data if isinstance(data, list) else []


def normalize_row(act: dict) -> dict:
    ctl = act.get("icu_ctl")
    atl = act.get("icu_atl")
    tsb = act.get("icu_tsb")
    if tsb is None and ctl is not None and atl is not None:
        try:
            tsb = round(float(ctl) - float(atl), 2)
        except (ValueError, TypeError):
            tsb = None

    return {
        "id": str(act.get("id", "")),
        "start_date_local": act.get("start_date_local", ""),
        "name": act.get("name", ""),
        "type": act.get("type", ""),
        "source": act.get("source", ""),
        "distance_m": act.get("distance", ""),
        "moving_time_s": act.get("moving_time", ""),
        "elapsed_time_s": act.get("elapsed_time", ""),
        "total_elevation_gain_m": act.get("total_elevation_gain", ""),
        "total_elevation_loss_m": act.get("total_elevation_loss", ""),
        "vam": act.get("vam", ""),
        "average_speed_mps": act.get("average_speed", ""),
        "max_speed_mps": act.get("max_speed", ""),
        "gap": act.get("gap", ""),
        "average_heartrate": act.get("average_heartrate", ""),
        "max_heartrate": act.get("max_heartrate", ""),
        "average_cadence": act.get("average_cadence", ""),
        "icu_training_load": act.get("icu_training_load", ""),
        "icu_intensity": act.get("icu_intensity", ""),
        "icu_ctl": ctl if ctl is not None else "",
        "icu_atl": atl if atl is not None else "",
        "icu_tsb": tsb if tsb is not None else "",
        "calories": act.get("calories", ""),
        "device_name": act.get("device_name", ""),
        "polyline": act.get("polyline", ""),
    }


def normalize_wellness_row(entry: dict) -> dict:
    sleep_secs = entry.get("sleepSecs")
    sleep_hours = ""
    if sleep_secs is not None:
        try:
            sleep_hours = round(float(sleep_secs) / 3600.0, 2)
        except (ValueError, TypeError):
            sleep_hours = ""

    row = {field: entry.get(field, "") if entry.get(field) is not None else "" for field in WELLNESS_FIELDS}
    row["id"] = str(entry.get("id", ""))
    row["sleepHours"] = sleep_hours
    return row


def load_existing_history(filepath: str) -> dict[str, dict]:
    records = {}
    if not os.path.exists(filepath):
        return records
    with open(filepath, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            act_id = str(row.get("id", "")).strip()
            if act_id:
                records[act_id] = {field: row.get(field, "") for field in CSV_FIELDS}
    return records


def save_history(filepath: str, records_by_id: dict[str, dict]) -> None:
    sorted_rows = sorted(
        records_by_id.values(),
        key=lambda r: r.get("start_date_local", ""),
    )
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(sorted_rows)


def save_wellness(filepath: str, entries: list[dict]) -> None:
    fieldnames = WELLNESS_FIELDS + ["sleepHours"]
    rows = [normalize_wellness_row(e) for e in entries if isinstance(e, dict)]
    rows.sort(key=lambda r: r.get("id", ""))
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_last_30_days_details(recent_activities: list[dict]) -> list[dict]:
    details = []
    for act in recent_activities:
        if not isinstance(act, dict):
            continue
        act_id = act.get("id")
        if not act_id:
            continue

        d = act
        detail_resp = requests.get(f"{BASE_URL}/activities/{act_id}", auth=AUTH, timeout=60)
        if detail_resp.status_code == 200:
            payload = detail_resp.json()
            if isinstance(payload, list) and payload:
                d = payload[0]
            elif isinstance(payload, dict):
                d = payload

        if not isinstance(d, dict):
            continue

        details.append({
            "id": d.get("id"),
            "start_date_local": d.get("start_date_local"),
            "name": d.get("name"),
            "type": d.get("type"),
            "source": d.get("source"),
            "distance_m": d.get("distance"),
            "moving_time_s": d.get("moving_time"),
            "elapsed_time_s": d.get("elapsed_time"),
            "total_elevation_gain_m": d.get("total_elevation_gain"),
            "total_elevation_loss_m": d.get("total_elevation_loss"),
            "vam": d.get("vam"),
            "average_speed_mps": d.get("average_speed"),
            "gap": d.get("gap"),
            "average_heartrate": d.get("average_heartrate"),
            "max_heartrate": d.get("max_heartrate"),
            "average_cadence": d.get("average_cadence"),
            "icu_training_load": d.get("icu_training_load"),
            "icu_ctl": d.get("icu_ctl"),
            "icu_atl": d.get("icu_atl"),
            "icu_tsb": d.get("icu_tsb"),
            "polyline": d.get("polyline", ""),
            "intervals": d.get("icu_intervals", []),
            "description": d.get("description", ""),
        })

    details.sort(key=lambda x: x.get("start_date_local") or "", reverse=True)
    return details


def main():
    now_utc = datetime.now(timezone.utc)
    newest_str = now_utc.strftime("%Y-%m-%d")
    thirty_days_ago_str = (now_utc - timedelta(days=30)).strftime("%Y-%m-%d")
    wellness_oldest_str = (now_utc - timedelta(days=180)).strftime("%Y-%m-%d")

    existing = load_existing_history(HISTORY_CSV)

    if not existing:
        oldest_str = "2000-01-01"
    else:
        oldest_str = (now_utc - timedelta(days=14)).strftime("%Y-%m-%d")

    updated_activities = fetch_activities(oldest_str, newest_str)
    for act in updated_activities:
        if isinstance(act, dict):
            row = normalize_row(act)
            if row["id"]:
                existing[row["id"]] = row

    save_history(HISTORY_CSV, existing)

    last_30_raw = fetch_activities(thirty_days_ago_str, newest_str)
    last_30_details = build_last_30_days_details(last_30_raw)

    with open(LAST_30_JSON, "w", encoding="utf-8") as f:
        json.dump(last_30_details, f, ensure_ascii=False, indent=2)

    wellness_entries = fetch_wellness(wellness_oldest_str, newest_str)
    save_wellness(WELLNESS_CSV, wellness_entries)


if __name__ == "__main__":
    main()
