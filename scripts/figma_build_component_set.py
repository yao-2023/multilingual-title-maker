#!/usr/bin/env python3
"""Build the Figma COMPONENT_SET (one variant per language) from a compose manifest.

Steps: snapshot pages -> create 12 frame components with layers -> combineAsVariants ->
rename 语言=XX -> upload images to node ids -> verify. Requires a figma_mcp helper module
with call_tool(name, args) and session_id() (see --helper)."""

from __future__ import annotations

import argparse
import io
import json
import urllib.request
from pathlib import Path

from PIL import Image

import _figma_common as fc


CREATE_JS = """const spec = __SPEC__;
const langs = __LANGS__;
const opts = __OPTS__;
const parentId = __PARENT__;
const parent = await figma.getNodeByIdAsync(parentId);
if (!parent) return { ok: false, error: "parent not found: " + parentId };
const existing = (parent.children || []).find(c => c.type === "COMPONENT_SET" && c.name === spec.componentSet.name);
if (existing) return { ok: false, error: "component set already exists", setId: existing.id };
const variants = [];
const W = spec.frame.width;
const H = spec.frame.height;
for (let i = 0; i < langs.length; i++) {
  const lang = langs[i];
  const frame = figma.createFrame();
  parent.appendChild(frame);
  frame.name = "语言=" + lang.code;
  frame.resize(W, H);
  frame.x = opts.originX + (i % opts.cols) * (W + opts.gapX);
  frame.y = opts.originY + Math.floor(i / opts.cols) * (H + opts.gapY);
  frame.fills = [];
  frame.clipsContent = true;
  const layerIds = {};
  for (const layer of lang.layers) {
    if (layer.type === "image") {
      const rect = figma.createRectangle();
      frame.appendChild(rect);
      rect.name = layer.name;
      rect.resize(layer.width, layer.height);
      rect.x = layer.x;
      rect.y = layer.y;
      rect.fills = [];
      layerIds[layer.name] = rect.id;
    } else if (layer.type === "text") {
      const t = figma.createText();
      frame.appendChild(t);
      t.name = layer.name;
      let fontName = {family: layer.font || "Inter", style: layer.fontStyle || "Regular"};
      const tryLoadFont = async (candidate) => {
        try { await figma.loadFontAsync(candidate); return true; } catch (e) { return false; }
      };
      let loaded = await tryLoadFont(fontName);
      if (!loaded) {
        fontName = {family: fontName.family, style: "Regular"};
        loaded = await tryLoadFont(fontName);
      }
      if (!loaded) {
        fontName = {family: "Inter", style: "Regular"};
        loaded = await tryLoadFont(fontName);
      }
      if (loaded) t.fontName = fontName;
      const lines = (layer.lines && layer.lines.length) ? layer.lines : [layer.text || ""];
      t.characters = lines.join(String.fromCharCode(10));
      t.fontSize = layer.fontSize || 32;
      t.textAutoResize = "NONE";
      if (layer.lineHeight) t.lineHeight = {unit: "PIXELS", value: layer.lineHeight};
      if (layer.align === "center") t.textAlignHorizontal = "CENTER";
      if (layer.letterSpacingPct !== undefined && layer.letterSpacingPct !== null) t.letterSpacing = {unit: "PERCENT", value: layer.letterSpacingPct};
      const hexToRgb = (hex) => {
        let s = String(hex === null || hex === undefined ? "" : hex).trim().replace(/^#/, "");
        if (s.length === 3 || s.length === 4) s = s.slice(0, 3).split("").map(ch => ch + ch).join("");
        else if (s.length === 8) s = s.slice(0, 6);
        if (!/^[0-9a-fA-F]{6}$/.test(s)) s = "000000";
        const n = parseInt(s, 16);
        return {r: ((n >> 16) & 255) / 255, g: ((n >> 8) & 255) / 255, b: (n & 255) / 255};
      };
      if (layer.fill) t.fills = [{type: "SOLID", color: hexToRgb(layer.fill)}];
      if (layer.stroke) {
        t.strokes = [{type: "SOLID", color: hexToRgb(layer.stroke)}];
        t.strokeWeight = layer.strokeWeight || 1;
        t.strokeAlign = "OUTSIDE";
      }
      t.resize(layer.width, layer.height);
      t.x = layer.x;
      t.y = layer.y;
      layerIds[layer.name] = t.id;
    }
  }
  variants.push({code: lang.code, frameId: frame.id, layerIds: layerIds});
}
const comps = [];
for (let i = 0; i < variants.length; i++) {
  const f = await figma.getNodeByIdAsync(variants[i].frameId);
  const c = figma.createComponentFromNode(f);
  comps.push(c);
  variants[i].componentId = c.id;
}
const set = figma.combineAsVariants(comps, parent);
set.name = spec.componentSet.name;
if (spec.componentSet.description) set.description = spec.componentSet.description;
for (let i = 0; i < variants.length; i++) {
  const c = await figma.getNodeByIdAsync(variants[i].componentId);
  if (c) c.name = "语言=" + variants[i].code;
}
return { ok: true, setId: set.id, variantGroupProperties: set.variantGroupProperties,
         variants: variants, children: set.children.map(c => ({ id: c.id, name: c.name })) };
"""

