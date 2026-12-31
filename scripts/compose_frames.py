#!/usr/bin/env python3
"""Compose 12-language frames locally: per-language transform, tight-bbox layer rects,
subtitle/text wrapping (max 3 lines), manifest.json and preview PNGs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _r2(v):
    return round(float(v) + 0.0, 2)


def _alpha_bbox(img):
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)[:, :, 3]
    mask = arr > 32
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def _estimate_width(text, font_size):
    """Rough text width estimation when no font file is available."""
    import unicodedata

    width = 0.0
    for ch in text:
        if ch == " ":
            width += 0.28 * font_size
            continue
        ew = unicodedata.east_asian_width(ch)
        if ew in ("W", "F"):
            width += 1.0 * font_size
        elif ch.isupper():
            width += 0.62 * font_size
        elif ch.isdigit():
            width += 0.55 * font_size
        elif ch in ".,:;'!|":
            width += 0.28 * font_size
        else:
            width += 0.52 * font_size
    return width


def _measure(text, font_size, font=None):
    if font is not None:
        return float(font.getlength(text))
    return _estimate_width(text, font_size)


def _split_candidates(text):
    """Return (language-agnostic) split positions: prefer spaces; allow any char for CJK/Thai."""
    spaces = [i for i, ch in enumerate(text) if ch == " "]
    if spaces:
        return [(i + 1) for i in spaces]
    return [i for i in range(1, len(text))]


def _wrap_single(text, font_size, max_width, font):
    if _measure(text, font_size, font) <= max_width:
        return [text]
    words = text.split(" ")
    lines = []
    if len(words) > 1:
        cur = ""
        for w in words:
            cand = w if not cur else cur + " " + w
            if not cur or _measure(cand, font_size, font) <= max_width:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    else:
        # CJK / Thai: break at character boundaries greedily
        cur = ""
        for ch in text:
            cand = cur + ch
            if cur and _measure(cand, font_size, font) > max_width:
                lines.append(cur)
                cur = ch
            else:
                cur = cand
        if cur:
            lines.append(cur)
    return lines


def wrap_text(text, font_size, max_width, max_lines=3, font=None):
    """Greedy wrap: 1 line if it fits, else 2 lines, else up to max_lines (3).
    Explicit newlines from the translation are preserved as hard breaks."""
    text = text.strip()
    if not text:
        return [""]
    explicit = [seg.strip() for seg in text.splitlines() if seg.strip()]
    if len(explicit) > 1:
        lines = []
        for seg in explicit:
            lines.extend(_wrap_single(seg, font_size, max_width, font))
        if len(lines) <= max_lines:
            return lines
        # merge overflow lines into the last allowed line (never drop copy)
        head = lines[:max_lines - 1]
        tail = " ".join(lines[max_lines - 1:]).strip().replace("  ", " ")
        return head + [tail]
    lines = _wrap_single(text, font_size, max_width, font)
    if len(lines) <= max_lines:
        return lines
    # merge overflow lines into the last allowed line
    head = lines[:max_lines - 1]
    tail = " ".join(lines[max_lines - 1:]).strip()
    tail = tail.replace("  ", " ")
    return head + [tail]


def _load_font(font_path, size):
    if font_path:
        try:
            return ImageFont.truetype(str(font_path), max(1, int(round(size))))
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=max(1, int(round(size))))
    except Exception:
        return ImageFont.load_default()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, help="deliverable-spec.json")
    parser.add_argument("--compose", required=True, help="compose.json with per-language layers")
    parser.add_argument("--out", required=True, help="Output directory (previews + manifest.json)")
    parser.add_argument("--preview-bg", default="#202020", help="Preview background color")
    parser.add_argument("--preview-scale", type=float, default=1.0)
    parser.add_argument("--font", action="append", default=[], help="CODE=/path/font.ttf for text previews")
    parser.add_argument("--no-preview", action="store_true", help="Skip preview PNG rendering")
    parser.add_argument("--contact-sheet", action="store_true", help="Write contact-sheet.png")
    args = parser.parse_args()

    spec = json.loads(Path(args.spec).expanduser().read_text(encoding="utf-8"))
    compose = json.loads(Path(args.compose).expanduser().read_text(encoding="utf-8"))
    frame = spec.get("frame") or {}
    frame_w, frame_h = int(frame["width"]), int(frame["height"])
    title_region = spec.get("titleRegion") or {}
    asset_canvas = spec.get("assetCanvas") or {}
    text_rules = spec.get("textRules") or {}
    max_lines_default = int(text_rules.get("maxLines", 3))
    fonts_by_code = {}
    for item in args.font:
        if "=" in item:
            code, path = item.split("=", 1)
            fonts_by_code[code.strip().upper()] = path.strip()

    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    def bg_rgb():
        s = str(args.preview_bg).lstrip("#")
        if len(s) == 3:
            s = "".join(c * 2 for c in s)
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))

    languages = compose.get("languages")
    if not isinstance(languages, dict) or not languages:
        raise SystemExit("compose.json must contain a non-empty languages object")

    manifest = {"spec": str(args.spec), "frame": {"width": frame_w, "height": frame_h}, "languages": {}}
    previews = []

    for code, conf in languages.items():
        code = str(code).upper()
        transform = conf.get("transform")
        if transform:
            scale = float(transform["scale"])
            offset_x = float(transform.get("offsetX", 0))
            offset_y = float(transform.get("offsetY", 0))
        else:
            scale = float(title_region["width"]) / float(asset_canvas["width"])
            offset_x = float(title_region["x"])
            offset_y = float(title_region["y"])

        layers_out = []
        for layer in conf.get("layers", []):
            name = layer.get("name")
            kind = layer.get("type", "image")
            if not name:
                raise SystemExit(f"{code}: layer missing name")
            if kind == "image":
                path = Path(layer["file"]).expanduser()
                if not path.is_file():
                    raise SystemExit(f"{code}/{name}: file not found: {path}")
                img = Image.open(path).convert("RGBA")
                alpha_bbox = _alpha_bbox(img)
                if layer.get("fit") == "titleRegion":
                    x, y = float(title_region["x"]), float(title_region["y"])
                    w, h = float(title_region["width"]), float(title_region["height"])
                    crop = None
                else:
                    crop = alpha_bbox
                    if crop is None:
                        raise SystemExit(f"{code}/{name}: empty image (no alpha)")
                    lt = layer.get("transform") or {}
                    lscale = float(lt.get("scale", scale))
                    loffx = float(lt.get("offsetX", offset_x))
                    loffy = float(lt.get("offsetY", offset_y))
                    x = loffx + crop[0] * lscale
                    y = loffy + crop[1] * lscale
                    w = (crop[2] - crop[0]) * lscale
                    h = (crop[3] - crop[1]) * lscale
                entry = {
                    "name": name,
                    "type": "image",
                    "file": str(path),
                    "fit": layer.get("fit"),
                    "x": _r2(x), "y": _r2(y), "width": _r2(w), "height": _r2(h),
                    "imageSize": [img.width, img.height],
                    "alphaBBox": alpha_bbox,
                    "crop": crop,
                }
                if crop is not None:
                    entry["cropSize"] = [crop[2] - crop[0], crop[3] - crop[1]]
                layers_out.append(entry)
            elif kind == "text":
                text = str(layer.get("text", "")).strip()
                font_size = float(layer.get("fontSize") or 32)
                max_width = float(layer.get("maxWidth") or frame_w)
                box_width = layer.get("boxWidth")
                if box_width:
                    box_width = float(box_width)
                    if box_width > 0:
                        # 文本框比 maxWidth 窄时，按更窄的文本框折行
                        max_width = min(max_width, box_width)
                max_lines = int(layer.get("maxLines") or max_lines_default)
                font_path = layer.get("fontPath") or fonts_by_code.get(code)
                measure_font = _load_font(font_path, font_size) if font_path else None
                lines = wrap_text(text, font_size, max_width, max_lines, measure_font)
                width = max(_measure(line, font_size, measure_font) for line in lines) if lines else 0
                if box_width:
                    width = float(box_width)
                line_height = float(layer.get("lineHeight") or font_size * 1.2)
                height = line_height * len(lines)
                x = float(layer.get("x", (frame_w - width) / 2.0))
                y = float(layer.get("y", 0))
                text_entry = {
                    "name": name,
                    "type": "text",
                    "text": text,
                    "lines": lines,
                    "lineCount": len(lines),
                    "font": layer.get("font") or (text_rules.get("fonts") or {}).get(code, ""),
                    "fontSize": _r2(font_size),
                    "lineHeight": _r2(line_height),
                    "align": layer.get("align", "left"),
                    "x": _r2(x), "y": _r2(y),
                    "width": _r2(width), "height": _r2(height),
                }
                for opt_key in ("fontStyle", "fill", "stroke", "strokeWeight", "letterSpacingPct"):
                    if layer.get(opt_key) is not None:
                        text_entry[opt_key] = layer[opt_key]
                layers_out.append(text_entry)
            else:
                raise SystemExit(f"{code}/{name}: unknown layer type {kind!r}")

        manifest["languages"][code] = {
            "transform": {"scale": round(scale, 5), "offsetX": _r2(offset_x), "offsetY": _r2(offset_y)},
            "layers": layers_out,
        }

        if not args.no_preview:
            ps = args.preview_scale
            canvas = Image.new("RGBA", (max(1, int(round(frame_w * ps))), max(1, int(round(frame_h * ps)))), bg_rgb() + (255,))
            for layer in layers_out:
                if layer["type"] == "image":
                    img = Image.open(layer["file"]).convert("RGBA")
                    tw = max(1, int(round(layer["width"] * ps)))
                    th = max(1, int(round(layer["height"] * ps)))
                    resized = img.resize((tw, th), Image.LANCZOS)
                    canvas.alpha_composite(resized, (int(round(layer["x"] * ps)), int(round(layer["y"] * ps))))
                else:
                    fp = fonts_by_code.get(code)
                    pfont = _load_font(fp, layer["fontSize"] * ps)
                    draw = ImageDraw.Draw(canvas)
                    ly = int(round(layer["y"] * ps))
                    lh = int(round(layer["lineHeight"] * ps))
                    for i, line in enumerate(layer["lines"]):
                        lx = layer["x"]
                        if layer.get("align") == "center":
                            lw = _measure(line, layer["fontSize"], pfont) / max(ps, 1e-6)
                            lx = lx + (layer["width"] - lw) / 2.0
                        draw.text((int(round(lx * ps)), ly + i * lh), line, font=pfont, fill=(255, 255, 255, 255))
            pfile = out_dir / ("preview-" + code + ".png")
            canvas.convert("RGB").save(pfile)
            previews.append((code, pfile))

    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out_dir / 'manifest.json'} ({len(manifest['languages'])} languages)")
    for code, info in manifest["languages"].items():
        print(f"  {code}: {len(info['layers'])} layers transform={info['transform']}")

    if args.contact_sheet and previews:
        cols = 4
        rows = (len(previews) + cols - 1) // cols
        cell_w, cell_h = max(1, int(frame_w)), max(1, int(frame_h))
        gap = 16
        sheet = Image.new("RGB", (cols * cell_w + (cols + 1) * gap, rows * (cell_h + 24) + (rows + 1) * gap), (24, 24, 26))
        d = ImageDraw.Draw(sheet)
        f = _load_font(None, 16)
        for i, (code, pfile) in enumerate(previews):
            r, c = divmod(i, cols)
            px = gap + c * (cell_w + gap)
            py = gap + r * (cell_h + 24 + gap)
            d.text((px, py), code, font=f, fill=(255, 255, 255))
            im = Image.open(pfile).convert("RGB").resize((cell_w, cell_h))
            sheet.paste(im, (px, py + 22))
        sheet.save(out_dir / "contact-sheet.png")
        print(f"wrote {out_dir / 'contact-sheet.png'}")


if __name__ == "__main__":
    main()

