"""Package your work for submission.

    python scripts/package_submission.py <your-roll-number>

Runs the tests, Ruff and the trace checker, then writes submission/submitted.zip
and submission/submission-manifest.json. Packaging works even if some checks
fail; the manifest records the results.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
INCLUDE = [
    "src", "tests", "prompts", "data", "docs", "samples", "scripts",
    "README.md", "DESIGN.md", "pyproject.toml", "assessment.json", ".env.example",
]
EXCLUDED_PARTS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".venv", "venv"}
EXCLUDED_SUFFIXES = {".pyc", ".db", ".sqlite"}

def run(command: list[str]) -> tuple[int, str]:
    completed = subprocess.run(
        command, cwd=PROJECT, capture_output=True, text=True, check=False
    )
    return completed.returncode, (completed.stdout + completed.stderr).strip()


def included(path: Path) -> bool:
    relative = path.relative_to(PROJECT)
    if EXCLUDED_PARTS & set(relative.parts) or path.suffix in EXCLUDED_SUFFIXES:
        return False
    return path.name != ".env"


def main() -> int:
    if len(sys.argv) != 2 or not re.fullmatch(r"[A-Za-z0-9._-]+", sys.argv[1]):
        print("Usage: python scripts/package_submission.py <roll-number>")
        return 1
    submission_id = sys.argv[1]
    if not (PROJECT / "DESIGN.md").is_file():
        print("DESIGN.md is missing. Copy docs/DESIGN_TEMPLATE.md to DESIGN.md and fill it in.")
        return 1

    print("Running tests...")
    test_code, test_output = run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider"])
    print(test_output.splitlines()[-1] if test_output else "(no output)")
    print("Checking traces...")
    traces_code, traces_output = run([sys.executable, "scripts/check_traces.py"])
    print(traces_output)
    print("Running Ruff...")
    ruff_code, ruff_output = run([sys.executable, "-m", "ruff", "check", "."])
    print(ruff_output.splitlines()[-1] if ruff_output else "(no output)")
    _, git_log = run(["git", "log", "--oneline", "-n", "50"])

    traces = sorted(p.name for p in (PROJECT / "logs").glob("0*.json"))
    out_dir = PROJECT / "submission"
    out_dir.mkdir(exist_ok=True)
    archive = out_dir / "submitted.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in INCLUDE:
            target = PROJECT / name
            files = [target] if target.is_file() else sorted(target.rglob("*"))
            for path in files:
                if path.is_file() and included(path):
                    zf.write(path, path.relative_to(PROJECT).as_posix())
        for trace in traces:
            zf.write(PROJECT / "logs" / trace, f"logs/{trace}")

    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    manifest = {
        "assessment": json.loads((PROJECT / "assessment.json").read_text(encoding="utf-8")),
        "submission_id": submission_id,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "artifact": {"filename": archive.name, "sha256": digest},
        "checks": {
            "pytest_passed": test_code == 0,
            "pytest_summary": test_output.splitlines()[-1] if test_output else "",
            "traces_valid": traces_code == 0,
            "trace_report": traces_output.splitlines(),
            "ruff_passed": ruff_code == 0,
        },
        "traces": traces,
        "git_log": git_log.splitlines(),
    }
    (out_dir / "submission-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\nCreated {archive.relative_to(PROJECT)} (sha256 {digest[:12]}...)")
    if traces_code != 0:
        print("Warning: some traces are missing or invalid. Run `python scripts/check_traces.py`.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
