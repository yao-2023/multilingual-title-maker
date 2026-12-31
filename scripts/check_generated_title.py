#!/usr/bin/env python3
"""Validate a Mivo-generated title image: cut edges, safe margins, aspect, seams, color stats.

Does not replace human copy review (text must be checked character by character).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def _load(path):
    img = Image.open(path).convert("RGBA")
    return np.asarray(img, dtype=np.float32)


def _longest_run_per_column(mask):
    height, width = mask.shape
    run = np.zeros(width, dtype=np.int32)
    best = np.zeros(width, dtype=np.int32)
    for y in range(height):
        row = mask[y]
        run = np.where(row, run + 1, 0)
        best = np.maximum(best, run)
    return best


def _bbox(mask):
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="Generated title PNG (RGBA)")
    parser.add_argument("--reference", help="Reference CN title PNG for color/alpha distribution")
    parser.add_argument("--alpha-threshold", type=int, default=32, help="Alpha threshold for mask")
    parser.add_argument("--edge-alpha-threshold", type=float, default=8.0,
                        help="Max alpha allowed on the 1px canvas border")
    parser.add_argument("--corner-alpha-threshold", type=float, default=16.0,
                        help="Max alpha allowed in corner boxes")
    parser.add_argument("--truncation-max-px", type=int, default=4,
                        help="Max mask px allowed on a border (truncation detector)")
    parser.add_argument("--min-safe-margin-pct", type=float, default=2.0,
                        help="Min transparent margin in percent of canvas size")
    parser.add_argument("--expected-aspect", type=float, default=None,
                        help="Expected canvas width/height; gates aspect when provided")
    parser.add_argument("--aspect-tolerance", type=float, default=0.02,
                        help="Relative aspect tolerance")
    parser.add_argument("--max-color-diff", type=float, default=60.0,
                        help="Max RGB distance of mean opaque color vs reference")
    parser.add_argument("--seam-threshold", type=float, default=40.0,
                        help="Alpha step (0-255) counted as discontinuity")
    parser.add_argument("--max-seam-run-frac", type=float, default=None,
                        help="Optional gate: max seam run / canvas dimension (e.g. 0.25)")
    parser.add_argument("--max-cream-blob-ratio", type=float, default=0.09,
                        help="Max area ratio of the largest connected cream-colored blob to bbox area (background residue gate)")
    parser.add_argument("--disable-background-check", action="store_true",
                        help="Skip the cream blob / background residue gate")
    parser.add_argument("--out", help="Write JSON report path")
    args = parser.parse_args()

    arr = _load(args.image)
    if arr.ndim != 3 or arr.shape[2] != 4:
        raise SystemExit(f"Expected RGBA image, got shape {arr.shape}")
    H, W = arr.shape[:2]
    alpha = arr[:, :, 3]
    mask = alpha > args.alpha_threshold

    checks = []
    issues = []

    def add_check(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            issues.append(f"{name}: {detail}")

    mask_px = int(mask.sum())
    add_check("non_empty", mask_px > 0, f"mask_px={mask_px}")

    edge_values = {
        "top": float(alpha[0, :].max()),
        "bottom": float(alpha[-1, :].max()),
        "left": float(alpha[:, 0].max()),
        "right": float(alpha[:, -1].max()),
    }
    border_px = {
        "top": int(mask[0, :].sum()),
        "bottom": int(mask[-1, :].sum()),
        "left": int(mask[:, 0].sum()),
        "right": int(mask[:, -1].sum()),
    }

    worst_edge = max(edge_values.values())
    add_check(
        "edge_alpha",
        worst_edge <= args.edge_alpha_threshold,
        f"edges={edge_values} threshold={args.edge_alpha_threshold}",
    )
    worst_border_px = max(border_px.values())
    add_check(
        "truncation",
        worst_border_px <= args.truncation_max_px,
        f"border_px={border_px} max={args.truncation_max_px}",
    )

    corner = max(8, int(round(0.02 * min(H, W))))
    corner_alpha = {
        "tl": float(alpha[:corner, :corner].max()),
        "tr": float(alpha[:corner, -corner:].max()),
        "bl": float(alpha[-corner:, :corner].max()),
        "br": float(alpha[-corner:, -corner:].max()),
    }
    add_check(
        "corner_alpha",
        max(corner_alpha.values()) <= args.corner_alpha_threshold,
        f"corners={corner_alpha} threshold={args.corner_alpha_threshold}",
    )

    box = _bbox(mask)
    margins = None
    if box is not None:
        margins = {
            "top_pct": round(box[1] / H * 100.0, 2),
            "bottom_pct": round((H - box[3]) / H * 100.0, 2),
            "left_pct": round(box[0] / W * 100.0, 2),
            "right_pct": round((W - box[2]) / W * 100.0, 2),
        }
        min_margin = min(margins.values())
        add_check(
            "safe_margin",
            min_margin >= args.min_safe_margin_pct,
            f"margins={margins} min_required={args.min_safe_margin_pct}",
        )
    else:
        min_margin = None

    cream_blob_ratio = None
    if box is not None and not args.disable_background_check:
        x0, y0, x1, y1 = box
        sub = arr[y0:y1, x0:x1]
        rgb = sub[:, :, :3]
        sa = sub[:, :, 3]
        cream = (sa > 128) & (rgb[:, :, 0] >= 235) & (rgb[:, :, 1] >= 205) & (rgb[:, :, 1] <= 245) & (rgb[:, :, 2] >= 170) & (rgb[:, :, 2] <= 232)
        lab, nlab = ndimage.label(cream)
        if nlab == 0:
            cream_blob_ratio = 0.0
        else:
            sizes = np.bincount(lab.ravel())[1:]
            cream_blob_ratio = float(sizes.max()) / float(cream.size)
        add_check(
            "background_residue",
            cream_blob_ratio <= args.max_cream_blob_ratio,
            f"largest_cream_blob_ratio={cream_blob_ratio:.3f} max={args.max_cream_blob_ratio}",
        )

    aspect = W / float(H)
    if args.expected_aspect:
        rel = abs(aspect - args.expected_aspect) / args.expected_aspect
        add_check(
            "aspect",
            rel <= args.aspect_tolerance,
            f"aspect={aspect:.4f} expected={args.expected_aspect} rel_diff={rel:.4f}",
        )

    # seams: long straight discontinuities (alpha step > threshold)
    seam_threshold = args.seam_threshold
    dx = np.abs(np.diff(alpha, axis=1)) > seam_threshold
    dy = np.abs(np.diff(alpha, axis=0)) > seam_threshold
    col_runs = _longest_run_per_column(dx) if dx.size else np.zeros(1, dtype=np.int32)
    row_runs = _longest_run_per_column(dy.T) if dy.size else np.zeros(1, dtype=np.int32)
    best_col_run = int(col_runs.max())
    best_row_run = int(row_runs.max())
    seam_cols = [
        {"x": int(x), "run": int(col_runs[x])}
        for x in np.argsort(col_runs)[-5:][::-1]
        if col_runs[x] >= max(8, 0.1 * H)
    ]
    seam_rows = [
        {"y": int(y), "run": int(row_runs[y])}
        for y in np.argsort(row_runs)[-5:][::-1]
        if row_runs[y] >= max(8, 0.1 * W)
    ]
    max_seam_frac = max(best_col_run / float(H), best_row_run / float(W))
    if args.max_seam_run_frac is not None:
        add_check(
            "seams",
            max_seam_frac <= args.max_seam_run_frac,
            f"max_run_frac={max_seam_frac:.3f} threshold={args.max_seam_run_frac}",
        )

    metrics = {
        "size": [W, H],
        "aspect": round(aspect, 4),
        "mask_px": mask_px,
        "bbox": box,
        "margins_pct": margins,
        "min_margin_pct": min_margin,
        "edge_alpha": edge_values,
        "border_mask_px": border_px,
        "corner_alpha": corner_alpha,
        "alpha_mean": round(float(alpha[mask].mean()), 2) if mask_px else None,
        "color_mean": [round(float(v), 1) for v in arr[:, :, :3][mask].mean(axis=0)] if mask_px else None,
        "seams": {
            "max_col_run": best_col_run,
            "max_row_run": best_row_run,
            "max_run_frac": round(max_seam_frac, 3),
            "cols": seam_cols,
            "rows": seam_rows,
        },
        "cream_blob_ratio": None if cream_blob_ratio is None else round(cream_blob_ratio, 4),
    }

    if args.reference:
        ref = _load(args.reference)
        ref_alpha = ref[:, :, 3]
        ref_mask = ref_alpha > args.alpha_threshold
        ref_px = int(ref_mask.sum())
        if mask_px and ref_px:
            cand_rgb = arr[:, :, :3][mask].mean(axis=0)
            ref_rgb = ref[:, :, :3][ref_mask].mean(axis=0)
            color_diff = float(np.linalg.norm(cand_rgb - ref_rgb))
            cand_box = box
            ref_box = _bbox(ref_mask)
            def _fill(bb, w, h):
                if not bb:
                    return None
                return round((bb[2] - bb[0]) * (bb[3] - bb[1]) / float(w * h), 3)
            metrics["reference"] = {
                "color_mean": [round(float(v), 1) for v in ref_rgb],
                "color_diff": round(color_diff, 2),
                "alpha_mean": round(float(ref_alpha[ref_mask].mean()), 2),
                "coverage": _fill(ref_box, ref.shape[1], ref.shape[0]),
                "candidate_coverage": _fill(cand_box, W, H),
            }
            add_check(
                "color_diff",
                color_diff <= args.max_color_diff,
                f"color_diff={color_diff:.1f} max={args.max_color_diff}",
            )

    ok = all(c["ok"] for c in checks)
    report = {
        "ok": ok,
        "image": args.image,
        "metrics": metrics,
        "checks": checks,
        "issues": issues,
        "note": "Automated checks only; copy must be reviewed character by character.",
    }
    if args.out:
        out_path = Path(args.out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

