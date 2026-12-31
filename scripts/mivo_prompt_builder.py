#!/usr/bin/env python3
"""Build Mivo (banana3) prompts for the 11 generated main-title languages.

Follows references/mivo-prompt-template.md: exact copy, hard style constraints
("texture strictly copied from the reference"), canvas/safe-margin, generic
negatives, plus task-level negatives from the task config.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

LANGUAGE_NAMES = {
    "CN": "Simplified Chinese",
    "TC": "Traditional Chinese",
    "EN": "English",
    "KR": "Korean",
    "ES": "Spanish",
    "PT": "Portuguese",
    "JP": "Japanese",
    "FR": "French",
    "DE": "German",
    "TH": "Thai",
    "RU": "Russian",
    "ID": "Indonesian",
}


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_translations(path):
    data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    if isinstance(data, list):
        out = {}
        for row in data:
            code = row.get("code") or row.get("lang") or row.get("language")
            if not code:
                raise SystemExit("translation row needs code/lang")
            out[str(code).upper()] = row
        return out
    if isinstance(data, dict):
        if "languages" in data and isinstance(data["languages"], (dict, list)):
            return load_translations_data(data["languages"])
        return load_translations_data(data)
    raise SystemExit("Unsupported translations JSON")


def load_translations_data(data):
    if isinstance(data, list):
        return {str(r.get("code") or r.get("lang")).upper(): r for r in data}
    if isinstance(data, dict):
        return {str(k).upper(): v for k, v in data.items()}
    raise SystemExit("translations must be an object or list")


def copy_for(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("title", "mainTitle", "main_title", "copy", "text"):
            if value.get(key):
                return str(value[key]).strip()
    return ""


def parse_line_break_value(value):
    """Accept "line1|line2" or ["line1", "line2"]; return "line1|line2" or None."""
    if isinstance(value, (list, tuple)):
        parts = [str(p).strip() for p in value]
    else:
        parts = [p.strip() for p in str(value).split("|")]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return None
    return "|".join(parts)


def build_prompt(code, copy_text, reference_name, canvas_w, canvas_h, safe_margin_pct,
                 style_notes, negatives, line_break_hint):
    lang = LANGUAGE_NAMES.get(code, code)
    aspect = round(canvas_w / float(canvas_h), 3)
    lines = []
    lines.append(
        "Recreate the main title lettering in " + lang + " (" + code + "), "
        "matching the attached reference artwork: " + reference_name + "."
    )
    lines.append("")
    lines.append("COPY (must match exactly, character for character; do not add, drop or alter any character):")
    lines.append(copy_text)
    if line_break_hint:
        if "|" in line_break_hint:
            parts = [x.strip() for x in line_break_hint.split("|")]
            lines.append('LINE LAYOUT (MANDATORY): render the title as EXACTLY TWO lines in this exact order: Line 1 = "' + parts[0] + '", Line 2 = "' + parts[1] + '". Do NOT render the whole phrase on one line.')
        else:
            lines.append("Allowed line break: " + line_break_hint)
    lines.append("")
    lines.append("STYLE HARD CONSTRAINTS:")
    lines.append("- Texture MUST be strictly copied from the reference image; do NOT redesign the material or texture.")
    lines.append("- Keep the same material, gradient, stroke layer count, stroke color and stroke width, bevel and highlights as the reference.")
    lines.append("- Match the reference's letterform character, not only its material: same silhouette roundness, stroke thickness, corner softness, slant and bouncy rhythm; do NOT fall back to a generic geometric or default sans-serif letterform.")
    if style_notes:
        lines.append("- " + style_notes.strip())
    lines.append("")
    lines.append("COMPOSITION:")
    lines.append(f"- Canvas: {canvas_w}x{canvas_h} px, transparent background, aspect ratio {aspect}.")
    lines.append(f"- Keep at least {safe_margin_pct}% transparent safe margin on every side; the artwork must be complete and never cropped at any edge.")
    lines.append("- Centered, same scale and visual placement as the reference.")
    lines.append("")
    lines.append("NEGATIVE CONSTRAINTS:")
    lines.append("- No extra text, no extra stroke or glow, no extra decorations, no background.")
    for item in negatives or []:
        lines.append("- " + item)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, help="deliverable-spec.json")
    parser.add_argument("--translations", required=True, help="Translations JSON (code -> title / {title})")
    parser.add_argument("--reference", required=True, help="CN reference PNG (complete style, glow off, no crop)")
    parser.add_argument("--out", required=True, help="Output prompts.json path")
    parser.add_argument("--prompts-dir", help="Optional dir to write one <CODE>.txt per language")
    parser.add_argument("--canvas", default="4096x1024", help="Mivo canvas WxH (default 4096x1024)")
    parser.add_argument("--safe-margin-pct", type=float, default=3.0)
    parser.add_argument("--style-notes", default="", help="Task style notes (material/stroke details)")
    parser.add_argument("--negative", action="append", default=[], help="Task-level negative constraint (repeatable)")
    parser.add_argument("--line-break", action="append", default=[], help="CODE=line1|line2 hint (repeatable)")
    parser.add_argument("--languages", help="Comma-separated codes to include (default: spec languages minus CN)")
    parser.add_argument("--include-cn", action="store_true", help="Also build a prompt for CN")
    args = parser.parse_args()

    spec = json.loads(Path(args.spec).expanduser().read_text(encoding="utf-8"))
    mivo_cfg = spec.get("mivo")
    if mivo_cfg is None:
        mivo_cfg = {}
    if not isinstance(mivo_cfg, dict):
        raise SystemExit("deliverable-spec.json 的 mivo 必须是对象（如 {\"styleNotes\": \"...\", \"negatives\": [...]}），当前是 " + type(mivo_cfg).__name__)
    spec_style_notes = mivo_cfg.get("styleNotes", "")
    if spec_style_notes is not None and not isinstance(spec_style_notes, str):
        raise SystemExit("mivo.styleNotes must be a string")
    spec_negatives = mivo_cfg.get("negatives") or []
    if not isinstance(spec_negatives, list) or any(not isinstance(x, str) for x in spec_negatives):
        raise SystemExit("mivo.negatives must be a list of strings")
    if not args.style_notes:
        args.style_notes = spec_style_notes or ""
    task_negatives = list(args.negative or []) + list(spec_negatives)
    translations = load_translations(args.translations)
    try:
        cw, ch = [int(v) for v in args.canvas.lower().split("x")]
    except Exception:
        raise SystemExit("--canvas must be WxH")
    reference = Path(args.reference).expanduser()
    if not reference.is_file():
        raise SystemExit(f"reference not found: {reference}")
    ref_sha = _sha256_file(reference)

    if args.languages:
        codes = [c.strip().upper() for c in args.languages.split(",") if c.strip()]
    else:
        codes = [str(c).upper() for c in spec.get("languages", [])]
        if not args.include_cn:
            codes = [c for c in codes if c != "CN"]

    hints = {}
    # 先读 deliverable-spec.json 的 lineBreak（{CODE: "第一行|第二行"} 或 {CODE: ["第一行", "第二行"]}），命令行再覆盖
    spec_line_breaks = spec.get("lineBreak") or {}
    if not isinstance(spec_line_breaks, dict):
        raise SystemExit("deliverable-spec.json 的 lineBreak 必须是对象：{语言: \"第一行|第二行\"}")
    for raw_code, value in spec_line_breaks.items():
        parsed = parse_line_break_value(value)
        if not parsed:
            raise SystemExit(f"spec.lineBreak[{raw_code}] must be exactly two non-empty lines (A|B)")
        hints[str(raw_code).strip().upper()] = parsed
    for item in args.line_break or []:
        if "=" not in item:
            raise SystemExit("--line-break must be CODE=line1|line2")
        code, value = item.split("=", 1)
        parsed = parse_line_break_value(value)
        if not parsed:
            raise SystemExit("--line-break must be CODE=line1|line2 (exactly two non-empty lines)")
        hints[code.strip().upper()] = parsed

    items = []
    missing = []
    for code in codes:
        if code not in translations:
            missing.append(code)
            continue
        copy_text = copy_for(translations[code])
        if not copy_text:
            missing.append(code)
            continue
        prompt = build_prompt(code, copy_text, reference.name, cw, ch, args.safe_margin_pct,
                              args.style_notes, task_negatives, hints.get(code))
        items.append({
            "code": code,
            "language": LANGUAGE_NAMES.get(code, code),
            "copy": copy_text,
            "lineBreakHint": hints.get(code, ""),
            "prompt": prompt,
            "promptSha256": _sha256_text(prompt),
            "key": code + ":" + _sha256_text(prompt)[:12],
            "reference": str(reference),
            "referenceSha256": ref_sha,
            "canvas": {"width": cw, "height": ch},
        })

    if missing:
        raise SystemExit(f"missing translations for: {', '.join(missing)}")

    report = {
        "reference": str(reference),
        "referenceSha256": ref_sha,
        "canvas": {"width": cw, "height": ch},
        "safeMarginPct": args.safe_margin_pct,
        "count": len(items),
        "items": items,
    }
    out_path = Path(args.out).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.prompts_dir:
        pdir = Path(args.prompts_dir).expanduser()
        pdir.mkdir(parents=True, exist_ok=True)
        for item in items:
            (pdir / (item["code"] + ".txt")).write_text(item["prompt"], encoding="utf-8")

    print(f"built {len(items)} prompts -> {out_path}")
    for item in items:
        first = item["copy"].replace(chr(10), " / ")
        print(f"  {item['code']}: {first[:60]}")


if __name__ == "__main__":
    main()

