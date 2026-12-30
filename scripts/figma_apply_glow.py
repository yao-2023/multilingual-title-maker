#!/usr/bin/env python3
"""Apply the editable Figma outer-glow (DROP_SHADOW) to main-title layers of a COMPONENT_SET.

Figma has no separate "outer glow": use Drop shadow with offset 0/0, spread 0,
color + opacity from the CN PSD OuterGlow, and showShadowBehindNode = true
("显示在透明区域后面", otherwise the halo gets pixelated).

Writes a glow json record used by figma_audit.py (--glow-json) for verification."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import _figma_common as fc

APPLY_JS = """const setId = __SET_ID__;
const cfg = __CFG__;
const set = await figma.getNodeByIdAsync(setId);
if (!set) return { ok: false, error: "component set not found: " + setId };
const results = [];
for (const c of set.children) {
  const code = String(((c.variantProperties || {})["语言"]) || String(c.name).split("=").pop() || "").toUpperCase();
  if (cfg.skip.indexOf(code) !== -1) { results.push({ code: code, skipped: true }); continue; }
  const kids = c.children || [];
  let main = kids.find(k => k.name === cfg.mainLayer);
  if (!main) main = kids.find(k => k.name.indexOf("主标题") !== -1);
  if (!main) { results.push({ code: code, error: "main title layer not found" }); continue; }
  main.effects = [cfg.effect];
  results.push({ code: code, nodeId: main.id, name: main.name });
}
return { ok: true, setId: set.id, results: results };
"""


def parse_hex(value):
    """Accept #FEFDD9 / FEFDD9 / #FD9 / FD9 (with optional whitespace)."""
    s = str(value).strip().lstrip("#").strip()
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in s):
        raise SystemExit(f"invalid color: {value!r} (expected 6-digit hex like FEFDD9)")
    return [int(s[i:i + 2], 16) for i in (0, 2, 4)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", help="deliverable-spec.json (for languages / default skip CN)")
    parser.add_argument("--component-set-id", required=True)
    parser.add_argument("--file-key")
    parser.add_argument("--helper", help="Path to figma_mcp helper module")
    parser.add_argument("--radius", type=float, required=True, help="Drop shadow blur radius (Figma px)")
    parser.add_argument("--color", default="FEFDD9", help="Glow color hex (default FEFDD9)")
    parser.add_argument("--opacity", type=float, default=79.0, help="Glow opacity percent (default 79)")
    parser.add_argument("--spread", type=float, default=0.0, help="Spread — keep 0 (non-zero fills the bounding box)")
    parser.add_argument("--offset-x", type=float, default=0.0)
    parser.add_argument("--offset-y", type=float, default=0.0)
    parser.add_argument("--main-layer", default="主标题")
    parser.add_argument("--skip-languages", default="CN", help="Comma separated, default CN")
    parser.add_argument("--out", required=True, help="Glow json path (for figma_audit --glow-json)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    rgb = parse_hex(args.color)
    if args.radius < 0:
        raise SystemExit(f"invalid radius: {args.radius} (must be >= 0)")
    if not (0 <= args.opacity <= 100):
        raise SystemExit(f"invalid opacity: {args.opacity} (percent 0-100)")
    if abs(args.spread) > 0.001:
        raise SystemExit(
            "spread must stay 0: PSD choke is NOT a Figma spread — a non-zero spread fills the "
            "whole bounding box as a bright band. Use radius/color/opacity instead."
        )
    skip = [s.strip().upper() for s in args.skip_languages.split(",") if s.strip()]
    effect = {
        "type": "DROP_SHADOW",
        "color": {"r": rgb[0] / 255.0, "g": rgb[1] / 255.0, "b": rgb[2] / 255.0,
                  "a": round(args.opacity / 100.0, 4)},
        "offset": {"x": args.offset_x, "y": args.offset_y},
        "radius": args.radius,
        "spread": args.spread,
        "visible": True,
        "blendMode": "NORMAL",
        "showShadowBehindNode": True,
    }
    record = {
        "componentSetId": args.component_set_id,
        "skipLanguages": skip,
        "mainLayerName": args.main_layer,
        "effect": {
            "type": "DROP_SHADOW",
            "offset": {"x": args.offset_x, "y": args.offset_y},
            "radius": args.radius,
            "spread": args.spread,
            "color": rgb,
            "colorHex": "#%02X%02X%02X" % tuple(rgb),
            "opacity": round(args.opacity / 100.0, 4),
            "showShadowBehindNode": True,
        },
        "nodes": {},
        "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    out_path = Path(args.out).expanduser()

    if args.dry_run:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(record, ensure_ascii=False, indent=2))
        return

    if not (args.file_key and args.helper):
        raise SystemExit("--file-key and --helper are required unless --dry-run")
    helper = fc.load_helper(args.helper)
    session = helper.session_id()
    if not session:
        raise SystemExit("helper has no figma sessionId")

    js = (APPLY_JS.replace("__SET_ID__", json.dumps(args.component_set_id))
                 .replace("__CFG__", json.dumps({"skip": skip, "mainLayer": args.main_layer, "effect": effect})))
    res = fc.call_use_figma(helper, args.file_key, session, js, "apply main-title outer glow (drop shadow)", "resource:figma-use")
    if not res.get("ok"):
        raise SystemExit(f"apply glow failed: {res}")

    failed = []
    for item in res.get("results", []):
        if item.get("skipped"):
            continue
        if item.get("error") or not item.get("nodeId"):
            failed.append(item)
            continue
        record["nodes"][item["code"]] = item["nodeId"]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": len(failed) == 0, "applied": len(record["nodes"]), "failed": failed,
                      "out": str(out_path)}, ensure_ascii=False))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

