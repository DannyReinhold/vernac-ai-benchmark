"""Report paired pass transitions; reject incompatible or partial cohorts."""
import argparse
from collections import Counter
import json
from pathlib import Path

KEYS = ("protocol", "reference_sha256", "harness_sha256", "suite_sha256",
        "visibility", "ticket_order", "tracks", "profiles", "repetitions", "endpoint_concurrency", "grader")


def read(directory):
    meta = json.loads((directory / "run.json").read_text())
    rows = {}
    expected = {(model["label"], track, profile, ticket) for model in meta["models"]
                for track in meta["tracks"] for profile in meta["profiles"] for ticket in meta["ticket_order"]}
    for line in (directory / "results.jsonl").read_text().splitlines():
        row = json.loads(line)
        key = tuple(row[name] for name in ("model", "track", "profile", "ticket"))
        if key in rows or row["status"] not in ("pass", "fail"):
            raise ValueError(f"{directory}: duplicate or unscored row")
        rows[key] = row["status"]
    if set(rows) != expected:
        raise ValueError(f"{directory}: incomplete cohort")
    return meta, rows


def compare(left, right):
    left_meta, left_rows = read(left)
    right_meta, right_rows = read(right)
    different = [key for key in KEYS if left_meta[key] != right_meta[key]]
    if different:
        raise ValueError("incompatible runs: " + ", ".join(different))
    for a in left_meta["models"]:
        for b in right_meta["models"]:
            for track in left_meta["tracks"]:
                for profile in left_meta["profiles"]:
                    pairs = Counter(f"{left_rows[a['label'], track, profile, ticket]}→"
                                    f"{right_rows[b['label'], track, profile, ticket]}"
                                    for ticket in left_meta["ticket_order"])
                    yield {"left": a["label"], "right": b["label"], "track": track,
                           "profile": profile, "transitions": dict(pairs)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    args = parser.parse_args()
    try:
        for report in compare(args.left, args.right):
            print(json.dumps(report, ensure_ascii=False))
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
