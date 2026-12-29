#!/usr/bin/env python3
"""Extract title layers from the complete PSD canvas (vector shapes with effects, group masks, composites).

Writes full-canvas PNGs (asset canvas from deliverable-spec.json) plus tight crops and layers.json.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

try:
    from psd_tools import PSDImage
    from psd_tools.composite.vector import draw_stroke, draw_vector_mask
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
    for keyset in ((b"Rd  ", b"Grn ", b"Bl  "), ("Rd  ", b"Grn ", b"Bl  ")):
        try:
            if all(k in inner for k in keyset):
                return [int(round(float(inner[k]))) for k in keyset]
        except Exception:
            continue
    return None


def _vstk(layer):
    if Tag is None:
        return None
    try:
        vstk = layer.tagged_blocks.get_data(Tag.VECTOR_STROKE_DATA)
    except Exception:
        return None
    if not vstk:
        return None

    def g(key, default=None):
        try:
            return _val(vstk.get(key, default))
        except Exception:
            return default

    return {
        "enabled": bool(g(b"strokeEnabled", False)),
        "fillEnabled": bool(g(b"fillEnabled", False)),
        "width": float(g(b"strokeStyleLineWidth", 1.0) or 0.0),
        "opacity": float(g(b"strokeStyleOpacity", 100.0) or 0.0),
        "alignment": g(b"strokeStyleLineAlignment", ""),
        "color": _rgb_from_desc(vstk.get(b"strokeStyleContent")),
        "fillColor": None,
    }


def _vscg_color(layer):
    if Tag is None:
        return None
    try:
        vscg = layer.tagged_blocks.get_data(Tag.VECTOR_STROKE_CONTENT_DATA)
    except Exception:
        return None
    return _rgb_from_desc(vscg)


def _stroke_effects(layer):
    out = []
    try:
        effects = layer.effects
        items = list(effects.items) if effects is not None else []
    except Exception:
        items = []
    for item in items:
        if type(item).__name__.lower() != "stroke":
            continue
        if not getattr(item, "enabled", True):
            continue
        pos = _val(getattr(item, "position", ""))
        out.append(
            {
                "size": float(getattr(item, "size", 0.0) or 0.0),
                "position": POSITION_MAP.get(pos, pos),
                "color": _rgb_from_desc(getattr(item, "color", None)),
                "opacity": float(getattr(item, "opacity", 100.0) or 0.0),
            }
        )
    return out


def _group_mask_crop(group, canvas, psd_size):
    """Return a float32 mask (canvas H x W, 0..1) for a group's layer mask, or None."""
    try:
        has_mask = group.has_mask()
    except Exception:
        has_mask = False
    if not has_mask:
        return None
    mask = group.mask
    try:
        img = mask.topil()
    except Exception:
        return None
    if img is None:
        return None
    bbox = mask.bbox
    arr = np.asarray(img.convert("L"), dtype=np.float32) / 255.0
    full_w, full_h = psd_size
    full = np.ones((full_h, full_w), dtype=np.float32)
    mx0 = max(0, bbox[0])
    my0 = max(0, bbox[1])
    mx1 = min(full_w, bbox[2])
    my1 = min(full_h, bbox[3])
    if mx1 <= mx0 or my1 <= my0:
        return None
    full[my0:my1, mx0:mx1] = arr[my0 - bbox[1]:my1 - bbox[1], mx0 - bbox[0]:mx1 - bbox[0]]
    return full[
        canvas["anchor"][1]:canvas["anchor"][1] + canvas["height"],
        canvas["anchor"][0]:canvas["anchor"][0] + canvas["width"],
    ].copy()


def _crop_full_mask(mask, canvas):
    y0 = canvas["anchor"][1]
    x0 = canvas["anchor"][0]
    return np.ascontiguousarray(mask[y0:y0 + canvas["height"], x0:x0 + canvas["width"]], dtype=np.float32)


def _upsample_mask(fill):
    from PIL import Image as _Image

    scale = 4
    big = _Image.fromarray((np.clip(fill, 0.0, 1.0) * 255).astype(np.uint8)).resize(
        (fill.shape[1] * scale, fill.shape[0] * scale), _Image.BILINEAR
    )
    return np.asarray(big, dtype=np.float32) / 255.0, scale


