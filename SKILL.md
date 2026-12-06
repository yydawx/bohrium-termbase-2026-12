---
name: bilingual-termbase-builder
description: Build, audit, and maintain an evidence-grounded Chinese-English terminology library for a declared scientific domain, using only offline source cards. Use when a case provides input.json with mode build/audit/maintain plus materials/sources.json (and optionally brief.json, existing-library.json, existing-evidence.json, change-requests.json). Produces terms.json, pending.json, sources.json, evidence.json, changes.json, run-log.json and summary.md.
---

# Bilingual Terminology Base Builder

## What this skill is for

Use this skill when a task asks for a reusable, traceable Chinese-English
terminology table for a scientific domain or sub-field, and supplies offline
sources (source cards + `sources.json`). It supports three modes:

- **build**: create a new table from a declared domain and concept brief.
- **audit**: check an existing table, evidence and source cards for missing
  evidence, duplicate expressions, broken references and pending items.
- **maintain**: apply public change requests (merge, revise, add, verify) to an
  existing table while preserving stable IDs and before/after records.

Do not use it for full-text retrieval, abstract-only claims without locators,
or domains outside the declared scope. It never invents evidence and never
pads the table to hit a count.

## Inputs

The case directory is described by `input.json` (the platform may expose the
same object as `/input/case.json`). Key fields:

| field | meaning |
|---|---|
| `mode` | `build`, `audit` or `maintain` |
| `domain` / `subfield` / `scope` | declared, frozen scope |
| `target_term_count` | range control, not a quota to fabricate |
| `source_index` | path to `materials/sources.json` |
| `existing_library` | path to an existing table (audit/maintain) |
| `evidence_file` | path to existing evidence (audit/maintain) |
| `change_requests` | path to public change requests (maintain) |
| `output_directory` | default output location; `--out` overrides |

For `build`, also read `materials/brief.json` with a `concepts` list. Each
concept has `zh`, `en`, optional `aliases`, `definition` and
`usage_boundary`. If no brief exists, freeze one from the public task before
running; do not invent concepts on the fly.

Source cards (`materials/source-cards/*.md`) are the reading version of
`sources.json`. They describe the same material and must not be counted twice.
A source may have `relation: same_work_as Sxx` and no excerpts; it is metadata
only and must not produce evidence.

## Outputs

Write these files to the output directory:

| file | content |
|---|---|
| `terms.json` | `library_version` + `terms`; fields: `term_id`, `zh`, `en`, `subfield`, `definition`, `usage_boundary`, `aliases`, `evidence_ids`, `status`, `status_reason` |
| `pending.json` | the subset of terms with `status=pending`, same fields, reason stating what is missing or conflicting |
| `sources.json` | sources with stable `source_id`/`work_id`, language, URL, read scope and excerpts |
| `evidence.json` | `evidence_id`, `term_id`, `source_id`, `excerpt_id`, exact `quote`, `locator`, `support_type` (`term_usage` / `definition` / `bilingual_mapping`), `concept_note` |
| `changes.json` | create/merge/revise/add/mark_pending/verify changes with before/after, reason and evidence IDs |
| `run-log.json` | actual model, harness, tools, offline flag, timestamps, human revisions and known limitations |
| `summary.md` | counts, per-term status, key revisions, unfinished parts |
| `result.json` | `case_id`, mode, counts, validation result and output file map |

The automatic output is also written under `raw/`; human edits, if any, must be
recorded separately and must not overwrite `raw/`.

## Workflow

1. Resolve and read `input.json`; resolve paths relative to its directory.
2. Load `sources.json`; flatten excerpts by `(source_id, excerpt_id)`.
3. Choose mode:
   - **build**: for each brief concept, find excerpts that contain `zh`, `en`
     or an alias. A collected term needs at least one `definition` or
     `bilingual_mapping` evidence; keyword occurrence alone is `term_usage`
     and is not enough. If the Chinese or English expression lacks supporting
     evidence, mark pending.
   - **audit**: ingest the existing table/evidence, validate every reference
     and quote, detect duplicate zh/en/alias expressions, and emit proposed
     merges and pending reasons. Preserve all term IDs.
   - **maintain**: apply public requests in order. Merge keeps the target ID
     and records `merged_from`; revise records before/after; add requires
     evidence; mark_pending keeps a stated reason. Re-point merged evidence to
     the target so references stay valid.
4. Validate cross-references: unique IDs, evidence→term/source/excerpt, quotes
   matching the source excerpt, non-empty locators, pending reasons, and no
   duplicate collected expressions.
5. Write the seven files plus `result.json`; if validation fails, do not hide
   the errors — report them in `summary.md` and the response.

## Commands

```bash
# Run a case (offline)
python3 scripts/termbase.py run --input path/to/input.json --out path/to/out \
  --model "<actual model/version>" --harness "<actual harness>"

# Validate an existing output directory
python3 scripts/termbase.py validate --dir path/to/out
```

Platform runtime: the skill is mounted at `/skills/weekly-skill`; the case
input may be `/input/case.json`; write to `/app/output`. For example:

```bash
python3 /skills/weekly-skill/scripts/termbase.py run \
  --input /input/case.json --out /app/output \
  --model "<model>" --harness "<harness>"
```

## Hard rules

- **Offline only.** Use only the provided source cards and `sources.json`.
  Never claim a web search, full-text read or external database access.
- **Evidence before prose.** `quote` must be an exact short excerpt from the
  source; `locator` must identify where it came from. Do not put a paraphrase
  in `quote`. `concept_note` explains why the quote supports the term.
- **No fabricated coverage.** If evidence is missing, put the term in
  `pending.json` with a reason. A target count is a range control, not a quota.
- **One concept per ID.** Merge singular/plural, abbreviation and synonym
  variants only with a recorded reason. Do not merge different concepts.
- **Preserve IDs.** Audit and maintain must keep existing `term_id`s. Merges
  record the old IDs in `merged_from` and re-point evidence.
- **Bilingual support.** A collected term should have both Chinese and English
  expressions supported by evidence; if only one side is sourced, mark pending
  rather than translating without support.
- **Source identity.** A reprint and its original entry are the same work; use
  one for evidence and record the other as metadata. Do not double count.
- **Package limits.** Text only (`.md`, `.txt`, `.json`, `.yaml`, `.csv`,
  `.py`, `.sh`, `.svg`, etc.). No PDF/DOCX/PPTX/PNG binaries, no credentials,
  no symlinks; keep the skill under 50 files, 500 KB per file and 2 MB total.

## Failure handling

- Missing `input.json`, `sources.json` or `brief.json`: stop and report the
  exact missing path; do not fabricate a brief.
- No evidence for a concept: write a pending entry with the missing evidence
  kind (definition / Chinese usage / English usage / bilingual mapping).
- Broken evidence reference or quote mismatch: keep the term pending and list
  the exact `evidence_id` and source excerpt in the reason.
- Duplicate IDs: fail validation and report the duplicate; do not silently
  renumber.
- If the harness supplies a different `result.json` shape, keep the same
  case/output information and follow the harness contract; do not omit it.

## Minimal example

See `examples/C02-mini/` for a two-term build example and the command in
`examples/C02-mini/README.md`. The example is illustrative only; never submit
official case answers as examples.
