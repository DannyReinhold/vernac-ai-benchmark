"""Validate human architecture reviews against exact benchmark artifacts."""
import argparse
import json
from pathlib import Path

from .grader import digest


def review(run_file, input_file):
    run_bytes = run_file.read_bytes()
    rows = {}
    for line in run_bytes.splitlines():
        row = json.loads(line)
        if row.get("evidence", {}).get("architecture_review") == "pending":
            rows[tuple(row[field] for field in ("model", "track", "profile", "ticket"))] = row
    completed = set()
    reviews = []
    for item in json.loads(input_file.read_bytes()):
        key = tuple(item[field] for field in ("model", "track", "profile", "ticket"))
        who = item["reviewer"].strip()
        if not who or (*key, who) in completed or key not in rows:
            raise ValueError(f"{key}: unknown submission, empty reviewer or duplicate review")
        completed.add((*key, who))
        row = rows[key]
        evidence = row["evidence"]
        if item["candidate_sha256"] != digest(json.dumps(evidence["candidate"], sort_keys=True).encode()):
            raise ValueError(f"{key}: candidate hash mismatch")
        if item["decision_sha256"] != digest(evidence["decision"].encode()):
            raise ValueError(f"{key}: decision hash mismatch")
        ratings = item["ratings"]
        if ratings.keys() != evidence["rubric"].keys():
            raise ValueError(f"{key}: assess each criterion exactly once")
        for name, rating in ratings.items():
            score = rating["score"]
            if type(score) is not int or score not in range(3) or not rating["evidence"].strip():
                raise ValueError(f"{key}: {name} requires a score 0–2 and concrete evidence")
        reviews.append({**item, "functional_status": row["status"],
                        "anchors": {name: evidence["rubric"][name][rating["score"]]
                                    for name, rating in ratings.items()}})
    return {"results_sha256": digest(run_bytes), "reviews": reviews}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("review", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.results, args.review), indent=2, ensure_ascii=False))
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
