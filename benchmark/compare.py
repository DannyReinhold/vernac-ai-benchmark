"""Report paired pass transitions; reject incompatible or partial cohorts."""
import argparse
from collections import Counter
import json
from pathlib import Path

KEYS = ("protocol", "reference_sha256", "harness_sha256", "suite_sha256",
        "visibility", "ticket_order", "ticket_sections", "tracks", "profiles", "repetitions", "endpoint_concurrency", "grader")


def read(directory):
    meta = json.loads((directory / "run.json").read_text())
    rows = {}
    expected = {(model["label"], track, profile, ticket) for model in meta["models"]
                for track in meta.get("tracks_by_model", {}).get(model["label"], meta["tracks"]) for profile in meta["profiles"] for ticket in meta["ticket_order"]}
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
    different = [key for key in KEYS if left_meta.get(key) != right_meta.get(key)]
    if different:
        raise ValueError("incompatible runs: " + ", ".join(different))
    for a in left_meta["models"]:
        for b in right_meta["models"]:
            left_tracks = left_meta.get("tracks_by_model", {}).get(a["label"], left_meta["tracks"])
            right_tracks = right_meta.get("tracks_by_model", {}).get(b["label"], right_meta["tracks"])
            for track in sorted(set(left_tracks) & set(right_tracks)):
                for profile in left_meta["profiles"]:
                    def transitions(tickets):
                        return dict(Counter(f"{left_rows[a['label'], track, profile, ticket]}→"
                                            f"{right_rows[b['label'], track, profile, ticket]}"
                                            for ticket in tickets))

                    sections = left_meta.get("ticket_sections", {})
                    yield {"left": a["label"], "right": b["label"], "track": track,
                           "profile": profile, "transitions": transitions(left_meta["ticket_order"]),
                           "by_section": {section: transitions(t for t in left_meta["ticket_order"]
                                                               if sections[t] == section)
                                          for section in sorted(set(sections.values()))}}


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
