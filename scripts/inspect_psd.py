#!/usr/bin/env python3
"""Inspect a PSD and write a JSON layer tree: bbox, visibility, effects, vector strokes, masks, text."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from psd_tools import PSDImage
    from psd_tools.constants import Tag
except Exception as exc:  # pragma: no cover
    PSDImage = None
    Tag = None
    IMPORT_ERROR = exc


POSITION_MAP = {
    "OutF": "outside",
    "InsF": "inside",
    "CtrF": "center",
}


def _val(value):
    if hasattr(value, "value"):
        try:
            value = value.value
        except Exception:
            pass
    if hasattr(value, "enum"):
        enum = value.enum
        return enum.decode("utf-8", "ignore") if isinstance(enum, bytes) else str(enum)
    if isinstance(value, bytes):
        return value.decode("utf-8", "ignore")
    return value


def _rgb_from_desc(desc):
    if desc is None:
        return None
    inner = desc
    try:
        clr = desc.get(b"Clr ")
        if clr is None:
            clr = desc.get("Clr ")
        if clr is not None:
            inner = clr
    except Exception:
        pass
    for keyset in ((b"Rd  ", b"Grn ", b"Bl  "), ("Rd  ", "Grn ", "Bl  ")):
        try:
            if all(k in inner for k in keyset):
                return [int(round(float(inner[k]))) for k in keyset]
        except Exception:
            continue
    return None


def _blend(layer):
    bm = getattr(layer, "blend_mode", None)
    if bm is None:
        return None
    return str(getattr(bm, "name", bm)).lower()


def _mask(layer):
    try:
        if not layer.has_mask():
            return None
        mask = layer.mask
        return {
            "bbox": list(mask.bbox) if mask.bbox else None,
            "disabled": bool(getattr(mask, "disabled", False)),
        }
    except Exception:
        return None


def _effects(layer):
    out = []
    try:
        effects = layer.effects
        items = list(effects.items) if effects is not None else []
    except Exception:
        items = []
    for item in items:
        kind = type(item).__name__.lower()
        entry = {"kind": kind, "enabled": bool(getattr(item, "enabled", True))}
        if kind == "stroke":
            pos = _val(getattr(item, "position", ""))
            entry["size"] = float(getattr(item, "size", 0.0) or 0.0)
            entry["position"] = POSITION_MAP.get(pos, pos)
            entry["color"] = _rgb_from_desc(getattr(item, "color", None))
            entry["opacity"] = float(getattr(item, "opacity", 100.0) or 0.0)
        out.append(entry)
    return out


def _vector_stroke(layer):
    if Tag is None:
        return None
    try:
        vstk = layer.tagged_blocks.get_data(Tag.VECTOR_STROKE_DATA)
    except Exception:
        vstk = None
    if not vstk:
        return None

    def g(key, default=None):
        try:
            return _val(vstk.get(key, default))
        except Exception:
            return default

    info = {
        "enabled": bool(g(b"strokeEnabled", False)),
        "fillEnabled": bool(g(b"fillEnabled", False)),
        "width": float(g(b"strokeStyleLineWidth", 1.0) or 0.0),
        "opacity": float(g(b"strokeStyleOpacity", 100.0) or 0.0),
        "alignment": g(b"strokeStyleLineAlignment", None),
        "color": _rgb_from_desc(vstk.get(b"strokeStyleContent")),
    }
    try:
        vscg = layer.tagged_blocks.get_data(Tag.VECTOR_STROKE_CONTENT_DATA)
        info["fillColor"] = _rgb_from_desc(vscg)
    except Exception:
        info["fillColor"] = None
    return info


def _vector_mask(layer, width, height):
    vm = getattr(layer, "vector_mask", None)
    if vm is None:
        return None
    bbox = getattr(vm, "bbox", None)
    if not bbox:
        return None
    try:
        px = [
            int(round(float(bbox[0]) * width)),
            int(round(float(bbox[1]) * height)),
            int(round(float(bbox[2]) * width)),
            int(round(float(bbox[3]) * height)),
        ]
    except Exception:
        return None
    return {
        "bbox": px,
        "pathCount": len(getattr(vm, "paths", []) or []),
        "zeroHeight": (px[3] - px[1]) < 1,
        "disabled": bool(getattr(vm, "disabled", False)),
    }


def _text(layer):
    try:
        text = layer.text
    except Exception:
        text = None
    fonts = []
    try:
        font_set = layer.resource_dict.get("FontSet")
        for item in font_set or []:
            name = item.get("Name")
            if name:
                fonts.append(str(name))
    except Exception:
        pass
    out = {"text": text}
    if fonts:
        out["fonts"] = fonts
    return out


def describe_layer(layer, parent_path, width, height):
    name = getattr(layer, "name", "") or "<unnamed>"
    path = parent_path + (name,)
    bbox = getattr(layer, "bbox", None)
    node = {
        "path": "/".join(path),
        "name": name,
        "kind": getattr(layer, "kind", None),
        "bbox": list(bbox) if bbox else None,
        "visible": bool(getattr(layer, "visible", True)),
        "opacity": int(getattr(layer, "opacity", 255) or 0),
        "blend": _blend(layer),
    }
    mask = _mask(layer)
    if mask:
        node["mask"] = mask
    effects = _effects(layer)
    if effects:
        node["effects"] = effects
    vector_stroke = _vector_stroke(layer)
    if vector_stroke:
        node["vectorStroke"] = vector_stroke
    vector_mask = _vector_mask(layer, width, height)
    if vector_mask:
        node["vectorMask"] = vector_mask
    if getattr(layer, "kind", "") == "type":
        node["text"] = _text(layer)
    if getattr(layer, "is_group", lambda: False)():
        node["children"] = [
            describe_layer(child, path, width, height) for child in layer
        ]
    return node


def iter_nodes(layers):
    for node in layers:
        yield node
        yield from iter_nodes(node.get("children", []))


def build_tree(layers):
    return layers


def summarize(layers):
    kinds = {}
    effects = 0
    vector_strokes = 0
    zero_height = 0
    types = 0
    total = 0
    for node in iter_nodes(layers):
        total += 1
        kind = node.get("kind") or "unknown"
        kinds[kind] = kinds.get(kind, 0) + 1
        effects += len(node.get("effects", []))
        if node.get("vectorStroke"):
            vector_strokes += 1
        if (node.get("vectorMask") or {}).get("zeroHeight"):
            zero_height += 1
        if node.get("kind") == "type":
            types += 1
    return {
        "layerCount": total,
        "kindCounts": kinds,
        "effectCount": effects,
        "vectorStrokeCount": vector_strokes,
        "zeroHeightVectorCount": zero_height,
        "typeCount": types,
    }


def print_tree(layers, max_depth):
    def walk(nodes, depth):
        for node in nodes:
            if depth > max_depth:
                continue
            desc = "  " * depth + f"{node.get('path')} [{node.get('kind')}] bbox={node.get('bbox')}"
            if node.get("visible") is False:
                desc += " hidden"
            if node.get("effects"):
                desc += " effects=" + ",".join(e.get("kind", "?") for e in node["effects"])
            if node.get("vectorStroke"):
                desc += " vstroke"
            if (node.get("vectorMask") or {}).get("zeroHeight"):
                desc += " zeroHeight"
            print(desc)
            walk(node.get("children", []), depth + 1)

    walk(layers, 0)


def build_info(psd_path):
    """Inspect the PSD and return the info dict (raises on failure)."""
    psd = PSDImage.open(psd_path)
    layers = [describe_layer(layer, (), psd.width, psd.height) for layer in psd]
    summary = summarize(layers)
    return {
        "psd": str(psd_path),
        "width": psd.width,
        "height": psd.height,
        "depth": getattr(psd, "depth", None),
        "colorMode": str(getattr(psd, "color_mode", "")),
        "summary": summary,
        "layers": layers,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--psd", required=True, help="Path to the source PSD")
    parser.add_argument("--out", default="psd.json", help="Where to write the JSON tree")
    parser.add_argument("--print-tree", action="store_true", help="Print the layer tree")
    parser.add_argument("--max-depth", type=int, default=3, help="Depth for --print-tree")
    parser.add_argument("--find", help="Print nodes whose path contains this text")
    args = parser.parse_args()

    if PSDImage is None:
        raise SystemExit(f"psd-tools is required: {IMPORT_ERROR}")
    psd_path = Path(args.psd).expanduser()
    if not psd_path.is_file():
        raise SystemExit(f"PSD not found: {psd_path}")

    info = build_info(psd_path)
    layers = info["layers"]
    summary = info["summary"]
    out_path = Path(args.out).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"PSD: {psd_path}")
    print(f"Canvas: {info['width']}x{info['height']}  colorMode={info.get('colorMode')}")
    print("Summary: " + json.dumps(summary, ensure_ascii=False))
    print(f"Info written: {out_path} ({out_path.stat().st_size} bytes)")

    if args.print_tree:
        print("Layer tree:")
        print_tree(layers, args.max_depth)

    if args.find:
        needle = args.find.lower()
        print(f"Matches for {args.find!r}:")
        count = 0
        for node in iter_nodes(layers):
            if needle in (node.get("path") or "").lower():
                print("  " + node["path"] + f" [{node.get('kind')}] bbox={node.get('bbox')}")
                count += 1
        if count == 0:
            print("  (none)")


if __name__ == "__main__":
    main()

