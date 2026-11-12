#!/usr/bin/env python3
import argparse
import csv
import json
from pathlib import Path


REQUIRED = [
    "camera.mp4",
    "session.json",
    "imu.csv",
    "gps.csv",
    "health.csv",
    "camera_timestamps.csv",
    "camera_capabilities.txt",
]


def count_rows(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        rows = list(reader)
    return max(0, len(rows) - 1)


def monotonic(path: Path, column: str, group_column: str | None = None) -> bool:
    if not path.exists():
        return False
    previous = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            value = row.get(column)
            if value in (None, ""):
                return False
            try:
                current = int(value)
            except ValueError:
                return False
            group = row.get(group_column) if group_column else "all"
            if group in previous and current <= previous[group]:
                return False
            previous[group] = current
    return bool(previous)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate an ADASRecorder M1 session directory.")
    parser.add_argument("session_dir", type=Path)
    args = parser.parse_args()

    root = args.session_dir
    failures = []
    metadata = {}
    session_json = root / "session.json"
    if session_json.exists():
        metadata = json.loads(session_json.read_text(encoding="utf-8"))
    modes = [event.get("message") for event in metadata.get("events", [])
             if event.get("type") == "recording_mode"]
    video_enabled = not modes or modes[-1] != "gps_imu_only"
    for name in REQUIRED:
        if not video_enabled and name.startswith("camera"):
            continue
        if not (root / name).exists():
            failures.append(f"missing {name}")

    stats = {
        "imu_rows": count_rows(root / "imu.csv"),
        "gps_rows": count_rows(root / "gps.csv"),
        "health_rows": count_rows(root / "health.csv"),
        "camera_timestamp_rows": count_rows(root / "camera_timestamps.csv"),
        "imu_monotonic": monotonic(root / "imu.csv", "sensor_timestamp_ns", "type"),
        "gps_monotonic": monotonic(root / "gps.csv", "elapsed_ns"),
        "health_monotonic": monotonic(root / "health.csv", "elapsed_ns"),
        "camera_monotonic": monotonic(root / "camera_timestamps.csv", "sensor_timestamp_ns"),
    }

    if stats["imu_rows"] == 0:
        failures.append("imu.csv has no samples")
    if stats["health_rows"] == 0:
        failures.append("health.csv has no samples")
    if not stats["imu_monotonic"]:
        failures.append("imu timestamps are not monotonic")
    if stats["gps_rows"] > 0 and not stats["gps_monotonic"]:
        failures.append("gps timestamps are not monotonic")
    if not stats["health_monotonic"]:
        failures.append("health timestamps are not monotonic")
    if video_enabled and not stats["camera_monotonic"]:
        failures.append("camera timestamps are empty or not monotonic")
    video = root / "camera.mp4"
    if video.exists() and video.stat().st_size == 0:
        failures.append("camera.mp4 is empty")

    print(json.dumps({
        "session": metadata.get("id", root.name),
        "status": metadata.get("status", "unknown"),
        "vehicle_profile": metadata.get("vehicleProfile"),
        "stats": stats,
        "failures": failures,
        "warnings": ["gps.csv has no fixes"] if stats["gps_rows"] == 0 else [],
    }, indent=2, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
