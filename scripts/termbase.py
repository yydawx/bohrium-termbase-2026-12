#!/usr/bin/env python3
"""Bilingual terminology-library builder / auditor / maintainer.

Runs offline against a case directory described by input.json. It produces the
seven files required by the challenge plus result.json, and validates every
cross-reference before writing.

Usage:
  python3 termbase.py run --input path/to/input.json [--out DIR] [--model NAME]
  python3 termbase.py validate --dir path/to/outputs
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

TERM_FIELDS = [
    "term_id", "zh", "en", "subfield", "definition", "usage_boundary",
    "aliases", "evidence_ids", "status", "status_reason",
]
STATUSES = {"collected", "pending"}
SUPPORT_TYPES = {"term_usage", "definition", "bilingual_mapping"}
CHANGE_TYPES = {"create", "merge", "revise", "add", "mark_pending", "verify"}
OUTPUT_FILES = [
    "terms.json", "pending.json", "sources.json", "evidence.json",
    "changes.json", "run-log.json", "summary.md",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def dump_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(value, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def norm(text: str) -> str:
    """Normalise for containment checks without changing the stored text."""
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = text.casefold()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def slug(text: str, fallback: str = "term") -> str:
    value = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return value or fallback


def resolve(base: Path, value):
    if value in (None, ""):
        return None
    path = Path(value)
    return path if path.is_absolute() else (base / path)


def unwrap_list(doc, keys):
    if isinstance(doc, list):
        return doc
    if isinstance(doc, dict):
        for key in keys:
            if isinstance(doc.get(key), list):
                return doc[key]
    return []


def as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value if str(v).strip()]
    return [str(value)]


def unique(values):
    seen, out = set(), []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            out.append(value)
    return out


def sentence_with(text: str, needle: str, limit: int = 320) -> str:
    """Return the sentence containing needle, or the first limit chars."""
    plain = re.sub(r"\s+", " ", str(text or "")).strip()
    if not plain:
        return ""
    low, target = plain.casefold(), norm(needle)
    pos = low.find(target) if target else -1
    if pos < 0:
        return plain[:limit]
    starts = [m.end() for m in re.finditer(r"[.!?。！？]\s*", plain[:pos])]
    start = starts[-1] if starts else 0
    ends = [m.start() for m in re.finditer(r"[.!?。！？]", plain[pos:])]
    end = pos + ends[0] + 1 if ends else len(plain)
    return plain[start:min(end, start + limit)].strip()


def looks_definition(text: str) -> bool:
    low = norm(text)
    markers = [
        " is called", " are called", " is defined as", " refers to",
        " is the ", " are the ", " is a ", " are a ", " means ",
        " derived from", " obtained from", " calculated from", " estimated from",
        "是指", "定义为", "称为", "分为", "单位质量", "表示", "又称",
    ]
    return any(m in low for m in markers)


def load_sources(path: Path):
    doc = load_json(path)
    sources = unwrap_list(doc, ["sources", "items", "data"])
    cleaned, excerpts = [], {}
    for index, raw in enumerate(sources, 1):
        if not isinstance(raw, dict):
            continue
        source_id = str(raw.get("source_id") or raw.get("id") or f"S{index:02d}")
        entry = {
            "source_id": source_id,
            "work_id": str(raw.get("work_id") or raw.get("doi") or ""),
            "title": str(raw.get("title") or ""),
            "authors": str(raw.get("authors") or ""),
            "year": raw.get("year"),
            "language": str(raw.get("language") or ""),
            "url": str(raw.get("url") or ""),
            "read_scope": str(raw.get("read_scope") or raw.get("scope") or ""),
            "excerpts": [],
        }
        for e_index, ex in enumerate(raw.get("excerpts") or [], 1):
            if not isinstance(ex, dict):
                continue
            excerpt_id = str(ex.get("excerpt_id") or ex.get("id") or f"{source_id}-E{e_index:02d}")
            quote = str(ex.get("quote") or "")
            locator = str(ex.get("locator") or entry["read_scope"] or "")
            if not quote.strip() or not locator.strip():
                continue
            item = {
                "excerpt_id": excerpt_id,
                "quote": quote,
                "locator": locator,
            }
            entry["excerpts"].append(item)
            excerpts[(source_id, excerpt_id)] = dict(item, source=entry)
        cleaned.append(entry)
    return cleaned, excerpts


def load_brief(base: Path, input_doc: dict):
    explicit = resolve(base, input_doc.get("brief"))
    candidates = [explicit] if explicit else []
    candidates += [base / "materials" / "brief.json", base / "brief.json"]
    for path in candidates:
        if path and path.is_file():
            doc = load_json(path)
            concepts = unwrap_list(doc, ["concepts", "topics", "terms", "items"])
            if concepts:
                return doc, concepts
    concepts = input_doc.get("concepts")
    if isinstance(concepts, list) and concepts:
        return input_doc, concepts
    return None, []


def concept_normalise(raw: dict, index: int, input_doc: dict):
    zh = str(raw.get("zh") or raw.get("term_zh") or raw.get("cn") or "").strip()
    en = str(raw.get("en") or raw.get("term_en") or raw.get("name") or "").strip()
    aliases = unique(as_list(raw.get("aliases")) + as_list(raw.get("alias")))
    if not zh and raw.get("label"):
        zh = str(raw["label"]).strip()
    if not en and raw.get("label_en"):
        en = str(raw["label_en"]).strip()
    cid = str(raw.get("concept_id") or raw.get("id") or f"C{index:02d}")
    return {
        "concept_id": cid,
        "zh": zh,
        "en": en,
        "aliases": aliases,
        "definition": str(raw.get("definition") or raw.get("definition_hint") or "").strip(),
        "usage_boundary": str(raw.get("usage_boundary") or raw.get("usage_boundary_hint") or "").strip(),
        "subfield": str(raw.get("subfield") or input_doc.get("subfield") or "").strip(),
    }


def match_evidence(term, sources, excerpts):
    """Find source excerpts that contain the term's zh/en/alias expressions."""
    candidates = [(term["en"], "en"), (term["zh"], "zh")]
    candidates += [(alias, "alias") for alias in term["aliases"]]
    candidates = [(value, kind) for value, kind in candidates if value and len(norm(value)) >= 2]
    found = []
    for source in sources:
        for excerpt in source["excerpts"]:
            quote_norm = norm(excerpt["quote"])
            hits = [(value, kind) for value, kind in candidates if norm(value) in quote_norm]
            if not hits:
                continue
            has_en = any(kind == "en" for _, kind in hits)
            has_zh = any(kind == "zh" for _, kind in hits)
            if has_en and has_zh:
                support = "bilingual_mapping"
            elif looks_definition(excerpt["quote"]):
                support = "definition"
            else:
                support = "term_usage"
            note = "原文直接出现"
            if support == "definition":
                note = "原文含定义/分类表述"
            elif support == "bilingual_mapping":
                note = "同一原文同时出现中英文表达"
            found.append({
                "source_id": source["source_id"],
                "excerpt_id": excerpt["excerpt_id"],
                "quote": excerpt["quote"],
                "locator": excerpt["locator"],
                "support_type": support,
                "concept_note": note,
                "language": source.get("language", ""),
            })
            if len(found) >= 6:
                return found
    return found


