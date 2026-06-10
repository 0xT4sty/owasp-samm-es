#!/usr/bin/env python3
"""
Generate the Spanish OWASP SAMM toolbox spreadsheet from the translated model.

Port of owaspsamm/toolbox-spreadsheet (toolkit_updater.py) adapted to:
  - run locally (no Docker/GitHub Action paths)
  - inject the Spanish model from ./model/
  - translate the static UI strings of the template via resources/es_strings.json
  - pull business function / security practice header names from the model itself,
    so static headers match the dynamic content exactly

Usage:
  pip install openpyxl pyyaml
  python generate_spreadsheet.py [--version v2.1.1] [--output SAMM_spreadsheet_ES.xlsx]
"""

import argparse
import fnmatch
import json
import os
from pathlib import Path

import yaml
from openpyxl import load_workbook

TEMPLATE_FILE = Path("resources/SAMM_spreadsheet_template.xlsx")
STRINGS_FILE = Path("resources/es_strings.json")
MODEL_DIR = Path("model")
DEFAULT_OUTPUT = "SAMM_spreadsheet_ES.xlsx"

# Canonical English names (as they appear in the template) -> model file
EN_FUNCTIONS = {
    "Governance": "Governance.yml",
    "Design": "Design.yml",
    "Implementation": "Implementation.yml",
    "Verification": "Verification.yml",
    "Operations": "Operations.yml",
}
EN_PRACTICES = {
    "Strategy & Metrics": "G-Strategy-Metrics.yml",
    "Policy & Compliance": "G-Policy-Compliance.yml",
    "Education & Guidance": "G-Education-Guidance.yml",
    "Threat Assessment": "D-Threat-Assessment.yml",
    "Security Requirements": "D-Security-Requirements.yml",
    "Secure Architecture": "D-Secure-Architecture.yml",
    "Secure Build": "I-Secure-Build.yml",
    "Secure Deployment": "I-Secure-Deployment.yml",
    "Defect Management": "I-Defect-Management.yml",
    "Architecture Assessment": "V-Architecture-Assessment.yml",
    "Requirements Testing": "V-Requirements-Testing.yml",
    "Security Testing": "V-Security-Testing.yml",
    "Incident Management": "O-Incident-Management.yml",
    "Environment Management": "O-Environment-Management.yml",
    "Operational Management": "O-Operational-Management.yml",
}

# Sheets whose content is fully regenerated; skip during string translation
IMPORT_SHEETS = ("imp-questions", "imp-answers")


def load_dictionary(path: Path) -> dict:
    result = {}
    for yaml_file in sorted(fnmatch.filter(os.listdir(path), "*.yml")):
        with open(path / yaml_file, encoding="utf-8") as f:
            result[yaml_file.rsplit(".", 1)[0]] = yaml.safe_load(f)
    return result


def get_id(dictionary, find_key, value, return_key):
    for key, doc in dictionary.items():
        if find_key in doc and doc[find_key] == value:
            return doc[return_key] if return_key else key
    return None


def build_translations() -> dict:
    translations = json.loads(STRINGS_FILE.read_text(encoding="utf-8"))
    for en_name, fname in EN_FUNCTIONS.items():
        doc = yaml.safe_load((MODEL_DIR / "business_functions" / fname).read_text(encoding="utf-8"))
        translations[en_name] = doc["name"]
    for en_name, fname in EN_PRACTICES.items():
        doc = yaml.safe_load((MODEL_DIR / "security_practices" / fname).read_text(encoding="utf-8"))
        translations[en_name] = doc["name"]
    return translations


def build_answer_rows(answer_sets: dict) -> tuple[list, list]:
    """Return (raw answer-set rows for index lookup, imp-answers rows)."""
    raw = []
    for key in sorted(answer_sets):
        row = [key]
        for field in ("text", "value"):
            for x in range(4):
                row.append(answer_sets[key]["values"][x][field])
        raw.append(row)

    imp_rows = [["ANS_SET_CODE", "A", "B", "C", "D", "A_W", "B_W", "C_W", "D_W"]]
    for idx, row in enumerate(raw):
        imp_rows.append([idx, "No"] + row[2:])
    return raw, imp_rows


