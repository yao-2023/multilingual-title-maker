#!/usr/bin/env python3
"""Read-only Figma audit after building the multilingual COMPONENT_SET.

Checks variant count / 语言 property / variant size / layer names & geometry vs manifest,
plus cross-page inventory against a pre-build baseline (other pages must be unchanged)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import _figma_common as fc

AUDIT_JS = """const setId = __SET_ID__;
const set = await figma.getNodeByIdAsync(setId);
if (!set) return { ok: false, error: "component set not found: " + setId };
const variants = set.children.map(c => ({
  id: c.id, name: c.name, type: c.type, width: c.width, height: c.height,
  variantProperties: c.variantProperties || null,
  children: (c.children || []).map(k => ({
    name: k.name, type: k.type, x: k.x, y: k.y, width: k.width, height: k.height,
    hasImage: !!(k.fills && k.fills[0] && k.fills[0].type === "IMAGE"),
    characters: k.type === "TEXT" ? k.characters : null,
    fontSize: k.type === "TEXT" ? k.fontSize : null,
    effects: (k.effects || []).map(e => ({ type: e.type, visible: e.visible, radius: e.radius,
      spread: e.spread, offset: { x: e.offset ? e.offset.x : 0, y: e.offset ? e.offset.y : 0 },
      color: e.color ? { r: e.color.r, g: e.color.g, b: e.color.b, a: e.color.a } : null,
      showShadowBehindNode: e.showShadowBehindNode }))
  }))
}));
const pages = figma.root.children.map(p => ({
  id: p.id, name: p.name,
  children: p.children.map(c => ({ id: c.id, name: c.name, type: c.type }))
}));
return { ok: true, setId: set.id, setName: set.name,
         variantGroupProperties: set.variantGroupProperties,
         pageId: set.parent ? set.parent.id : null,
         variants: variants, pages: pages };
