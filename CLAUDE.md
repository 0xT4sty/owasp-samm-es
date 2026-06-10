# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Purpose

Spanish (es-ES) translation of the OWASP SAMM model. The repo contains:

- `translate.py` — script that downloads the upstream model from `owaspsamm/core` (develop branch), translates the translatable fields with the Claude API, and writes the result to `model/`.
- `model/` — the translated YAML files (302 files), mirroring the upstream `model/` structure exactly (activities, answer_sets, business_functions, maturity_levels, practice_levels, questions, security_practices, streams). This layout matches the upstream Crowdin config (`/es/%original_path%/%original_file_name%`).
- `generate_spreadsheet.py` — generates the Spanish assessment spreadsheet (`SAMM_spreadsheet_ES.xlsx`). Port of [owaspsamm/toolbox-spreadsheet](https://github.com/owaspsamm/toolbox-spreadsheet): injects the translated model into the hidden `imp-questions`/`imp-answers` sheets of the template and translates the template's static UI strings.
- `resources/SAMM_spreadsheet_template.xlsx` — vendored copy of the upstream toolbox template (English). Do not edit; UI translations are applied at generation time.
- `resources/es_strings.json` — exact-match EN→ES dictionary for the template's static strings (instructions, headers, chart titles). Keys must match the template strings byte-for-byte (including trailing spaces and `\n`).

Untracked/ignored working artifacts: `source/` (downloaded upstream model), `.translation_cache.json` (per-file progress cache), `.env` (holds `ANTHROPIC_API_KEY`), `.venv/`.

## Commands

```bash
pip install anthropic requests "ruamel.yaml"
export ANTHROPIC_API_KEY=sk-ant-...   # or put it in .env (auto-loaded)
python translate.py                    # default model: claude-haiku-4-5-20251001
python translate.py --model claude-sonnet-4-6   # higher quality
python translate.py --force            # re-translate files already cached
```

There are no tests or linters. The script is resumable: completed files are recorded in `.translation_cache.json` and skipped on re-run; to re-translate a single file, delete its entry from the cache (or use `--force` for everything).

Generate the Spanish spreadsheet from the translated model:

```bash
python generate_spreadsheet.py --version v2.1.1-es   # writes SAMM_spreadsheet_ES.xlsx
```

It prints any template strings not found in `resources/es_strings.json`; most of the report is intentional skips (question IDs, credits, license names, hidden legacy Lookups answers, and Benchmark dropdown option values, which stay in English for compatibility with the OWASP benchmarking import). Sheet tab names also stay in English because cross-sheet formulas reference them literally and openpyxl does not rewrite formulas on rename.

Important: the template contains a leftover external-workbook link plus sheet-scoped defined names pointing into it (`'[1]DV-Lists'!...`). openpyxl corrupts the external link part on re-save (Excel then prompts to "repair" the file), so `generate_spreadsheet.py` drops both the link and those defined names before saving. If Excel ever shows a repair prompt on the generated file again, diagnose by bisecting parts of the xlsx ZIP against the template.

## How translation works

- `TRANSLATABLE` in translate.py maps each YAML `type` (Function, Practice, Stream, PracticeLevel, Activity, Question, AnswerSet, MaturityLevel) to the fields that get translated. All other fields (ids, GUIDs, links, order, letter) must remain untouched.
- AnswerSet is special-cased: the `text` of each entry in its `values` list is translated via the `_answers_texts` payload key.
- YAML is read/written with ruamel.yaml (`preserve_quotes`, `width=4096`) to keep upstream formatting and comments intact. Comments in the output files stay in English by design — only field values are translated.
- The Claude system prompt enforces es-ES formal technical style, keeps widely-used acronyms (SAST, DAST, SBOM, CI/CD, OWASP) untranslated, and preserves Markdown formatting.

## Editing translations

When fixing or improving translations, edit the YAML files in `model/` directly. Keep ids/GUIDs and structure identical to upstream — only translated field values may differ from the source.
