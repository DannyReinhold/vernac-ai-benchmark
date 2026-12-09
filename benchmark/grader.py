"""Deterministic grading of candidate files using Vernac ScenarioCli."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile


class InfrastructureError(RuntimeError):
    """The verifier or serving endpoint could not produce a trustworthy result."""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate_files(files):
    if not isinstance(files, dict):
        raise ValueError("files must be a JSON object")
    if len(files) > 24:
        raise ValueError("too many files")
    for path, body in files.items():
        valid_path = re.fullmatch(r"src/(?:main|test)/vernac/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.vernac", path)
        if not valid_path or not isinstance(body, str) or len(body.encode()) > 100_000:
            raise ValueError(f"invalid workspace file: {path!r}")


def patch(ticket, value):
    if not isinstance(value, dict) or set(value) != {"files"}:
        raise ValueError('expected {"files":{...}}')
    files = value["files"]
    validate_files(files)
    if not files or files.keys() - set(ticket["editable"]):
        raise ValueError("return at least one editable file and no other paths")
    return files


@contextmanager
def workspace(files):
    with tempfile.TemporaryDirectory(prefix="vernac-bench-") as work:
        root = Path(work)
        root.chmod(0o755)
        for name, content in files.items():
            dest = root.joinpath(*PurePosixPath(name).parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        yield root


class ScenarioCli:
    def __init__(self, timeout, image=None, java="java", classpath=None):
        self.timeout = timeout
        self.java = java
        self.classpath = classpath
        self.image = None
        if image:
            self.image = self.command(["docker", "image", "inspect", "--format", "{{.Id}}", image]).stdout.strip()
            if not re.fullmatch(r"sha256:[a-f0-9]{64}", self.image):
                raise InfrastructureError("Docker did not resolve the grader image to an ID")
        self.identity = {"mode": "docker", "image_id": self.image} if image else {"mode": "trusted-local"}

    def command(self, argv):
        try:
            return subprocess.run(argv, capture_output=True, encoding="utf-8", timeout=self.timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise InfrastructureError(f"verifier could not complete: {exc}") from exc

    def call(self, operation, root):
        if self.image:
            name = "vernac-bench-" + root.name
            argv = ["docker", "run", "--rm", "--name", name, "--network", "none", "--read-only",
                    "--tmpfs", "/tmp:rw,nosuid,nodev,size=512m", "--cap-drop", "ALL",
                    "--security-opt", "no-new-privileges", "--user", "65534:65534",
                    "--pids-limit", "128", "--memory", "2g", "--cpus", "2",
                    "-v", f"{root}:/work:ro", "-w", "/tmp", self.image, operation, "/work", "domain"]
        else:
            argv = [self.java, "-cp", self.classpath, "org.vernac.compiler.pipeline.ScenarioCli", operation,
                    str(root), "domain"]
        try:
            result = self.command(argv)
        except InfrastructureError:
            if self.image:
                try:
                    subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=10)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            raise
        for line in reversed(result.stdout.splitlines()):
            try:
                payload = json.loads(line)
            except ValueError:
                continue
            if (isinstance(payload, dict) and result.returncode in (0, 1, 2)
                    and ("valid" in payload or "outcomes" in payload or "diagnostics" in payload)):
                # Normalize host paths so tool feedback is stable across installations.
                return json.loads(json.dumps(payload).replace(str(root), "/workspace").replace("/work/src/", "/workspace/src/"))
        raise InfrastructureError(f"unexpected grader response ({result.returncode}): {result.stderr[-500:]}")

    def evaluate(self, ticket, files):
        with workspace({**files, **ticket["checks"]}) as root:
            check = self.call("check", root)
            if check.get("valid") is not True:
                return False, {"check": check}
            test = self.call("test", root)
            outcomes = test.get("outcomes", {})
            passed = (set(ticket["scenarios"]) <= outcomes.keys() and bool(outcomes)
                      and all(value == "PASSED" for value in outcomes.values()))
            return passed, {"check": check, "test": test}

    def observe(self, files, operation):
        with workspace(files) as root:
            check = self.call("check", root)
            if operation == "test" and check.get("valid") is True:
                return {"check": check, "test": self.call("test", root)}
            return {"check": check}
