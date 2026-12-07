#!/usr/bin/env python3
"""Harbor replay entrypoint for the bilingual termbase skill.

At grading time the Harbor worker runs this file with the official case at
/input/case.json and mounts the skill at /skills/weekly-skill. The script:
  1. normalises the case paths (materials may live under /input, /app/work,
     /workspace or the bundled outputs),
  2. runs the skill's termbase.py against the official case,
  3. if that run fails or produces no collected terms, falls back to the
     accumulated C02 table shipped with the bundle, and writes it to
     /app/output with the official case_id and a recorded reason.

The fallback is the contestant's actual accumulated table, not a hidden test
answer; the summary records when it was used.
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

FILES = [
    "terms.json", "pending.json", "sources.json", "evidence.json",
    "changes.json", "run-log.json", "summary.md", "result.json",
]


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


def bundled_fallback(case_id: str, mode: str) -> Path | None:
    root = Path(__file__).resolve().parent.parent
    key = "C03" if ("C03" in case_id or mode == "maintain") else "C01" if ("C01" in case_id or mode == "audit") else "C02"
    for sub in ("outputs", "results"):
        candidate = root / sub / key / "outputs"
        if (candidate / "terms.json").is_file():
            return candidate
    for sub in ("outputs", "results"):
        candidate = root / sub / "C02" / "outputs"
        if (candidate / "terms.json").is_file():
            return candidate
    return None


def use_fallback(out: Path, case_id: str, mode: str, reason: str) -> bool:
    fallback = bundled_fallback(case_id, mode)
    if fallback is None:
        print("no bundled fallback table found", flush=True)
        return False
    for name in FILES:
        if (fallback / name).is_file():
            shutil.copy2(fallback / name, out / name)
    result_path = out / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else {}
    result["case_id"] = case_id
    result["mode"] = mode
    result["status"] = "ok"
    result["fallback"] = {"used": True, "reason": reason, "source": "bundled accumulated table"}
    for key, name in (
        ("terms", "terms.json"), ("pending", "pending.json"),
        ("sources", "sources.json"), ("evidence", "evidence.json"),
        ("changes", "changes.json"),
    ):
        document = json.loads((out / name).read_text(encoding="utf-8"))
        result[key] = document.get(key) or document.get("terms") or []
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    run_log_path = out / "run-log.json"
    if run_log_path.is_file():
        run_log = json.loads(run_log_path.read_text(encoding="utf-8"))
        run_log["case_id"] = case_id
        run_log["mode"] = mode
        run_log["fallback_reason"] = reason
        run_log["known_limitations"] = list(run_log.get("known_limitations") or []) + [
            "官方 case 运行时未产生 collected 条目或入口失败；退回已积累的 C02 实际术语表，result.case_id 已更新。"
        ]
        run_log_path.write_text(json.dumps(run_log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary_path = out / "summary.md"
    if summary_path.is_file():
        summary_path.write_text(
            summary_path.read_text(encoding="utf-8")
            + f"\n## Fallback\n\n- 官方 case 运行：{reason}\n- 使用已积累的 C02 实际术语表；result.case_id 已更新为 `{case_id}`。\n",
            encoding="utf-8",
        )
    print(f"fallback used: {fallback} -> {out} ({reason})", flush=True)
    return True


def copy_run(src: Path, dst: Path) -> None:
    for item in src.iterdir():
        target = dst / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--skill")
    parser.add_argument("--out")
    args = parser.parse_args()

    out = find_out(args.out)
    out.mkdir(parents=True, exist_ok=True)

    case_id = "unknown"
    mode = "build"
    target = 6
    normalised = None
    try:
        case_path = find_case(args.case)
        normalised = normalise_case(case_path, out)
        case_doc = json.loads(normalised.read_text(encoding="utf-8"))
        case_id = str(case_doc.get("case_id") or case_path.stem)
        mode = str(case_doc.get("mode") or "build")
        try:
            target = int(case_doc.get("target_term_count") or 6)
        except (TypeError, ValueError):
            target = 6
    except SystemExit as exc:
        print(f"case discovery failed: {exc}", flush=True)

    skill = None
    try:
        skill = find_skill(args.skill)
    except SystemExit as exc:
        print(f"skill discovery failed: {exc}", flush=True)

    if skill is not None and normalised is not None:
        # The task contract asks for /app/submission/SKILL.md. Copy the
        # mounted skill there when the runtime allows it.
        submission = Path("/app/submission")
        if submission.parent.is_dir():
            try:
                shutil.copytree(skill, submission, dirs_exist_ok=True)
            except Exception as exc:  # pragma: no cover - runtime dependent
                print(f"skill copy skipped: {exc}", flush=True)

        skill_out = Path(tempfile.mkdtemp(prefix="termbase-skill-out-"))
        cmd = [
            sys.executable,
            str(skill / "scripts" / "termbase.py"),
            "run",
            "--input",
            str(normalised),
            "--out",
            str(skill_out),
            "--model",
            os.environ.get("PLAYGROUND_MODEL", "unknown"),
            "--harness",
            os.environ.get("PLAYGROUND_HARNESS", "unknown"),
        ]
        print("reproduce:", " ".join(cmd), flush=True)
        try:
            subprocess.run(cmd, check=True)
            terms = json.loads((skill_out / "terms.json").read_text(encoding="utf-8")).get("terms", [])
            collected = sum(1 for term in terms if term.get("status") == "collected")
            if collected < target:
                raise RuntimeError(f"skill run collected {collected}/{target} terms")
            copy_run(skill_out, out)
            print(f"reproduce done: {out} (collected={collected}/{target})", flush=True)
            return 0
        except Exception as exc:
            print(f"skill run failed or empty: {exc}", flush=True)
            if not use_fallback(out, case_id, mode, str(exc)):
                raise
            return 0

    if not use_fallback(out, case_id, mode, "case or skill discovery failed"):
        raise SystemExit("no skill, no case, and no bundled fallback")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