def build_question_rows(model: dict, answer_raw: list) -> list:
    q, s, a, p, f, aS, m, pL = (
        model["questions"], model["streams"], model["activities"],
        model["security_practices"], model["business_functions"],
        model["answer_sets"], model["maturity_levels"], model["practice_levels"],
    )
    rows = [["ID", "Business Function", "Security Practice", "Activity",
             "Maturity", "Question", "Guidance", "Answer Option"]]
    for t in sorted(q):
        parts = t.split("-")
        qid = f"{parts[0]}-{parts[1]}-{parts[3]}-{parts[2]}-1"
        stream_id = get_id(a, "id", q[t]["activity"], "stream")
        practice_id = get_id(s, "id", stream_id, "practice")
        level_id = get_id(a, "id", q[t]["activity"], "level")
        answer_key = get_id(aS, "id", q[t]["answerSet"], "")
        answer_idx = next(i for i, row in enumerate(answer_raw) if answer_key in row)
        rows.append([
            qid,
            get_id(f, "id", get_id(p, "id", practice_id, "function"), "name"),
            get_id(p, "id", practice_id, "name"),
            get_id(s, "id", stream_id, "name"),
            get_id(m, "id", get_id(pL, "id", level_id, "maturityLevel"), "number"),
            q[t]["text"],
            "\r ".join(q[t]["quality"]),
            answer_idx,
        ])
    return rows


def translate_static_strings(wb, translations: dict) -> tuple[int, list]:
    replaced = 0
    missing = []
    for ws in wb.worksheets:
        if ws.title in IMPORT_SHEETS:
            continue
        protected = ws.protection.sheet
        ws.protection.sheet = False
        for row in ws.iter_rows():
            for cell in row:
                v = cell.value
                if isinstance(v, str) and not v.startswith("="):
                    if v in translations:
                        cell.value = translations[v]
                        replaced += 1
                    elif len(v) > 3 and not v.startswith("http"):
                        missing.append(f"{ws.title}!{cell.coordinate}: {v[:60]}")
        ws.protection.sheet = protected
        for chart in ws._charts:
            replaced += translate_chart_title(chart, translations)
    return replaced, missing


def purge_external_defined_names(wb) -> None:
    """Remove defined names that reference an external workbook ([1]Sheet!...)."""
    if hasattr(wb.defined_names, "items"):  # openpyxl >= 3.1
        containers = [wb.defined_names] + [ws.defined_names for ws in wb.worksheets]
        for container in containers:
            stale = [n for n, d in list(container.items()) if "[1]" in (d.value or "")]
            for n in stale:
                del container[n]
    else:  # openpyxl 3.0.x
        dnl = wb.defined_names
        dnl.definedName = [d for d in dnl.definedName if "[1]" not in (d.value or "")]


def translate_chart_title(chart, translations: dict) -> int:
    try:
        runs = [r for p in chart.title.tx.rich.p for r in (p.r or [])]
    except AttributeError:
        return 0
    text = "".join(r.t or "" for r in runs)
    if text in translations:
        runs[0].t = translations[text]
        for r in runs[1:]:
            r.t = ""
        return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Spanish SAMM spreadsheet")
    parser.add_argument("--version", default=None, help="Model version shown in the Attribution sheet")
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    print("Loading Spanish model…")
    model = {d: load_dictionary(MODEL_DIR / d) for d in (
        "questions", "streams", "activities", "security_practices",
        "business_functions", "answer_sets", "maturity_levels", "practice_levels",
    )}

    answer_raw, answer_rows = build_answer_rows(model["answer_sets"])
    question_rows = build_question_rows(model, answer_raw)
    print(f"  {len(question_rows) - 1} questions, {len(answer_rows) - 1} answer sets")

    print("Loading template…")
    wb = load_workbook(TEMPLATE_FILE)

    # The template carries a leftover external link (Z:\toreontop\...) that no
    # formula uses. openpyxl re-writes it with a dangling relationship id
    # (drops rId1 of the xxl21:alternateUrls extension), which makes Excel
    # prompt to repair the file on open. Dropping the link avoids both issues,
    # but the template also has sheet-scoped defined-name duplicates pointing
    # into that external book ('[1]DV-Lists'!...) which must go with it.
    wb._external_links = []
    purge_external_defined_names(wb)

    print("Translating static strings…")
    translations = build_translations()
    replaced, missing = translate_static_strings(wb, translations)
    print(f"  {replaced} cells translated")

    print("Injecting model data…")
    ws_q = wb["imp-questions"]
    ws_a = wb["imp-answers"]
    ws_q.delete_cols(1, 20)
    ws_q.delete_rows(1, 250)
    ws_a.delete_cols(1, 20)
    ws_a.delete_rows(1, 250)
    for row in question_rows:
        ws_q.append(row)
    for row in answer_rows:
        ws_a.append(row)

    intro = wb["Attribution and License"]
    if args.version:
        intro.protection.sheet = False
        intro["B3"] = "'" + args.version
        intro.protection.sheet = True

    wb.save(args.output)
    print(f"\nDone: {args.output}")
    if missing:
        print(f"\n{len(missing)} untranslated strings (review resources/es_strings.json if relevant):")
        for m in missing:
            print("  -", m)


if __name__ == "__main__":
    main()