def evidence_id(term_id: str, source_id: str, excerpt_id: str) -> str:
    return f"E-{term_id}-{source_id}-{excerpt_id}".replace(" ", "-")


def make_term(term_id, concept, input_doc, matched):
    evidence_ids = [evidence_id(term_id, m["source_id"], m["excerpt_id"]) for m in matched]
    has_definition = any(m["support_type"] in ("definition", "bilingual_mapping") for m in matched)
    has_zh = any(norm(concept["zh"]) in norm(m["quote"]) for m in matched) if concept["zh"] else False
    has_en = any(norm(concept["en"]) in norm(m["quote"]) for m in matched) if concept["en"] else False
    has_bilingual = any(m["support_type"] == "bilingual_mapping" for m in matched)
    reasons = []
    if not matched:
        reasons.append("缺少可定位的原文证据")
    elif not has_definition:
        reasons.append("仅有术语出现，未核实定义")
    if concept["zh"] and not has_zh:
        reasons.append("中文表达缺少中文原文证据")
    if concept["en"] and not has_en:
        reasons.append("英文表达缺少英文原文证据")
    if concept["zh"] and concept["en"] and not has_bilingual and not (has_zh and has_en):
        reasons.append("中英对应缺少同一来源或对照来源")
    status = "collected" if not reasons else "pending"
    definition = concept["definition"]
    if not definition and matched:
        definition = sentence_with(matched[0]["quote"], concept["zh"] or concept["en"])
    usage = concept["usage_boundary"]
    if not usage:
        scope = "、".join(as_list(input_doc.get("scope")))
        usage = f"仅适用于申报范围（{scope or '题目给定范围'}）；不扩展到未申报领域。"
    return {
        "term_id": term_id,
        "zh": concept["zh"],
        "en": concept["en"],
        "subfield": concept["subfield"] or str(input_doc.get("subfield") or ""),
        "definition": definition,
        "usage_boundary": usage,
        "aliases": concept["aliases"],
        "evidence_ids": unique(evidence_ids),
        "status": status,
        "status_reason": "；".join(reasons),
    }, [
        {
            "evidence_id": evidence_id(term_id, m["source_id"], m["excerpt_id"]),
            "term_id": term_id,
            "source_id": m["source_id"],
            "excerpt_id": m["excerpt_id"],
            "quote": m["quote"],
            "locator": m["locator"],
            "support_type": m["support_type"],
            "concept_note": m["concept_note"],
        }
        for m in matched
    ]