"""


def _hex_rgb(value):
    if isinstance(value, str):
        s = value.strip().lstrip("#")
        if len(s) == 3:
            s = "".join(ch * 2 for ch in s)
        if len(s) == 6:
            try:
                return [int(s[i:i + 2], 16) for i in (0, 2, 4)]
            except ValueError:
                return None
        return None
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return [float(v) for v in value[:3]]
    return None


def _glow_problems(effects, expected, tol=0.3):
    shadows = [e for e in (effects or []) if e.get("type") == "DROP_SHADOW"]
    if not shadows:
        return ["missing DROP_SHADOW effect"]
    # Prefer a visible drop shadow; if all are hidden, report that.
    e = next((s for s in shadows if s.get("visible", True)), shadows[0])
    problems = []
    if not e.get("visible", True):
        problems.append("drop shadow not visible")
    if abs(float(e.get("spread", 0) or 0)) > 0.001:
        problems.append("spread=%s must be 0" % e.get("spread"))
    if not e.get("showShadowBehindNode", False):
        problems.append("showShadowBehindNode must be true")
    exp_r = expected.get("radius")
    if exp_r is not None and abs(float(e.get("radius", 0)) - float(exp_r)) > tol:
        problems.append("radius %s != %s" % (e.get("radius"), exp_r))
    exp_offset = expected.get("offset")
    if isinstance(exp_offset, dict):
        got_off = e.get("offset") or {}
        for key in ("x", "y"):
            if key in exp_offset and abs(float(got_off.get(key, 0)) - float(exp_offset.get(key, 0))) > tol:
                problems.append("offset.%s %s != %s" % (key, got_off.get(key), exp_offset.get(key)))
    c = e.get("color") or {}
    exp_color = _hex_rgb(expected.get("color"))
    if exp_color:
        for i, key in enumerate(("r", "g", "b")):
            if abs(float(c.get(key, 0)) * 255 - float(exp_color[i])) > 2:
                problems.append("color.%s mismatch" % key)
    exp_a = expected.get("opacity")
    if exp_a is not None:
        exp_a = float(exp_a)
        if exp_a > 1:  # tolerate percent-style glow json (e.g. 79 instead of 0.79)
            exp_a = exp_a / 100.0
        if abs(float(c.get("a", 0)) - exp_a) > 0.02:
            problems.append("opacity %s != %s" % (c.get("a"), exp_a))
    return problems


def _pages_map(pages):
    return {p["id"]: p for p in pages or []}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--component-set-id", required=True)
    parser.add_argument("--file-key", required=True)
    parser.add_argument("--helper", required=True)
    parser.add_argument("--baseline", help="Pre-build page inventory JSON (from figma_build_component_set --baseline-out)")
    parser.add_argument("--allowed-page-id", help="Page allowed to change (defaults to the component set's parent page)")
    parser.add_argument("--out", required=True, help="Audit report JSON")
    parser.add_argument("--snapshot-out", help="Write current page inventory JSON here")
    parser.add_argument("--geom-tolerance", type=float, default=0.75)
    parser.add_argument("--glow-json", help="Glow record from figma_apply_glow.py — verify DROP_SHADOW glow on main titles")
    parser.add_argument("--glow-tolerance", type=float, default=0.3)
    args = parser.parse_args()

    spec = json.loads(Path(args.spec).expanduser().read_text(encoding="utf-8"))
    manifest = json.loads(Path(args.manifest).expanduser().read_text(encoding="utf-8"))
    helper = fc.load_helper(args.helper)
    session = helper.session_id()
    if not session:
        raise SystemExit("helper has no figma sessionId")

    js = AUDIT_JS.replace("__SET_ID__", json.dumps(args.component_set_id))
    result = fc.call_use_figma(helper, args.file_key, session, js, "audit multilingual COMPONENT_SET", "resource:figma-use")

    issues = []
    checks = []

    def add_check(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            issues.append(f"{name}: {detail}")

    if not result.get("ok"):
        report = {"ok": False, "componentSetId": args.component_set_id, "error": result.get("error")}
        Path(args.out).expanduser().write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        raise SystemExit(json.dumps(report, ensure_ascii=False))

    spec_langs = [str(c).upper() for c in spec.get("languages", [])]
    vgp = result.get("variantGroupProperties") or {}
    vals = (vgp.get("语言") or {}).get("values") or []
    add_check("variantProperty", set(vals) == set(spec_langs),
              f"语言 values={vals} expected={spec_langs}")

    variants = result.get("variants") or []
    add_check("variantCount", len(variants) == len(spec_langs),
              f"count={len(variants)} expected={len(spec_langs)}")

    frame = spec.get("frame") or {}
    fw, fh = float(frame["width"]), float(frame["height"])
    by_code = {}
    for v in variants:
        code = (v.get("variantProperties") or {}).get("语言") or str(v.get("name", "")).split("=")[-1]
        by_code[str(code).upper()] = v

    for code in spec_langs:
        v = by_code.get(code)
        if not v:
            add_check(f"variant:{code}", False, "variant not found")
            continue
        problems = []
        if abs(float(v.get("width", 0)) - fw) > 0.05 or abs(float(v.get("height", 0)) - fh) > 0.05:
            problems.append(f"size {v.get('width')}x{v.get('height')} != {fw}x{fh}")
        man_layers = (manifest.get("languages", {}).get(code) or {}).get("layers") or []
        v_children = v.get("children") or []
        man_names = [l["name"] for l in man_layers]
        v_names = [k["name"] for k in v_children]
        if man_names != v_names:
            problems.append(f"layer names/order mismatch: figma={v_names} manifest={man_names}")
        else:
            tol = args.geom_tolerance
            for ml, kl in zip(man_layers, v_children):
                for key in ("x", "y"):
                    if abs(float(kl.get(key, 0)) - float(ml.get(key, 0))) > tol:
                        problems.append(f"{ml['name']}.{key} {kl.get(key)} != {ml.get(key)}")
                for key in ("width", "height"):
                    if abs(float(kl.get(key, 0)) - float(ml.get(key, 0))) > tol:
                        problems.append(f"{ml['name']}.{key} {kl.get(key)} != {ml.get(key)}")
                if ml.get("type") == "text":
                    if kl.get("type") != "TEXT":
                        problems.append(f"{ml['name']} is {kl.get('type')} not TEXT")
                    else:
                        expected = "\n".join(ml.get("lines") or [ml.get("text", "")])
                        if (kl.get("characters") or "") != expected:
                            problems.append(f"{ml['name']} characters mismatch")
                else:
                    if not kl.get("hasImage"):
                        problems.append(f"{ml['name']} has no image fill")
        add_check(f"variant:{code}", len(problems) == 0, "; ".join(problems) if problems else "ok")

    if args.glow_json:
        glow = json.loads(Path(args.glow_json).expanduser().read_text(encoding="utf-8"))
        exp = glow.get("effect") or {}
        skip = {str(s).upper() for s in (glow.get("skipLanguages") or ["CN"])}
        main_name = glow.get("mainLayerName") or "主标题"
        for code in spec_langs:
            if code in skip:
                continue
            v = by_code.get(code)
            if not v:
                add_check(f"glow:{code}", False, "variant not found")
                continue
            main = next((k for k in (v.get("children") or []) if k.get("name") == main_name), None)
            if main is None:
                add_check(f"glow:{code}", False, "layer %s not found" % main_name)
                continue
            problems = _glow_problems(main.get("effects") or [], exp, args.glow_tolerance)
            add_check(f"glow:{code}", len(problems) == 0, "; ".join(problems) if problems else "ok")

    pages = result.get("pages") or []
    if args.snapshot_out:
        sp = Path(args.snapshot_out).expanduser()
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps(pages, ensure_ascii=False, indent=1), encoding="utf-8")

    if args.baseline:
        base = json.loads(Path(args.baseline).expanduser().read_text(encoding="utf-8"))
        allowed = args.allowed_page_id or result.get("pageId")
        if isinstance(base, dict) and "pages" in base:
            base = base["pages"]
        base_map = _pages_map(base)
        cur_map = _pages_map(pages)
        changed_pages = []
        for pid, bp in base_map.items():
            if pid == allowed:
                continue
            cp = cur_map.get(pid)
            if cp is None:
                changed_pages.append(f"page missing: {pid}")
                continue
            b_children = [(c.get("id"), c.get("name"), c.get("type")) for c in bp.get("children", [])]
            c_children = [(c.get("id"), c.get("name"), c.get("type")) for c in cp.get("children", [])]
            if b_children != c_children:
                changed_pages.append(f"{bp.get('name', pid)} changed")
        add_check("crossPageAudit", len(changed_pages) == 0,
                  "; ".join(changed_pages) if changed_pages else f"unchanged pages={len(base_map) - 1}")

    ok = all(c["ok"] for c in checks)
    report = {
        "ok": ok,
        "componentSetId": args.component_set_id,
        "setName": result.get("setName"),
        "pageId": result.get("pageId"),
        "variantGroupProperties": vgp,
        "checks": checks,
        "issues": issues,
    }
    out_path = Path(args.out).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": ok, "issues": issues}, ensure_ascii=False, indent=2))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

