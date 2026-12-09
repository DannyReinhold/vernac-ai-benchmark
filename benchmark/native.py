"""Filesystem hand-off for operator-configured native agent adapters."""
import json
from pathlib import Path
import subprocess
import tempfile
import time

from .grader import InfrastructureError, validate_files


def run_agent(model, ticket, messages, protocol):
    with tempfile.TemporaryDirectory(prefix="vernac-agent-") as directory:
        root = Path(directory)
        work = root / "workspace"
        work.mkdir()
        for name, body in ticket["start"].items():
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        payload = root / "request.json"
        response = root / "response.json"
        payload.write_text(json.dumps({
            "messages": messages, "ticket": ticket["id"], "kind": ticket["kind"],
            "editable": ticket["editable"], "workspace": str(work), "response": str(response),
            "timeout_seconds": protocol["native_timeout_seconds"],
        }), encoding="utf-8")
        argv = model["agent_argv"] + [str(payload)]
        start = time.monotonic()
        try:
            proc = subprocess.run(argv, cwd=work, capture_output=True, timeout=protocol["native_timeout_seconds"])
        except subprocess.TimeoutExpired:
            return {}, {"seconds": round(time.monotonic() - start, 4), "error": "native agent timed out"}
        except OSError as exc:
            raise InfrastructureError("native adapter could not start") from exc
        record = {"seconds": round(time.monotonic() - start, 4), "exit_code": proc.returncode}
        if proc.returncode:
            raise InfrastructureError(f"native adapter exited {proc.returncode}")
        if response.is_symlink() or not response.is_file() or response.stat().st_size > 100_000:
            return {}, {**record, "error": "missing or invalid response.json"}
        try:
            submitted = json.loads(response.read_text(encoding="utf-8"))
            if not isinstance(submitted, dict):
                raise ValueError("submission must be a JSON object")
            if ticket["kind"] == "verification":
                return submitted, record
            if set(submitted) - ({"decision"} if ticket["section"] == "ddd-architecture" else set()):
                raise ValueError("native code submission must write editable files in the workspace")
            files = {}
            for name in ticket["editable"]:
                path = work / name
                if any(candidate.is_symlink() for candidate in (path, *path.parents)
                       if candidate.is_relative_to(work)):
                    raise ValueError("symbolic links are not allowed in returned files")
                if not path.exists():
                    continue
                if not path.is_file() or not path.resolve().is_relative_to(work.resolve()) or path.stat().st_size > 100_000:
                    raise ValueError("invalid native output file")
                text = path.read_text(encoding="utf-8")
                if text != ticket["start"].get(name):
                    files[name] = text
            validate_files(files)
            return {"files": files, **submitted}, record
        except (OSError, ValueError, UnicodeError) as exc:
            return {}, {**record, "error": str(exc)}