def build_mode(input_doc, base, sources, excerpts, out_dir, meta):
    brief_doc, raw_concepts = load_brief(base, input_doc)
    if not raw_concepts:
        raise SystemExit(
            "build 模式缺少概念清单：请在 case 的 materials/brief.json 提供 concepts，"
            "或把概念写进 input.json 的 concepts 字段。"
        )
    concepts = [concept_normalise(c, i + 1, input_doc) for i, c in enumerate(raw_concepts)]
    terms, evidence = [], []
    used = set()
    for concept in concepts:
        base_id = "TB-" + slug(concept["en"] or concept["zh"] or concept["concept_id"])
        term_id, n = base_id, 2
        while term_id in used:
            term_id = f"{base_id}-{n}"
            n += 1
        used.add(term_id)
        term, ev = make_term(term_id, concept, input_doc, match_evidence(concept, sources, excerpts))
        terms.append(term)
        evidence.extend(ev)
    return terms, evidence, []


def validate_term(term, evidence_index, source_index):
    problems = []
    for field in TERM_FIELDS:
        if field not in term:
            problems.append(f"缺少字段 {field}")
    if not term.get("term_id"):
        problems.append("term_id 为空")
    if not str(term.get("zh") or "").strip() and not str(term.get("en") or "").strip():
        problems.append("中英文均为空")
    if term.get("status") not in STATUSES:
        problems.append(f"非法状态 {term.get('status')}")
    if not isinstance(term.get("aliases"), list):
        problems.append("aliases 不是数组")
    if not isinstance(term.get("evidence_ids"), list):
        problems.append("evidence_ids 不是数组")
    if term.get("status") == "pending" and not str(term.get("status_reason") or "").strip():
        problems.append("pending 条目缺少 status_reason")
    support = []
    for eid in term.get("evidence_ids") or []:
        ev = evidence_index.get(eid)
        if not ev:
            problems.append(f"证据 {eid} 不存在")
            continue
        if ev.get("term_id") != term.get("term_id"):
            problems.append(f"证据 {eid} 的 term_id 不匹配")
        if (ev.get("source_id"), ev.get("excerpt_id")) not in source_index:
            problems.append(f"证据 {eid} 的来源/摘录不存在")
        elif norm(ev.get("quote")) != norm(source_index[(ev["source_id"], ev["excerpt_id"])]["quote"]):
            problems.append(f"证据 {eid} 的引文与来源摘录不一致")
        if ev.get("support_type") not in SUPPORT_TYPES:
            problems.append(f"证据 {eid} 的 support_type 非法")
        if not str(ev.get("locator") or "").strip():
            problems.append(f"证据 {eid} 缺少 locator")
        support.append(ev.get("support_type"))
    if term.get("status") == "collected" and not any(s in ("definition", "bilingual_mapping") for s in support):
        problems.append("collected 条目没有定义类或中英对照证据")
    return problems