def dilate_mask(fill, radius_px):
    """Antialiased outward dilation of a float mask by radius_px (returns same shape)."""
    if radius_px <= 0:
        return np.zeros_like(fill)
    big, scale = _upsample_mask(fill)
    inside = big >= 0.5
    dist = ndimage.distance_transform_edt(~inside)
    radius = radius_px * scale
    cov_big = np.clip(radius - dist + 0.5, 0.0, 1.0)
    return cov_big.reshape(fill.shape[0], scale, fill.shape[1], scale).mean(axis=(1, 3))


class CanvasBuffer:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.rgb = np.zeros((height, width, 3), dtype=np.float32)
        self.alpha = np.zeros((height, width), dtype=np.float32)

    def over(self, alpha, color, opacity=1.0):
        a = np.clip(alpha * (opacity if opacity is not None else 1.0), 0.0, 1.0)
        c = np.asarray(color, dtype=np.float32) / 255.0
        da = self.alpha
        oa = a + da * (1.0 - a)
        w0 = a[:, :, None]
        w1 = (da * (1.0 - a))[:, :, None]
        blended = c[None, None, :] * w0 + self.rgb * w1
        nz = oa > 1e-6
        self.rgb = np.where(nz[:, :, None], blended / np.maximum(oa[:, :, None], 1e-6), 0.0)
        self.alpha = oa

    def multiply_alpha(self, mask):
        self.alpha = self.alpha * mask

    def to_image(self):
        out = np.zeros((self.height, self.width, 4), dtype=np.uint8)
        out[:, :, :3] = np.clip(self.rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
        out[:, :, 3] = np.clip(self.alpha * 255.0 + 0.5, 0, 255).astype(np.uint8)
        return Image.fromarray(out)


def _scale_canvas_from_spec(spec, plan):
    if plan.get("canvas"):
        return plan["canvas"]
    if spec is None:
        raise SystemExit("No canvas: provide --spec (deliverable-spec.json) or plan.canvas")
    ac = spec.get("assetCanvas")
    if not ac:
        raise SystemExit("deliverable-spec.json has no assetCanvas")
    return ac


def _resolve_nodes(psd, expr):
    """Resolve a slash path (optionally with * wildcard) to a list of layers."""
    parts = [p for p in str(expr).split("/") if p != ""]
    if any("*" in p or "?" in p or "[" in p for p in parts):
        matches = []
        for layer, path in _iter_layers(psd):
            if fnmatch.fnmatchcase(path, str(expr)):
                matches.append(layer)
        if not matches:
            raise SystemExit(f"No PSD layer matches pattern: {expr}")
        return matches
    current = [psd]
    for part in parts:
        nxt = []
        for node in current:
            for child in node:
                if (child.name or "") == part:
                    nxt.append(child)
        current = nxt
        if not current:
            raise SystemExit(f"PSD layer path not found: {expr}")
    return current


def _iter_layers(psd, parent_path=""):
    for layer in psd:
        path = layer.name if not parent_path else parent_path + "/" + layer.name
        yield layer, path
        if getattr(layer, "is_group", lambda: False)():
            yield from _iter_layers(layer, path)


def _flatten_shapes(layers):
    out = []
    for layer in layers:
        if getattr(layer, "is_group", lambda: False)():
            out.extend(_flatten_shapes(list(layer)))
        else:
            out.append(layer)
    return out


def _vector_shape_meta(layer):
    vstk = _vstk(layer)
    fill_color = _vscg_color(layer)
    if vstk:
        if vstk.get("fillColor") is None:
            vstk["fillColor"] = fill_color
    return vstk, fill_color


def _composite_shape(buf, layer, canvas, entry):
    vstk, fill_color = _vector_shape_meta(layer)
    effects = _stroke_effects(layer)
    fill_enabled = True
    if vstk is not None:
        fill_enabled = bool(vstk.get("fillEnabled", True)) or bool(vstk.get("enabled"))
        if not vstk.get("fillEnabled") and vstk.get("enabled"):
            fill_enabled = False
    stroke_enabled = bool(vstk and vstk.get("enabled"))

    fill_mask = None
    if fill_enabled or effects:
        fill_mask = _crop_full_mask(draw_vector_mask(layer)[:, :, 0], canvas)

    # 1) layer effect strokes (e.g. Stroke size 2.0 outside)
    for eff in effects:
        size = float(eff.get("size") or 0.0)
        if size <= 0 or fill_mask is None:
            continue
        stroke_mask = dilate_mask(fill_mask, size)
        color = eff.get("color") or [255, 255, 255]
        buf.over(stroke_mask, color, eff.get("opacity", 100.0) / 100.0)
        entry.setdefault("strokeEffects", []).append(eff)

    # 2) vector stroke (vstk)
    if stroke_enabled:
        width = float(vstk.get("width") or 0.0)
        color = vstk.get("color") or [255, 255, 255]
        opacity = float(vstk.get("opacity") or 100.0) / 100.0
        alignment = str(vstk.get("alignment") or "")
        if fill_enabled and fill_mask is not None and alignment.endswith("Outside"):
            buf.over(dilate_mask(fill_mask, width), color, opacity)
        elif not fill_enabled:
            stroke_mask = _crop_full_mask(draw_stroke(layer)[:, :, 0], canvas)
            buf.over(stroke_mask, color, opacity)
        elif fill_mask is not None:
            # center/inside stroke on a filled shape: draw vector stroke mask
            stroke_mask = _crop_full_mask(draw_stroke(layer)[:, :, 0], canvas)
            buf.over(stroke_mask, color, opacity)
        entry.setdefault("vectorStrokes", []).append(
            {"width": width, "alignment": alignment, "color": vstk.get("color")}
        )

    # 3) fill
    if fill_enabled and fill_mask is not None:
        color = fill_color or (vstk or {}).get("fillColor") or [255, 255, 255]
        buf.over(fill_mask, color, 1.0)


def _extract_vector_group(buf, group, canvas, entry):
    for child in _flatten_shapes(list(group)):
        _composite_shape(buf, child, canvas, entry)
    gm = _group_mask_crop(group, canvas, (group._psd.width, group._psd.height))
    if gm is not None:
        buf.multiply_alpha(gm)
        entry["groupMask"] = True


def _extract_vector_shapes(buf, layers, canvas, entry):
    for layer in _flatten_shapes(layers):
        _composite_shape(buf, layer, canvas, entry)


def _extract_composite(buf, layer, canvas, entry):
    img = layer.composite()
    if img is None:
        raise SystemExit(f"composite() failed for layer: {layer.name}")
    img = img.convert("RGBA")
    bbox = layer.bbox
    arr = np.asarray(img, dtype=np.float32) / 255.0
    x = bbox[0] - canvas["anchor"][0]
    y = bbox[1] - canvas["anchor"][1]
    h, w = arr.shape[:2]
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(buf.width, x + w)
    y1 = min(buf.height, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    sub_rgb = arr[y0 - y:y1 - y, x0 - x:x1 - x, :3]
    sub_a = arr[y0 - y:y1 - y, x0 - x:x1 - x, 3]
    dst_rgb = buf.rgb[y0:y1, x0:x1]
    dst_a = buf.alpha[y0:y1, x0:x1]
    oa = sub_a + dst_a * (1.0 - sub_a)
    blended = sub_rgb * sub_a[:, :, None] + dst_rgb * (dst_a * (1.0 - sub_a))[:, :, None]
    nz = oa > 1e-6
    buf.rgb[y0:y1, x0:x1] = np.where(nz[:, :, None], blended / np.maximum(oa[:, :, None], 1e-6), 0.0)
    buf.alpha[y0:y1, x0:x1] = oa
    entry["source_kind"] = "psd_composite"


def _alpha_bbox(alpha):
    ys, xs = np.where(alpha > 0)
    if len(ys) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def _safe_id(name):
    out = []
    for ch in str(name):
        if ch.isalnum() or ch in "_-":
            out.append(ch)
        else:
            out.append("-")
    slug = "".join(out).strip("-")
    return slug or "layer"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--psd", required=True, help="Source PSD path")
    parser.add_argument("--plan", required=True, help="Extraction plan JSON")
    parser.add_argument("--spec", help="deliverable-spec.json (for assetCanvas)")
    parser.add_argument("--out", required=True, help="Output directory (task raw dir)")
    parser.add_argument("--no-tight", action="store_true", help="Skip writing tight crops")
    args = parser.parse_args()

    if PSDImage is None:
        raise SystemExit(f"psd-tools is required: {IMPORT_ERROR}")
    psd_path = Path(args.psd).expanduser()
    if not psd_path.is_file():
        raise SystemExit(f"PSD not found: {psd_path}")
    plan = json.loads(Path(args.plan).expanduser().read_text(encoding="utf-8"))
    spec = None
    if args.spec:
        spec = json.loads(Path(args.spec).expanduser().read_text(encoding="utf-8"))
    canvas = _scale_canvas_from_spec(spec, plan)
    canvas = {
        "width": int(canvas["width"]),
        "height": int(canvas["height"]),
        "anchor": [int(canvas["anchor"][0]), int(canvas["anchor"][1])],
    }

    psd = PSDImage.open(psd_path)
    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    report = {"canvas": canvas, "psd": str(psd_path), "entries": []}
    for entry_spec in plan.get("entries", []):
        name = entry_spec.get("name")
        kind = entry_spec.get("kind", "vector_shapes")
        if not name:
            raise SystemExit("plan entry is missing name")
        slug = entry_spec.get("id") or _safe_id(name)
        buf = CanvasBuffer(canvas["width"], canvas["height"])
        entry = {"name": name, "id": slug, "kind": kind, "source_kind": "vector_reconstructed"}

        if kind == "vector_group":
            nodes = _resolve_nodes(psd, entry_spec["path"])
            if len(nodes) != 1:
                raise SystemExit(f"{name}: path must match exactly one node: {entry_spec['path']}")
            _extract_vector_group(buf, nodes[0], canvas, entry)
            entry["sourceNodes"] = [entry_spec["path"]]
        elif kind == "vector_shapes":
            exprs = entry_spec.get("paths") or ([entry_spec["path"]] if entry_spec.get("path") else [])
            if not exprs:
                raise SystemExit(f"{name}: vector_shapes needs paths")
            nodes = []
            for expr in exprs:
                nodes.extend(_resolve_nodes(psd, expr))
            _extract_vector_shapes(buf, nodes, canvas, entry)
            entry["sourceNodes"] = list(exprs)
        elif kind == "composite":
            nodes = _resolve_nodes(psd, entry_spec["path"])
            if len(nodes) != 1:
                raise SystemExit(f"{name}: composite path must match exactly one node")
            _extract_composite(buf, nodes[0], canvas, entry)
            entry["sourceNodes"] = [entry_spec["path"]]
        else:
            raise SystemExit(f"{name}: unknown kind {kind!r}")

        img = buf.to_image()
        full_name = slug + "-full.png"
        img.save(out_dir / full_name)
        entry["file"] = full_name
        entry["canvas"] = [canvas["width"], canvas["height"]]
        entry["alpha_sum"] = int(round(float(buf.alpha.sum())))
        bbox = _alpha_bbox(buf.alpha)
        entry["alpha_bbox"] = bbox
        if bbox:
            tight = img.crop((bbox[0], bbox[1], bbox[2], bbox[3]))
            tight_name = slug + "-tight.png"
            tight.save(out_dir / tight_name)
            entry["tightFile"] = tight_name
            entry["tight_bbox"] = bbox
            entry["offset"] = [bbox[0], bbox[1]]
            entry["size"] = [bbox[2] - bbox[0], bbox[3] - bbox[1]]
        else:
            entry["tightFile"] = None
            entry["tight_bbox"] = None
            entry["offset"] = None
            entry["size"] = None
        report["entries"].append(entry)
        print(f"{name}: {full_name} alpha_sum={entry['alpha_sum']} bbox={bbox}")

    (out_dir / "layers.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {out_dir / 'layers.json'}")


if __name__ == "__main__":
    main()

