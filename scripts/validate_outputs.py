#!/usr/bin/env python3
"""Validate compose_frames manifest against deliverable-spec: sizes, bounds, aspect,
tight bbox, layer names/order, text line limits, subtitle plate containing text."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

TOL = 0.6


def _within(inner, outer, tol=TOL):
    return (
        inner[0] >= outer[0] - tol
        and inner[1] >= outer[1] - tol
        and inner[0] + inner[2] <= outer[0] + outer[2] + tol
        and inner[1] + inner[3] <= outer[1] + outer[3] + tol
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, help="deliverable-spec.json")
    parser.add_argument("--manifest", required=True, help="manifest.json from compose_frames.py")
    parser.add_argument("--out", help="Write report JSON here")
    parser.add_argument("--aspect-tolerance", type=float, default=0.01,
                        help="Relative aspect mismatch tolerance for image layers")
    parser.add_argument("--allow-missing", action="store_true",
                        help="Do not fail when non-optional spec layers are missing")
    args = parser.parse_args()

    spec = json.loads(Path(args.spec).expanduser().read_text(encoding="utf-8"))
    manifest = json.loads(Path(args.manifest).expanduser().read_text(encoding="utf-8"))
    frame = spec.get("frame") or {}
    frame_w, frame_h = float(frame["width"]), float(frame["height"])
    text_rules = spec.get("textRules") or {}
    raw_max_title_width = spec.get("maxTitleWidth")
    max_title_width = 2400.0 if raw_max_title_width is None else float(raw_max_title_width)
    max_lines = int(text_rules.get("maxLines", 3))
    spec_layers = spec.get("layers") or []
    layer_meta = {}
    for idx, item in enumerate(spec_layers):
        layer_meta[item["name"]] = {
            "z": item.get("z", idx),
            "type": item.get("type", "image"),
            "optional": bool(item.get("optional", False)),
            "tightAlpha": bool(item.get("tightAlpha", False)),
        }

    issues = []
    checks = []

    def add_check(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            issues.append(f"{name}: {detail}")

    spec_langs = [str(c).upper() for c in spec.get("languages", [])]
    man_langs = {str(k).upper(): v for k, v in (manifest.get("languages") or {}).items()}
    missing_langs = [c for c in spec_langs if c not in man_langs]
    add_check("languages", len(missing_langs) == 0, f"missing={missing_langs}")

    mframe = manifest.get("frame") or {}
    add_check(
        "frame_size",
        abs(float(mframe.get("width", 0)) - frame_w) < 0.01
        and abs(float(mframe.get("height", 0)) - frame_h) < 0.01,
        f"manifest frame={mframe} spec={frame}",
    )

    per_lang = {}
    for code in spec_langs:
        if code not in man_langs:
            continue
        entry = man_langs[code]
        layers = entry.get("layers") or []
        names = [l.get("name") for l in layers]
        lang_issues = []

        def flag(msg):
            lang_issues.append(msg)

        # duplicate names
        if len(set(names)) != len(names):
            flag("duplicate layer names: " + str([n for n in names if names.count(n) > 1]))

        # contract names
        unknown = [n for n in names if layer_meta and n not in layer_meta]
        if unknown:
            flag(f"unknown layer names not in spec: {unknown}")

        # required layers
        if layer_meta and not args.allow_missing:
            missing = [
                n for n, m in layer_meta.items()
                if not m["optional"] and n not in names
            ]
            if missing:
                flag(f"missing required layers: {missing}")

        # z-order
        if layer_meta:
            zs = [layer_meta.get(n, {}).get("z") for n in names]
            zs = [z for z in zs if z is not None]
            if zs != sorted(zs):
                flag(f"layer order does not follow spec z: {list(zip(names, zs))}")

        transform = entry.get("transform") or {}
        scale = float(transform.get("scale", 0))
        off_x = float(transform.get("offsetX", 0))
        off_y = float(transform.get("offsetY", 0))
        if scale <= 0:
            flag("transform.scale must be > 0")

        for layer in layers:
            name = layer.get("name")
            x, y = float(layer.get("x", 0)), float(layer.get("y", 0))
            w, h = float(layer.get("width", 0)), float(layer.get("height", 0))
            if w <= 0 or h <= 0:
                flag(f"{name}: empty layer size {w}x{h}")
                continue
            if x < -TOL or y < -TOL or x + w > frame_w + TOL or y + h > frame_h + TOL:
                flag(f"{name}: out of frame ({x},{y},{w},{h}) frame {frame_w}x{frame_h}")
            if name == "主标题" and w > max_title_width + 0.01:
                flag(f"主标题宽度 {w:.1f} 超过上限 {max_title_width:g}px")
            kind = layer.get("type")
            meta = layer_meta.get(name, {})
            if kind == "image":
                crop = layer.get("crop")
                if crop:
                    src_w, src_h = crop[2] - crop[0], crop[3] - crop[1]
                else:
                    size = layer.get("imageSize") or [0, 0]
                    src_w, src_h = size[0], size[1]
                if src_w and src_h:
                    img_aspect = src_w / float(src_h)
                    rect_aspect = w / h
                    rel = abs(rect_aspect - img_aspect) / img_aspect
                    if rel > args.aspect_tolerance:
                        flag(f"{name}: aspect mismatch rect={rect_aspect:.4f} src={img_aspect:.4f} rel={rel:.4f}")
                if meta.get("tightAlpha") and layer.get("fit") != "titleRegion" and crop and scale > 0:
                    bx0, by0, bx1, by1 = crop
                    exp = (off_x + bx0 * scale, off_y + by0 * scale,
                           (bx1 - bx0) * scale, (by1 - by0) * scale)
                    got = (x, y, w, h)
                    diff = max(abs(a - b) for a, b in zip(exp, got))
                    if diff > TOL:
                        flag(f"{name}: tight bbox mismatch got={got} expected={tuple(round(v,2) for v in exp)}")
            elif kind == "text":
                text = (layer.get("text") or "").strip()
                lines = layer.get("lines") or []
                if not text:
                    flag(f"{name}: empty text")
                if layer.get("lineCount") is not None and layer["lineCount"] != len(lines):
                    flag(f"{name}: lineCount != len(lines)")
                if len(lines) > max_lines:
                    flag(f"{name}: {len(lines)} lines > maxLines {max_lines}")
                if len(lines) == 0:
                    flag(f"{name}: no lines")
                if lines:
                    joined = "".join("".join(str(l) for l in lines).split())
                    expected = "".join(text.split())
                    if joined != expected:
                        flag(f"{name}: lines 拼起来和 text 不一致（可能丢字/断行截断）")

        # subtitle plate contains text
        by_name = {l.get("name"): l for l in layers}
        plate = by_name.get("副标题 / 底")
        text_layer = by_name.get("副标题 / 文字")
        if plate and text_layer:
            inner = (text_layer["x"], text_layer["y"], text_layer["width"], text_layer["height"])
            outer = (plate["x"], plate["y"], plate["width"], plate["height"])
            if not _within(inner, outer):
                flag(f"副标题 / 底 does not contain 副标题 / 文字: text={inner} plate={outer}")

        per_lang[code] = {"ok": len(lang_issues) == 0, "issues": lang_issues}
        add_check(f"lang:{code}", len(lang_issues) == 0, "; ".join(lang_issues) if lang_issues else "ok")

    ok = all(c["ok"] for c in checks)
    report = {
        "ok": ok,
        "manifest": str(args.manifest),
        "spec": str(args.spec),
        "languages": per_lang,
        "checks": checks,
        "issues": issues,
    }
    if args.out:
        out_path = Path(args.out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({"ok": ok, "languages": {k: v["ok"] for k, v in per_lang.items()}, "issues": issues},
                     ensure_ascii=False, indent=2))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