def load_existing(base, input_doc):
    library_path = resolve(base, input_doc.get("existing_library"))
    evidence_path = resolve(base, input_doc.get("evidence_file"))
    library = load_json(library_path) if library_path and library_path.is_file() else {"terms": []}
    evidence = load_json(evidence_path) if evidence_path and evidence_path.is_file() else {"evidence": []}
    terms = unwrap_list(library, ["terms", "items"])
    evs = unwrap_list(evidence, ["evidence", "items"])
    return terms, evs


def find_duplicates(terms):
    seen, groups = {}, []
    for term in terms:
        keys = set()
        if term.get("zh"):
            keys.add(("zh", norm(term["zh"])))
        if term.get("en"):
            keys.add(("en", norm(term["en"])))
        for alias in term.get("aliases") or []:
            keys.add(("alias", norm(alias)))
        for key in keys:
            if key in seen and seen[key] != term.get("term_id"):
                groups.append((seen[key], term.get("term_id"), key[1]))
                break
            seen.setdefault(key, term.get("term_id"))
    return groups


def audit_mode(input_doc, base, sources, excerpts, out_dir, meta):
    raw_terms, raw_evidence = load_existing(base, input_doc)
    evidence_index = {ev.get("evidence_id"): ev for ev in raw_evidence if ev.get("evidence_id")}
    source_index = excerpts
    terms, changes, problems = [], [], {}
    duplicate_groups = find_duplicates(raw_terms)
    duplicate_ids = {}
    for first, second, text in duplicate_groups:
        duplicate_ids.setdefault(second, (first, text))
    for raw in raw_terms:
        term = {field: raw.get(field, [] if field in ("aliases", "evidence_ids") else "") for field in TERM_FIELDS}
        term["term_id"] = str(raw.get("term_id") or "")
        term["aliases"] = as_list(raw.get("aliases"))
        term["evidence_ids"] = as_list(raw.get("evidence_ids"))
        issues = validate_term(term, evidence_index, source_index)
        if term["term_id"] in duplicate_ids:
            first, text = duplicate_ids[term["term_id"]]
            issues.append(f"与 {first} 重复（{text}），建议合并")
            changes.append({
                "change_id": f"CH-{term['term_id']}-MERGE",
                "type": "merge",
                "target_term_id": first,
                "merged_from": [term["term_id"]],
                "before": {"term_id": term["term_id"], "zh": term["zh"], "en": term["en"]},
                "after": {"term_id": first},
                "reason": f"重复表达：{text}",
                "evidence_ids": term["evidence_ids"],
            })
        if issues:
            term["status"] = "pending"
            term["status_reason"] = "；".join(unique(issues))
            problems[term["term_id"]] = issues
        else:
            term["status"] = "collected"
            term["status_reason"] = ""
        terms.append(term)
    for term in terms:
        if term["status"] == "pending":
            changes.append({
                "change_id": f"CH-{term['term_id']}-PENDING",
                "type": "mark_pending",
                "target_term_id": term["term_id"],
                "before": {"status": "collected"},
                "after": {"status": "pending", "status_reason": term["status_reason"]},
                "reason": term["status_reason"],
                "evidence_ids": term["evidence_ids"],
            })
    return terms, raw_evidence, changes


