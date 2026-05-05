#!/usr/bin/env python3
"""
Translate OWASP SAMM model (English → Spanish) using Claude AI.

Downloads model/ from owaspsamm/core (develop branch) and outputs to
es/model/ preserving the exact directory/file structure used by the
upstream Crowdin config:
  source:      /model/**/*.yml
  translation: /es/%original_path%/%original_file_name%

Usage:
  pip install anthropic requests "ruamel.yaml"
  export ANTHROPIC_API_KEY=sk-ant-...
  python translate.py [--model claude-haiku-4-5-20251001] [--force]

Options:
  --model   Claude model to use (default: claude-haiku-4-5-20251001)
            Use claude-sonnet-4-6 for higher quality at higher cost.
  --force   Re-translate files that already exist in output.
"""

import argparse
import io
import json
import os
import sys
import zipfile
from pathlib import Path

import requests
from ruamel.yaml import YAML
import anthropic


def _load_dotenv(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ.setdefault(key.strip(), val.strip())

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

REPO_ZIP = "https://github.com/owaspsamm/core/archive/refs/heads/develop.zip"
SOURCE_PREFIX = "core-develop/model"   # path inside the ZIP
OUTPUT_ROOT = Path("model")
CACHE_FILE = Path(".translation_cache.json")

# Fields to translate per YAML `type` value
TRANSLATABLE = {
    "Function":      ["name", "description"],
    "Practice":      ["name", "shortDescription", "longDescription"],
    "Stream":        ["name", "description"],
    "PracticeLevel": ["objective"],
    "Activity":      [
        "title", "benefit", "shortDescription", "longDescription",
        "results", "metrics", "costs", "personnel", "notes",
    ],
    "Question":      ["text", "quality"],   # quality is a list
    "AnswerSet":     [],                     # handled separately via answers[].text
    "MaturityLevel": ["name", "description"],
}

SYSTEM_PROMPT = """\
Eres un traductor técnico especializado en ciberseguridad y desarrollo seguro de software.
Traduce del inglés al español (España, estilo técnico formal).

Reglas:
1. Devuelve SOLO un objeto JSON con los mismos keys que el input y los valores traducidos.
2. Si un valor está vacío (null, "", lista vacía), devuélvelo sin cambios.
3. Mantén la terminología estándar en español para seguridad: "principio de mínimo privilegio",
   "evaluación de amenazas", "arquitectura segura", "prácticas de seguridad", etc.
4. Los acrónimos técnicos en inglés ampliamente usados (SAST, DAST, SBOM, CI/CD, DevSecOps,
   OWASP) se dejan tal cual sin traducir.
5. Preserva el formato Markdown (**, *, `, listas con -) en textos que lo contengan.
6. No añadas explicaciones ni texto extra fuera del JSON.
"""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

yaml = YAML()
yaml.preserve_quotes = True
yaml.width = 4096  # avoid unwanted line wrapping


def load_cache() -> dict:
    if CACHE_FILE.exists():
        return json.loads(CACHE_FILE.read_text(encoding="utf-8-sig"))
    return {}


def save_cache(cache: dict) -> None:
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def read_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.load(f)


def write_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f)


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def download_model(dest: Path) -> None:
    """Download develop ZIP and extract model/ into dest/."""
    if dest.exists() and any(dest.iterdir()):
        print(f"  model/ already present at {dest}, skipping download.")
        return

    print("Downloading owaspsamm/core (develop)…")
    resp = requests.get(REPO_ZIP, timeout=120)
    resp.raise_for_status()

    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        model_entries = [n for n in zf.namelist() if n.startswith(SOURCE_PREFIX + "/")]
        total = len(model_entries)
        print(f"  Extracting {total} files from model/…")
        for name in model_entries:
            rel = name[len(SOURCE_PREFIX) + 1:]   # strip "core-develop/model/"
            if not rel:
                continue
            out = dest / rel
            if name.endswith("/"):
                out.mkdir(parents=True, exist_ok=True)
            else:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(zf.read(name))

    print(f"  Done. Model saved to {dest}/")


# ---------------------------------------------------------------------------
# Translation
# ---------------------------------------------------------------------------

def collect_fields(data: dict) -> dict[str, object]:
    """Return {field: value} for fields that should be translated."""
    doc_type = data.get("type", "")
    fields_to_translate = TRANSLATABLE.get(doc_type, [])
    payload: dict[str, object] = {}

    for field in fields_to_translate:
        val = data.get(field)
        if val:  # skip None / "" / []
            payload[field] = val

    # AnswerSet: translate text inside the values list (key is "values" in source YAML)
    if doc_type == "AnswerSet" and data.get("values"):
        payload["_answers_texts"] = [
            a.get("text", "") for a in data["values"]
        ]

    return payload


def translate_payload(
    client: anthropic.Anthropic,
    model: str,
    payload: dict,
    file_hint: str,
) -> dict:
    """Send payload to Claude, return translated dict."""
    message = client.messages.create(
        model=model,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Archivo: {file_hint}\n\n"
                    f"Traduce los siguientes campos al español:\n\n"
                    f"```json\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n```"
                ),
            }
        ],
    )
    raw = message.content[0].text.strip()
    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    return json.loads(raw)


def apply_translations(data: dict, translated: dict) -> None:
    """Write translated values back into data (in-place)."""
    doc_type = data.get("type", "")

    for key, val in translated.items():
        if key == "_answers_texts":
            for i, text in enumerate(val):
                if i < len(data.get("values", [])):
                    data["values"][i]["text"] = text
        else:
            data[key] = val


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def translate_model(
    source_root: Path,
    model_id: str,
    force: bool,
    cache: dict,
    client: anthropic.Anthropic,
) -> None:
    yml_files = sorted(source_root.rglob("*.yml"))
    total = len(yml_files)
    print(f"\nFound {total} YAML files to process.\n")

    for i, src in enumerate(yml_files, 1):
        rel = src.relative_to(source_root)
        out = OUTPUT_ROOT / rel
        cache_key = str(rel)

        if not force and cache.get(cache_key) == "done":
            print(f"  [{i}/{total}] SKIP  {rel}")
            continue

        data = read_yaml(src)
        payload = collect_fields(data)

        if not payload:
            # Nothing to translate — copy as-is
            write_yaml(out, data)
            cache[cache_key] = "done"
            save_cache(cache)
            print(f"  [{i}/{total}] COPY  {rel}  (no translatable fields)")
            continue

        print(f"  [{i}/{total}] XLATE {rel}  ({len(payload)} fields)…", end=" ", flush=True)
        try:
            translated = translate_payload(client, model_id, payload, str(rel))
            apply_translations(data, translated)
            write_yaml(out, data)
            cache[cache_key] = "done"
            save_cache(cache)
            print("ok")
        except Exception as exc:
            print(f"ERROR: {exc}")
            # Continue with remaining files; failed file won't be cached


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Translate OWASP SAMM model EN→ES")
    parser.add_argument(
        "--model",
        default="claude-haiku-4-5-20251001",
        help="Claude model ID (default: claude-haiku-4-5-20251001)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-translate files even if already cached",
    )
    args = parser.parse_args()

    _load_dotenv()
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit("Error: ANTHROPIC_API_KEY environment variable not set.")

    client = anthropic.Anthropic(api_key=api_key)
    cache = load_cache()

    source_root = Path("source/model")
    download_model(source_root)

    translate_model(source_root, args.model, args.force, cache, client)

    print(f"\nDone. Translated model at: {OUTPUT_ROOT}/")
    print(f"Cache: {CACHE_FILE}")


if __name__ == "__main__":
    main()
