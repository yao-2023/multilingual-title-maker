#!/usr/bin/env python3
"""Check that required text fonts are available in Figma (listAvailableFontsAsync) and
record fallbacks for missing families."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import _figma_common as fc

CHECK_JS = """const wanted = __WANTED__;
const fonts = await figma.listAvailableFontsAsync();
const out = {};
for (let i = 0; i < fonts.length; i++) {
  const fam = fonts[i].fontName.family;
  if (wanted.indexOf(fam) === -1) continue;
  if (!out[fam]) out[fam] = [];
  out[fam].push(fonts[i].fontName.style);
}
const candidates = [];
for (let i = 0; i < fonts.length; i++) {
  const fam = fonts[i].fontName.family;
  if (fam.indexOf("Noto") !== -1 || fam.indexOf("Sans") !== -1) {
    if (candidates.indexOf(fam) === -1) candidates.push(fam);
  }
}
return { ok: true, families: out, candidates: candidates.slice(0, 40), total: fonts.length };
"""


def collect_required(spec, manifest):
    families = set()
    for value in (spec.get("textRules") or {}).get("fonts", {}).values():
        if value:
            families.add(str(value))
    for layer in spec.get("layers") or []:
        if layer.get("type") == "text" and layer.get("font"):
            families.add(str(layer["font"]))
    if manifest:
        for lang in (manifest.get("languages") or {}).values():
            for layer in lang.get("layers") or []:
                if layer.get("type") == "text" and layer.get("font"):
                    families.add(str(layer["font"]))
    return sorted(families)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, help="deliverable-spec.json")
    parser.add_argument("--manifest", help="manifest.json from compose_frames.py")
    parser.add_argument("--file-key", help="Figma file key (needed for availability check)")
    parser.add_argument("--helper", help="Path to figma_mcp helper module")
    parser.add_argument("--fallback", action="append", default=[], help="MISSING=FallbackFamily (repeatable)")
    parser.add_argument("--out", required=True, help="Report JSON path")
    parser.add_argument("--dry-run", action="store_true", help="List required fonts only")
    args = parser.parse_args()

    spec = json.loads(Path(args.spec).expanduser().read_text(encoding="utf-8"))
    manifest = None
    if args.manifest:
        manifest = json.loads(Path(args.manifest).expanduser().read_text(encoding="utf-8"))

    required = collect_required(spec, manifest)
    fallback_map = {}
    for item in args.fallback or []:
        if "=" not in item:
            raise SystemExit("--fallback must be FAMILY=FallbackFamily")
        k, v = item.split("=", 1)
        fallback_map[k.strip()] = v.strip()

    report = {"required": required, "checked": False, "available": {}, "missing": [],
              "fallbacks": {}, "ok": True}

    if not args.dry_run and args.helper and args.file_key:
        helper = fc.load_helper(args.helper)
        session = helper.session_id()
        if not session:
            raise SystemExit("helper has no figma sessionId")
        js = CHECK_JS.replace("__WANTED__", json.dumps(required))
        res = fc.call_use_figma(helper, args.file_key, session, js, "check available fonts", "resource:figma-use")
        if not res.get("ok"):
            raise SystemExit(f"font check failed: {res}")
        families = res.get("families") or {}
        report["checked"] = True
        report["available"] = families
        report["candidates"] = res.get("candidates") or []
        missing = [f for f in required if f not in families]
        report["missing"] = missing
        for fam in missing:
            report["fallbacks"][fam] = fallback_map.get(fam)
        report["ok"] = all(report["fallbacks"].get(fam) for fam in missing)
    else:
        report["note"] = "not checked against Figma (dry-run or missing --helper/--file-key)"

    out_path = Path(args.out).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "checked": report["checked"], "required": required,
                      "missing": report["missing"], "fallbacks": report["fallbacks"]},
                     ensure_ascii=False, indent=2))
    if not report["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