def apply_requests(input_doc, base, raw_terms, raw_evidence):
    path = resolve(base, input_doc.get("change_requests"))
    if not path or not path.is_file():
        return raw_terms, raw_evidence, []
    doc = load_json(path)
    requests = unwrap_list(doc, ["requests", "changes", "items"])
    terms = [dict(t) for t in raw_terms]
    evidence = [dict(e) for e in raw_evidence]
    by_id = {t.get("term_id"): t for t in terms}
    changes = []
    for index, req in enumerate(requests, 1):
        req_id = str(req.get("request_id") or req.get("id") or f"R{index:02d}")
        rtype = str(req.get("type") or "").strip()
        target = str(req.get("target_term_id") or "").strip()
        reason = str(req.get("reason") or req.get("instruction") or "").strip()
        for item in (req.get("new_evidence") or req.get("evidence") or []):
            if isinstance(item, dict) and item.get("evidence_id") and item.get("quote") and item.get("locator"):
                evidence.append(dict(item))
        before = {"term_id": target}
        if target in by_id:
            before = {k: by_id[target].get(k) for k in ("term_id", "zh", "en", "definition", "usage_boundary", "aliases", "status")}
        if rtype == "merge":
            source_ids = unique(as_list(req.get("source_term_ids")) + as_list(req.get("merged_from")))
            if target not in by_id:
                changes.append({"change_id": f"CH-{req_id}", "type": "merge", "target_term_id": target,
                                "merged_from": source_ids, "before": before, "after": {},
                                "reason": "目标条目不存在", "evidence_ids": []})
                continue
            merged = by_id[target]
            for sid in source_ids:
                if sid in by_id and sid != target:
                    src = by_id[sid]
                    merged["aliases"] = unique(
                        as_list(merged.get("aliases")) + as_list(src.get("aliases"))
                        + [src.get("zh"), src.get("en")]
                    )
                    merged["evidence_ids"] = unique(as_list(merged.get("evidence_ids")) + as_list(src.get("evidence_ids")))
                    for ev in evidence:
                        if ev.get("term_id") == sid:
                            ev["term_id"] = target
                    terms = [t for t in terms if t.get("term_id") != sid]
            after = {k: merged.get(k) for k in ("term_id", "zh", "en", "definition", "usage_boundary", "aliases", "status")}
            changes.append({"change_id": f"CH-{req_id}", "type": "merge", "target_term_id": target,
                            "merged_from": source_ids, "before": before, "after": after,
                            "reason": reason or "合并重复表达", "evidence_ids": merged.get("evidence_ids", [])})
        elif rtype in ("revise", "add"):
            if rtype == "add":
                raw = req.get("new_term") or req.get("term") or {}
                term_id = str(raw.get("term_id") or req.get("term_id") or "").strip()
                if not term_id:
                    changes.append({"change_id": f"CH-{req_id}", "type": "add", "target_term_id": "",
                                    "before": {}, "after": {}, "reason": "新条目缺少 term_id", "evidence_ids": []})
                    continue
                term = {field: raw.get(field, [] if field in ("aliases", "evidence_ids") else "") for field in TERM_FIELDS}
                term["term_id"] = term_id
                term["aliases"] = as_list(raw.get("aliases"))
                term["evidence_ids"] = as_list(raw.get("evidence_ids"))
                if not term.get("status"):
                    term["status"] = "collected"
                if term.get("status_reason") is None:
                    term["status_reason"] = ""
                terms.append(term)
                by_id[term_id] = term
                changes.append({"change_id": f"CH-{req_id}", "type": "add", "target_term_id": term_id,
                                "before": {}, "after": {k: term.get(k) for k in ("term_id", "zh", "en", "definition", "usage_boundary", "aliases", "status")},
                                "reason": reason or "新增条目", "evidence_ids": term["evidence_ids"]})
            else:
                if target not in by_id:
                    changes.append({"change_id": f"CH-{req_id}", "type": "revise", "target_term_id": target,
                                    "before": before, "after": {}, "reason": "目标条目不存在", "evidence_ids": []})
                    continue
                term = by_id[target]
                patch = req.get("patch") or req.get("after") or req
                for field in ("zh", "en", "subfield", "definition", "usage_boundary", "status", "status_reason"):
                    if field in patch and patch[field] is not None:
                        term[field] = patch[field]
                if "aliases" in patch:
                    term["aliases"] = as_list(patch["aliases"])
                if "evidence_ids" in patch:
                    term["evidence_ids"] = as_list(patch["evidence_ids"])
                after = {k: term.get(k) for k in ("term_id", "zh", "en", "definition", "usage_boundary", "aliases", "status")}
                changes.append({"change_id": f"CH-{req_id}", "type": "revise", "target_term_id": target,
                                "before": before, "after": after, "reason": reason or "修订条目",
                                "evidence_ids": term.get("evidence_ids", [])})
        elif rtype in ("mark_pending", "verify"):
            if target not in by_id:
                continue
            term = by_id[target]
            term["status"] = "pending"
            term["status_reason"] = reason or req.get("status_reason") or "待补证"
            changes.append({"change_id": f"CH-{req_id}", "type": "mark_pending" if rtype == "mark_pending" else "verify",
                            "target_term_id": target, "before": before,
                            "after": {k: term.get(k) for k in ("term_id", "status", "status_reason")},
                            "reason": term["status_reason"], "evidence_ids": term.get("evidence_ids", [])})
        else:
            changes.append({"change_id": f"CH-{req_id}", "type": rtype or "unknown", "target_term_id": target,
                            "before": before, "after": {}, "reason": f"未知变更类型：{rtype}", "evidence_ids": []})
    return terms, evidence, changes