VERIFY_JS = """const setId = __SET_ID__;
const set = await figma.getNodeByIdAsync(setId);
if (!set) return { ok: false, error: "component set not found: " + setId };
return { ok: true, id: set.id, name: set.name, variantGroupProperties: set.variantGroupProperties,
         children: set.children.map(c => ({ id: c.id, name: c.name, type: c.type,
           width: c.width, height: c.height,
           children: (c.children || []).map(k => ({ name: k.name, type: k.type,
             x: k.x, y: k.y, width: k.width, height: k.height,
             hasImage: !!(k.fills && k.fills[0] && k.fills[0].type === "IMAGE") })) })) };
"""


def build_langs(spec, manifest):
    out = []
    for code in [str(c).upper() for c in spec.get("languages", [])]:
        entry = manifest.get("languages", {}).get(code)
        if not entry:
            raise SystemExit(f"manifest missing language: {code}")
        layers = []
        for layer in entry.get("layers", []):
            item = {
                "name": layer["name"],
                "type": layer["type"],
                "x": layer["x"], "y": layer["y"],
                "width": layer["width"], "height": layer["height"],
            }
            if layer["type"] == "image":
                item["file"] = layer["file"]
                item["crop"] = layer.get("crop")
            else:
                item["text"] = layer.get("text", "")
                item["lines"] = layer.get("lines", [])
                item["font"] = layer.get("font", "")
                item["fontSize"] = layer.get("fontSize", 32)
                item["lineHeight"] = layer.get("lineHeight")
                item["align"] = layer.get("align", "left")
                for opt_key in ("fontStyle", "fill", "stroke", "strokeWeight", "letterSpacingPct"):
                    if layer.get(opt_key) is not None:
                        item[opt_key] = layer[opt_key]
            layers.append(item)
        out.append({"code": code, "layers": layers})
    return out


