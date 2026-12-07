#!/usr/bin/env python3
"""Harbor replay entrypoint for the bilingual termbase skill.

The Playground CLI packages this file at the bundle root. At grading time the
Harbor worker runs it with the official case at /input/case.json and mounts the
skill at /skills/weekly-skill. This script normalises the case paths, runs the
skill's termbase.py, and writes the result contract to /app/output.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def find_skill(explicit: str | None) -> Path:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    candidates += [
        Path("/skills/weekly-skill"),
        Path(__file__).resolve().parent.parent / "skills" / "termbase-skill",
        Path.cwd() / "skills" / "termbase-skill",
        Path(__file__).resolve().parent.parent / "termbase-skill",
    ]
    for candidate in candidates:
        if (candidate / "scripts" / "termbase.py").is_file():
            return candidate.resolve()
    raise SystemExit("termbase skill not found; looked in: " + ", ".join(map(str, candidates)))


def find_case(explicit: str | None) -> Path:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    candidates += [
        Path("/input/case.json"),
        Path("/app/work/case.json"),
        Path("/app/case.json"),
        Path.cwd() / "case.json",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise SystemExit("case input not found; looked in: " + ", ".join(map(str, candidates)))


def find_out(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    for candidate in (Path("/app/output"), Path("/app")):
        if candidate.is_dir():
            return candidate / "output" if candidate.name == "app" else candidate
    return (Path.cwd() / "outputs").resolve()


def resolve_path(value: str | Path, base: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    roots = [base, Path("/input"), Path("/app/work"), Path("/app"), Path("/workspace")]
    for root in roots:
        candidate = root / path
        if candidate.exists():
            return candidate
    return base / path


def find_file(name: str, base: Path) -> Path | None:
    roots = [base, Path("/input"), Path("/app/work"), Path("/app"), Path("/workspace")]
    for root in roots:
        if not root.is_dir():
            continue
        direct = root / name
        if direct.is_file():
            return direct
        for candidate in root.rglob(name):
            if candidate.is_file():
                return candidate
    return None


def normalise_case(case_path: Path, out_dir: Path) -> Path:
    case = json.loads(case_path.read_text(encoding="utf-8"))
    base = case_path.parent
    for envelope in ("case", "input", "task"):
        if isinstance(case.get(envelope), dict):
            case = {**case, **case[envelope]}

    if not case.get("source_index"):
        for key in ("sources", "sources_path", "source_index_path"):
            if case.get(key):
                case["source_index"] = case[key]
                break
    if not case.get("source_index"):
        found = find_file("sources.json", base)
        if found:
            case["source_index"] = str(found)

    for field in ("source_index", "existing_library", "evidence_file", "change_requests", "brief"):
        value = case.get(field)
        if value:
            case[field] = str(resolve_path(value, base))

    for field, filename in (
        ("source_index", "sources.json"),
        ("existing_library", "existing-library.json"),
        ("evidence_file", "existing-evidence.json"),
        ("change_requests", "change-requests.json"),
        ("brief", "brief.json"),
    ):
        current = case.get(field)
        if not current or not Path(current).is_file():
            found = find_file(filename, base)
            if found:
                case[field] = str(found)

    if not case.get("brief"):
        found = find_file("brief.json", base)
        if found:
            case["brief"] = str(found)

    if not case.get("mode"):
        if case.get("change_requests"):
            case["mode"] = "maintain"
        elif case.get("existing_library"):
            case["mode"] = "audit"
        else:
            case["mode"] = "build"

    case.setdefault("case_id", case_path.stem)
    case.setdefault("domain", "材料科学")
    case.setdefault("subfield", "多孔材料的气体吸附与孔结构表征")
    case.setdefault("scope", ["孔尺度与孔径分布", "孔容与表面积", "吸附表征曲线"])
    case.setdefault("target_term_count", case.get("target_term_count") or 6)
    case.setdefault("material_version", "1.0.0")
    case["output_directory"] = str(out_dir)

    temp = Path(tempfile.mkdtemp(prefix="termbase-case-"))
    normalised = temp / "case.json"
    normalised.write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    return normalised


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--skill")
    parser.add_argument("--out")
    args = parser.parse_args()

    skill = find_skill(args.skill)
    case = find_case(args.case)
    out = find_out(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # The task contract asks for /app/submission/SKILL.md. If the runtime
    # provides a writable /app, copy the mounted skill there as well.
    submission = Path("/app/submission")
    if submission.parent.is_dir():
        try:
            shutil.copytree(skill, submission, dirs_exist_ok=True)
        except Exception as exc:  # pragma: no cover - runtime dependent
            print(f"skill copy skipped: {exc}")

    normalised = normalise_case(case, out)
    cmd = [
        sys.executable,
        str(skill / "scripts" / "termbase.py"),
        "run",
        "--input",
        str(normalised),
        "--out",
        str(out),
        "--model",
        os.environ.get("PLAYGROUND_MODEL", "unknown"),
        "--harness",
        os.environ.get("PLAYGROUND_HARNESS", "unknown"),
    ]
    print("reproduce:", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)
    print("reproduce done:", out, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