def maintain_mode(input_doc, base, sources, excerpts, out_dir, meta):
    raw_terms, raw_evidence = load_existing(base, input_doc)
    terms, evidence, changes = apply_requests(input_doc, base, raw_terms, raw_evidence)
    evidence_index = {ev.get("evidence_id"): ev for ev in evidence if ev.get("evidence_id")}
    for term in terms:
        term["aliases"] = as_list(term.get("aliases"))
        term["evidence_ids"] = as_list(term.get("evidence_ids"))
        issues = validate_term(term, evidence_index, excerpts)
        if term.get("status") == "pending":
            if not str(term.get("status_reason") or "").strip():
                term["status_reason"] = "；".join(issues) or "待补证"
        elif issues:
            term["status"] = "pending"
            term["status_reason"] = "；".join(unique(issues))
    return terms, evidence, changes


def validate_outputs(terms, pending, sources, evidence, changes, source_index):
    errors, warnings = [], []
    seen = set()
    evidence_index = {ev.get("evidence_id"): ev for ev in evidence if ev.get("evidence_id")}
    for term in terms:
        tid = term.get("term_id")
        if tid in seen:
            errors.append(f"term_id 重复：{tid}")
        seen.add(tid)
        for problem in validate_term(term, evidence_index, source_index):
            errors.append(f"{tid}: {problem}")
    for item in pending:
        if item.get("term_id") not in seen:
            errors.append(f"pending 中的 {item.get('term_id')} 不在 terms 中")
        if item.get("status") != "pending":
            errors.append(f"pending 中的 {item.get('term_id')} 状态不是 pending")
    source_ids = set()
    for source in sources:
        sid = source.get("source_id")
        if sid in source_ids:
            errors.append(f"source_id 重复：{sid}")
        source_ids.add(sid)
        if not str(source.get("title") or "").strip():
            warnings.append(f"{sid} 缺少 title")
        for ex in source.get("excerpts") or []:
            if not str(ex.get("quote") or "").strip() or not str(ex.get("locator") or "").strip():
                errors.append(f"{sid} 的摘录缺少 quote/locator")
    evidence_ids = set()
    for ev in evidence:
        eid = ev.get("evidence_id")
        if eid in evidence_ids:
            errors.append(f"evidence_id 重复：{eid}")
        evidence_ids.add(eid)
        if ev.get("term_id") not in seen:
            errors.append(f"证据 {eid} 的 term_id 不在 terms 中")
        if (ev.get("source_id"), ev.get("excerpt_id")) not in source_index:
            errors.append(f"证据 {eid} 的来源摘录不存在")
    for change in changes:
        if not str(change.get("change_id") or "").strip():
            errors.append("变更缺少 change_id")
        if change.get("type") not in CHANGE_TYPES and change.get("type") not in ("merge", "revise", "add", "mark_pending", "verify"):
            warnings.append(f"变更 {change.get('change_id')} 类型未知：{change.get('type')}")
    collected = [t for t in terms if t.get("status") == "collected"]
    for key in ("zh", "en"):
        values = {}
        for term in collected:
            value = norm(term.get(key))
            if not value:
                continue
            if value in values:
                warnings.append(f"{key} 重复：{values[value]} / {term.get('term_id')} = {term.get(key)}")
            values[value] = term.get("term_id")
    return {"ok": not errors, "errors": errors, "warnings": warnings}