def upload_images(helper, file_key, session, page_id, pairs):
    results = []
    chunk_size = 40
    for start in range(0, len(pairs), chunk_size):
        chunk = pairs[start:start + chunk_size]
        node_ids = [p["nodeId"] for p in chunk]
        args = {
            "fileKey": file_key,
            "count": len(node_ids),
            "nodeIds": node_ids,
            "scaleMode": "FILL",
            "sessionId": session,
        }
        if page_id:
            args["currentPageId"] = page_id
        resp = fc.call_tool_json(helper, "upload_assets", args)
        uploads = resp.get("uploads") or []
        by_target = {u.get("targetNodeId"): u.get("submitUrl") for u in uploads}
        for item in chunk:
            url = by_target.get(item["nodeId"])
            if not url:
                results.append({"nodeId": item["nodeId"], "ok": False, "error": "no upload slot"})
                continue
            img = Image.open(item["file"]).convert("RGBA")
            crop = item.get("crop")
            if crop:
                img = img.crop((int(crop[0]), int(crop[1]), int(crop[2]), int(crop[3])))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            req = urllib.request.Request(url, data=buf.getvalue(), method="POST")
            req.add_header("Content-Type", "image/png")
            try:
                with urllib.request.urlopen(req, timeout=120) as resp2:
                    body = resp2.read().decode("utf-8", "ignore")
                results.append({"nodeId": item["nodeId"], "ok": '"success":true' in body.replace(" ", ""), "body": body[:200]})
            except Exception as exc:
                results.append({"nodeId": item["nodeId"], "ok": False, "error": str(exc)})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, help="deliverable-spec.json")
    parser.add_argument("--manifest", required=True, help="manifest.json from compose_frames.py")
    parser.add_argument("--file-key", help="Figma file key")
    parser.add_argument("--parent-id", help="Figma parent node id (Section or Page) where the component set is created")
    parser.add_argument("--page-id", help="Figma page id (for upload_assets currentPageId)")
    parser.add_argument("--helper", help="Path to figma_mcp helper module (call_tool + session_id)")
    parser.add_argument("--origin-x", type=float, default=0)
    parser.add_argument("--origin-y", type=float, default=0)
    parser.add_argument("--cols", type=int, default=4)
    parser.add_argument("--gap-x", type=float, default=60)
    parser.add_argument("--gap-y", type=float, default=60)
    parser.add_argument("--baseline-out", help="Where to save the page snapshot before creating (for figma_audit)")
    parser.add_argument("--out", required=True, help="Report JSON path")
    parser.add_argument("--dry-run", action="store_true", help="Write JS payloads only; do not touch Figma")
    args = parser.parse_args()

    spec = json.loads(Path(args.spec).expanduser().read_text(encoding="utf-8"))
    manifest = json.loads(Path(args.manifest).expanduser().read_text(encoding="utf-8"))
    langs = build_langs(spec, manifest)
    opts = {"originX": args.origin_x, "originY": args.origin_y, "cols": args.cols,
            "gapX": args.gap_x, "gapY": args.gap_y}

    create_js = (CREATE_JS
                 .replace("__SPEC__", json.dumps(spec, ensure_ascii=False))
                 .replace("__LANGS__", json.dumps(langs, ensure_ascii=False))
                 .replace("__OPTS__", json.dumps(opts))
                 .replace("__PARENT__", json.dumps(args.parent_id or "")))

    out_path = Path(args.out).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.dry_run:
        js_path = out_path.parent / "figma-build-create.js"
        js_path.write_text(create_js, encoding="utf-8")
        report = {"dryRun": True, "js": str(js_path), "languages": [l["code"] for l in langs],
                  "layerCount": sum(len(l["layers"]) for l in langs)}
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    if not (args.file_key and args.parent_id and args.helper):
        raise SystemExit("--file-key, --parent-id and --helper are required unless --dry-run")

    helper = fc.load_helper(args.helper)
    session = helper.session_id()
    if not session:
        raise SystemExit("helper has no figma sessionId")

    baseline = fc.call_use_figma(helper, args.file_key, session, fc.page_inventory_js(),
                                 "read page inventory (baseline)")
    baseline_path = Path(args.baseline_out).expanduser() if args.baseline_out else out_path.with_suffix(".baseline.json")
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    baseline_path.write_text(json.dumps(baseline, ensure_ascii=False, indent=1), encoding="utf-8")

    created = fc.call_use_figma(helper, args.file_key, session, create_js,
                                "create multilingual COMPONENT_SET", "resource:figma-use")
    if not created.get("ok"):
        out_path.write_text(json.dumps({"ok": False, "stage": "create", "detail": created}, ensure_ascii=False, indent=2), encoding="utf-8")
        raise SystemExit(f"create failed: {created}")

    set_id = created.get("setId")
    pairs = []
    for code, variant in zip([l["code"] for l in langs], created.get("variants", [])):
        for layer in next(l["layers"] for l in langs if l["code"] == code):
            if layer["type"] != "image":
                continue
            node_id = (variant.get("layerIds") or {}).get(layer["name"])
            if node_id:
                pairs.append({"nodeId": node_id, "file": layer["file"], "crop": layer.get("crop"),
                              "code": code, "layer": layer["name"]})

    uploads = upload_images(helper, args.file_key, session, args.page_id, pairs)
    ok_uploads = sum(1 for u in uploads if u.get("ok"))

    verify_js = VERIFY_JS.replace("__SET_ID__", json.dumps(set_id))
    verified = fc.call_use_figma(helper, args.file_key, session, verify_js,
                                 "verify multilingual COMPONENT_SET", "resource:figma-use")

    report = {
        "ok": bool(created.get("ok")) and bool(verified.get("ok")),
        "setId": set_id,
        "baseline": str(baseline_path),
        "variantGroupProperties": verified.get("variantGroupProperties"),
        "variantCount": len(verified.get("children") or []),
        "uploadCount": len(pairs),
        "uploadOk": ok_uploads,
        "uploadFailures": [u for u in uploads if not u.get("ok")],
        "variants": verified.get("children"),
    }
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "setId": set_id, "variantCount": report["variantCount"],
                      "uploadOk": ok_uploads, "uploadTotal": len(pairs)}, ensure_ascii=False))
    if not report["ok"] or ok_uploads != len(pairs):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

