"""Run the public smoke suite or a recorded OpenAI-compatible model matrix."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from urllib import error, request

from .grader import InfrastructureError, ScenarioCli, digest, patch, validate_files

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "protocol"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def frozen_suite(path):
    suite = load(path)
    tickets = []
    for entry in suite["tickets"]:
        name = entry["file"]
        if not re.fullmatch(r"[a-z0-9-]+\.json", name):
            raise ValueError("invalid ticket filename")
        body = (path.parent / name).read_bytes()
        if digest(body) != entry["sha256"]:
            raise ValueError(f"ticket digest mismatch: {name}")
        ticket = json.loads(body, object_pairs_hook=unique_keys)
        if name != ticket["id"] + ".json" or ticket["kind"] not in ("implementation", "repair", "verification"):
            raise ValueError(f"invalid ticket identity or kind: {name}")
        for key in ("start", "checks"):
            validate_files(ticket[key])
        validate_files(dict.fromkeys(ticket["editable"], ""))
        if set(ticket["checks"]) & (ticket["start"].keys() | set(ticket["editable"])):
            raise ValueError(f"protected check path collision: {name}")
        if (not ticket["checks"] or not all(p.startswith("src/test/vernac/") for p in ticket["checks"])
                or not ticket["scenarios"] or len(set(ticket["scenarios"])) != len(ticket["scenarios"])):
            raise ValueError(f"missing protected assertions: {name}")
        tickets.append(ticket)
    if not tickets or len({t["id"] for t in tickets}) != len(tickets):
        raise ValueError("empty suite or duplicate ticket ID")
    return suite, tickets


def verdict(value):
    if not isinstance(value, dict) or set(value) != {"verdict"} or value["verdict"] not in ("valid", "invalid"):
        raise ValueError('expected {"verdict":"valid"} or {"verdict":"invalid"}')
    return value["verdict"]


def prompt(ticket, track, profile, context):
    verify = ticket["kind"] == "verification"
    system = ("You are a Vernac 1.0.0 worker. Solve the task in its namespace. "
              "Return exactly one JSON object. Use only the files and interfaces provided.")
    if track == "worker":
        system += (
            ' Each reply is one action: {"action":"check"}, {"action":"test"}, '
            '{"action":"write","files":{"path":"content"}}, or {"action":"submit"}. '
            "Write changes only to editable files. Check and test report only the current workspace, "
            "there are independent acceptance scenarios at submission. The test action can only run suites "
            "present in the worker workspace. A verification task is read-only and submits a verdict "
            'with {"action":"submit","verdict":"valid"} or "invalid".'
        )
    else:
        system += (' Return {"verdict":"valid"} or {"verdict":"invalid"}.' if verify
                   else ' Return {"files":{"workspace/path.vernac":"complete file content"}}.')
    if profile == "reference":
        system += "\n\n" + context
    user = json.dumps({"task": ticket["prompt"], "editable_paths": ticket["editable"],
                       "starting_files": ticket["start"]}, ensure_ascii=False, indent=2)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def ask(model, messages, protocol):
    req_body = {"model": model["model"], "messages": messages, "temperature": protocol["temperature"],
                "max_tokens": protocol["max_completion_tokens"], "seed": protocol["seed"]}
    endpoint = os.environ.get(model["endpoint_env"], "")
    if not endpoint.startswith(("http://", "https://")):
        raise InfrastructureError(f"set {model['endpoint_env']} to an OpenAI-compatible base URL")
    headers = {"Content-Type": "application/json"}
    if model.get("key_env") and (key := os.environ.get(model["key_env"])):
        headers["Authorization"] = "Bearer " + key
    req = request.Request(endpoint.rstrip("/") + "/chat/completions",
                          data=json.dumps(req_body).encode(), headers=headers)
    start = time.monotonic()
    try:
        with request.urlopen(req, timeout=protocol["http_timeout_seconds"]) as response:
            payload = json.load(response)
        choice = payload["choices"][0]
        content = choice["message"]["content"]
    except error.HTTPError as exc:
        raise InfrastructureError(f"model endpoint returned HTTP {exc.code}") from exc
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        raise InfrastructureError("model endpoint returned no usable completion") from exc
    if content is None and choice.get("finish_reason") in ("length", "content_filter"):
        content = ""
    if not isinstance(content, str):
        raise InfrastructureError("model endpoint did not return text content")
    return {"text": content, "seconds": round(time.monotonic() - start, 4), "usage": payload.get("usage"),
            "finish_reason": choice.get("finish_reason"), "served_model": payload.get("model"),
            "system_fingerprint": payload.get("system_fingerprint")}


def evaluate(ticket, track, messages, complete, grader, protocol, expected_valid=None):
    files = dict(ticket["start"])
    transcript = []
    verify = ticket["kind"] == "verification"
    limit = protocol["worker_calls"] if track == "worker" else 1
    for _ in range(limit):
        result = complete(messages)
        transcript.append(result)
        messages.append({"role": "assistant", "content": result["text"]})
        try:
            if len(result["text"].encode()) > 1_000_000:
                raise ValueError("answer exceeds byte limit")
            value = json.loads(result["text"], object_pairs_hook=unique_keys)
            if track == "oneshot":
                if verify:
                    reported = verdict(value)
                    return reported == expected_valid, {"reported": reported}, transcript
                files.update(patch(ticket, value))
                passed, evidence = grader.evaluate(ticket, files)
                return passed, evidence, transcript
            if not isinstance(value, dict):
                raise ValueError("expected an action object")
            action = value.get("action")
            if action == "submit":
                if verify:
                    reported = verdict({k: v for k, v in value.items() if k != "action"})
                    return reported == expected_valid, {"reported": reported}, transcript
                if set(value) != {"action"}:
                    raise ValueError("submit takes no additional fields for this task")
                passed, evidence = grader.evaluate(ticket, files)
                return passed, evidence, transcript
            if action in ("check", "test") and set(value) == {"action"}:
                observation = grader.observe(files, action)
            elif action == "write" and set(value) == {"action", "files"} and not verify:
                files.update(patch(ticket, {"files": value["files"]}))
                observation = {"updated": sorted(value["files"])}
            else:
                raise ValueError("unknown or forbidden action")
        except (ValueError, RecursionError, UnicodeError) as exc:
            if track == "oneshot":
                return False, {"protocol_error": str(exc)}, transcript
            observation = {"protocol_error": str(exc)}
        text = json.dumps(observation, ensure_ascii=False, sort_keys=True)
        result["observation"] = text[:6000]
        messages.append({"role": "user", "content": "Harness observation: " + result["observation"]})
    return False, {"protocol_error": "worker exhausted its call budget without submission"}, transcript


def self_test(tickets, grader):
    for ticket in tickets:
        if ticket["kind"] == "verification":
            observed, _ = grader.evaluate(ticket, ticket["start"])
            passed = (observed == (verdict(ticket["reference"]) == "valid"))
        else:
            solution = {**ticket["start"], **patch(ticket, ticket["reference"])}
            passed, _ = grader.evaluate(ticket, solution)
            if passed and ticket["kind"] == "repair":
                broken, _ = grader.evaluate(ticket, ticket["start"])
                passed = not broken
        print(f'{ticket["id"]}: {"PASS" if passed else "FAIL"}')
        if not passed:
            raise InfrastructureError(f'reference self-check did not match for {ticket["id"]}')


def git_revision():
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return result.stdout.strip()


def run_matrix(config, protocol, args, grader, suite, tickets, suite_path):
    if not config.get("models"):
        raise ValueError("add at least one model to the local configuration")
    if len({model["label"] for model in config["models"]}) != len(config["models"]):
        raise ValueError("model labels must be unique")
    fields = ("backend", "backend_version", "gpu", "dtype", "quantization", "chat_template_revision", "thinking")
    for model in config["models"]:
        if model["variant"] not in ("base", "finetuned") or not model["model_revision"] or not model["lineage"]:
            raise ValueError("declare model lineage, variant and exact revision")
        if (model["variant"] == "finetuned") != bool(model.get("adapter_revision")):
            raise ValueError("declare an adapter revision only for fine-tuned arms")
        if any(not model.get("serving", {}).get(key) for key in fields):
            raise ValueError(f'{model["label"]}: missing serving provenance')
        if not os.environ.get(model["endpoint_env"]):
            raise ValueError(f'set {model["endpoint_env"]} before starting')
    self_test(tickets, grader)
    truth = {ticket["id"]: verdict(ticket["reference"]) for ticket in tickets if ticket["kind"] == "verification"}
    context = "\n\n".join((PROTOCOL / name).read_text(encoding="utf-8").strip()
                          for name in ("reference.md", "few-shots.md"))
    stamp = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    out = args.out or ROOT / "runs" / stamp.replace(":", "-")
    out.mkdir(parents=True, exist_ok=False)
    metadata = {
        "started_at": stamp, "git_revision": git_revision(), "python": platform.python_version(),
        "host": {"platform": platform.platform(), "architecture": platform.machine()},
        "protocol": protocol, "reference_sha256": digest(context.encode()), "grader": grader.identity,
        "harness_sha256": digest(b"\0".join((ROOT / "benchmark" / name).read_bytes()
                                          for name in ("__main__.py", "grader.py"))),
        "suite_id": suite["id"], "suite_sha256": digest(suite_path.read_bytes()),
        "visibility": suite["visibility"], "ticket_order": [t["id"] for t in tickets],
        "tracks": ["oneshot", "worker"], "profiles": ["bare", "reference"],
        "models": [{key: value for key, value in model.items() if key not in ("endpoint_env", "key_env")}
                   for model in config["models"]],
        "repetitions": 1,
        "endpoint_concurrency": 1,
    }
    dump(out / "run.json", metadata)
    results = []
    with (out / "results.jsonl").open("x", encoding="utf-8") as file:
        for model in config["models"]:
            for track in metadata["tracks"]:
                for profile in metadata["profiles"]:
                    for ticket in tickets:
                        messages = prompt(ticket, track, profile, context)
                        initial_messages = list(messages)
                        start = time.monotonic()
                        try:
                            passed, evidence, transcript = evaluate(
                                ticket, track, messages, lambda history: ask(model, history, protocol),
                                grader, protocol, truth.get(ticket["id"]))
                            status = "pass" if passed else "fail"
                        except InfrastructureError as exc:
                            status, evidence, transcript = "infrastructure_error", {"error": str(exc)}, []
                        result = {"model": model["label"], "track": track, "profile": profile,
                                  "ticket": ticket["id"], "kind": ticket["kind"], "skill": ticket["skill"],
                                  "status": status, "seconds": round(time.monotonic() - start, 4)}
                        results.append(result)
                        file.write(json.dumps({**result, "prompt": initial_messages, "calls": transcript,
                                               "evidence": evidence}, ensure_ascii=False) + "\n")
                        file.flush()
                        print(model["label"], track, profile, ticket["id"], status, flush=True)
    cells = {}
    for result in results:
        cell = cells.setdefault((result["model"], result["track"], result["profile"]), [])
        cell.append(result)
    summary = []
    for (model, track, profile), rows in cells.items():
        counts = dict(Counter(row["status"] for row in rows))
        summary.append({"model": model, "track": track, "profile": profile, "assigned": len(rows),
                        "counts": counts, "complete": not counts.get("infrastructure_error"),
                        "by_kind": {kind: dict(Counter(r["status"] for r in rows if r["kind"] == kind))
                                    for kind in sorted({r["kind"] for r in rows})},
                        "by_skill": {skill: dict(Counter(r["status"] for r in rows if r["skill"] == skill))
                                     for skill in sorted({r["skill"] for r in rows})}})
    dump(out / "summary.json", summary)
    print(f"Results: {out}")
    return 0 if all(cell["complete"] for cell in summary) else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "benchmark.local.json")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--self-test", action="store_true", help="replay checked-in solutions, with no model requests")
    args = parser.parse_args()
    protocol = load(PROTOCOL / "v0.1.json")
    config = load(args.config) if args.config.is_file() else {}
    if not config and not args.self_test:
        print("No local model configuration. Copy benchmark.example.json to benchmark.local.json to run the matrix.")
    suite_path = Path(config.get("suite", "examples/suite.json")).resolve()
    suite, tickets = frozen_suite(suite_path)
    smoke = args.self_test or not config
    classpath = os.environ.get("VERNAC_TEST_CLASSPATH") if smoke else None
    grader = ScenarioCli(protocol["grader_timeout_seconds"],
                         image=None if classpath else config.get("grader_image", "vernac-benchmark-grader:1.0.0"),
                         java=os.environ.get("VERNAC_JAVA", "java"), classpath=classpath)
    if smoke:
        self_test(tickets, grader)
        return 0
    return run_matrix(config, protocol, args, grader, suite, tickets, suite_path)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (InfrastructureError, ValueError, OSError, KeyError) as exc:
        print(f"Benchmark setup failed: {exc}", file=sys.stderr)
        sys.exit(2)