def write_outputs(out_dir: Path, case_id: str, mode: str, input_doc, terms, evidence, changes,
                  sources, meta):
    out_dir.mkdir(parents=True, exist_ok=True)
    pending = [t for t in terms if t.get("status") == "pending"]
    source_index = {}
    for source in sources:
        for ex in source.get("excerpts") or []:
            source_index[(source["source_id"], ex["excerpt_id"])] = ex
    validation = validate_outputs(terms, pending, sources, evidence, changes, source_index)
    run_log = {
        "case_id": case_id,
        "mode": mode,
        "model": meta.get("model") or "not recorded",
        "harness": meta.get("harness") or "not recorded",
        "tools": meta.get("tools") or ["python3 termbase.py"],
        "network_used": False,
        "started_at": meta.get("started_at"),
        "finished_at": now_iso(),
        "human_revisions": meta.get("human_revisions") or [],
        "known_limitations": meta.get("known_limitations") or [
            "仅在提供的离线材料范围内工作；未联网检索。",
            "术语定义与边界依据来源摘录；未做领域专家终审。",
        ],
    }
    result = {
        "case_id": case_id,
        "mode": mode,
        "status": "ok" if validation["ok"] else "needs_review",
        "outputs": {name.replace(".json", ""): name for name in OUTPUT_FILES},
        "counts": {
            "terms": len(terms),
            "collected": len(terms) - len(pending),
            "pending": len(pending),
            "sources": len(sources),
            "evidence": len(evidence),
            "changes": len(changes),
        },
        "terms": terms,
        "pending": pending,
        "sources": sources,
        "evidence": evidence,
        "changes": changes,
        "validation": validation,
    }
    summary_lines = [
        f"# {case_id} 运行摘要",
        "",
        f"- 模式：{mode}",
        f"- 术语：{len(terms)} 条（collected {len(terms) - len(pending)}，pending {len(pending)}）",
        f"- 来源：{len(sources)} 个；证据：{len(evidence)} 条；变更：{len(changes)} 条",
        f"- 校验：{'通过' if validation['ok'] else '有问题'}",
        "",
        "## 条目状态",
        "",
    ]
    for term in terms:
        summary_lines.append(f"- `{term.get('term_id')}` {term.get('zh')} / {term.get('en')} — {term.get('status')}")
        if term.get("status") == "pending":
            summary_lines.append(f"  - 待补证：{term.get('status_reason')}")
    if validation["errors"]:
        summary_lines += ["", "## 校验错误", ""] + [f"- {e}" for e in validation["errors"]]
    if validation["warnings"]:
        summary_lines += ["", "## 校验提醒", ""] + [f"- {w}" for w in validation["warnings"]]
    summary_lines += ["", "## 已知限制", ""] + [f"- {x}" for x in run_log["known_limitations"]]
    files = {
        "terms.json": {"library_version": input_doc.get("material_version") or "1.0.0", "terms": terms},
        "pending.json": {"library_version": input_doc.get("material_version") or "1.0.0", "terms": pending},
        "sources.json": {"sources": sources},
        "evidence.json": {"evidence": evidence},
        "changes.json": {"changes": changes},
        "run-log.json": run_log,
        "summary.md": "\n".join(summary_lines) + "\n",
        "result.json": result,
    }
    raw_dir = out_dir / "raw"
    for name, payload in files.items():
        if name.endswith(".json"):
            dump_json(raw_dir / name, payload)
            dump_json(out_dir / name, payload)
        else:
            (raw_dir / name).write_text(payload, encoding="utf-8")
            (out_dir / name).write_text(payload, encoding="utf-8")
    return validation, result


def run_command(args):
    input_path = Path(args.input).expanduser().resolve()
    if not input_path.is_file():
        raise SystemExit(f"找不到 input.json：{input_path}")
    input_doc = load_json(input_path)
    base = input_path.parent
    source_path = resolve(base, input_doc.get("source_index"))
    if not source_path or not source_path.is_file():
        raise SystemExit(f"找不到来源索引：{source_path}")
    sources, excerpts = load_sources(source_path)
    if not sources:
        raise SystemExit("来源索引中没有 sources")
    mode = str(input_doc.get("mode") or "build").strip().lower()
    if mode not in ("build", "audit", "maintain"):
        raise SystemExit(f"未知模式：{mode}")
    out_dir = Path(args.out).expanduser().resolve() if args.out else resolve(base, input_doc.get("output_directory"))
    if not out_dir:
        raise SystemExit("没有输出目录：请传 --out 或在 input.json 设置 output_directory")
    meta = {
        "model": args.model,
        "harness": args.harness,
        "tools": ["python3 termbase.py run", "offline source pack"],
        "started_at": now_iso(),
    }
    if mode == "build":
        terms, evidence, changes = build_mode(input_doc, base, sources, excerpts, out_dir, meta)
    elif mode == "audit":
        terms, evidence, changes = audit_mode(input_doc, base, sources, excerpts, out_dir, meta)
    else:
        terms, evidence, changes = maintain_mode(input_doc, base, sources, excerpts, out_dir, meta)
    validation, result = write_outputs(
        out_dir, str(input_doc.get("case_id") or input_path.parent.name), mode,
        input_doc, terms, evidence, changes, sources, meta,
    )
    print(json.dumps({
        "case_id": result["case_id"],
        "mode": mode,
        "out": str(out_dir),
        "counts": result["counts"],
        "validation_ok": validation["ok"],
        "errors": validation["errors"][:10],
        "warnings": validation["warnings"][:10],
    }, ensure_ascii=False, indent=2))
    return 0 if validation["ok"] else 1


def validate_command(args):
    out_dir = Path(args.dir).expanduser().resolve()
    required = ["terms.json", "pending.json", "sources.json", "evidence.json", "changes.json", "run-log.json", "summary.md"]
    missing = [name for name in required if not (out_dir / name).is_file()]
    if missing:
        raise SystemExit(f"输出目录缺少文件：{', '.join(missing)}")
    terms = unwrap_list(load_json(out_dir / "terms.json"), ["terms"])
    pending = unwrap_list(load_json(out_dir / "pending.json"), ["terms"])
    sources = unwrap_list(load_json(out_dir / "sources.json"), ["sources"])
    evidence = unwrap_list(load_json(out_dir / "evidence.json"), ["evidence"])
    changes = unwrap_list(load_json(out_dir / "changes.json"), ["changes"])
    source_index = {}
    for source in sources:
        for ex in source.get("excerpts") or []:
            source_index[(source.get("source_id"), ex.get("excerpt_id"))] = ex
    result = validate_outputs(terms, pending, sources, evidence, changes, source_index)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


def main():
    parser = argparse.ArgumentParser(description="Bilingual terminology library builder")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run a case input.json")
    run.add_argument("--input", required=True)
    run.add_argument("--out")
    run.add_argument("--model", default="")
    run.add_argument("--harness", default="")
    run.set_defaults(func=run_command)
    val = sub.add_parser("validate", help="validate an output directory")
    val.add_argument("--dir", required=True)
    val.set_defaults(func=validate_command)
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
