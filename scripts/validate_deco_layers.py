#!/usr/bin/env python3
"""Validate a decoration layer (full canvas PNG) against the CN reference artwork.

Checks: alpha bbox, support/IoU, pixel diff, edge alpha, padding, row/column projections
(catches missing zero-height lines / missing strokes). Optionally excludes a text mask.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def _load_alpha(path):
    img = Image.open(path).convert("RGBA")
    return np.asarray(img, dtype=np.float32)[:, :, 3]


def _bbox(mask):
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def _edge_alpha(alpha):
    return {
        "top": float(alpha[0, :].max()),
        "bottom": float(alpha[-1, :].max()),
        "left": float(alpha[:, 0].max()),
        "right": float(alpha[:, -1].max()),
    }


def _min_pad(bbox, width, height):
    if bbox is None:
        return None
    return min(bbox[0], bbox[1], width - bbox[2], height - bbox[3])


def _wide_rows(mask, frac):
    width = mask.shape[1]
    thr = frac * width
    return [y for y in range(mask.shape[0]) if mask[y].sum() >= thr]


def _wide_cols(mask, frac):
    height = mask.shape[0]
    thr = frac * height
    return [x for x in range(mask.shape[1]) if mask[:, x].sum() >= thr]


def _intervals(values):
    out = []
    for v in sorted(values):
        if out and v <= out[-1][1] + 1:
            out[-1][1] = v
        else:
            out.append([v, v])
    return out


def _has_match(values, targets, tol):
    targets = sorted(set(targets))
    if not targets:
        return True, []
    if not values:
        return False, targets
    vs = set(values)
    missing = [t for t in targets
               if not any((t + d) in vs for d in range(-tol, tol + 1))]
    return len(missing) == 0, missing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True, help="Candidate deco layer PNG (full canvas)")
    parser.add_argument("--golden", required=True, help="CN reference full-canvas PNG")
    parser.add_argument("--exclude", help="Optional mask PNG: non-zero pixels ignored in golden (e.g. title text)")
    parser.add_argument("--golden-mode", choices=["auto", "deco", "full"], default="auto")
    parser.add_argument("--threshold", type=int, default=32, help="Alpha threshold for masks")
    parser.add_argument("--edge-threshold", type=float, default=2.0,
                        help="Max allowed alpha on canvas border (ignored when golden has similar alpha)")
    parser.add_argument("--edge-tolerance", type=float, default=40.0,
                        help="Allowed excess of candidate edge alpha over golden edge alpha")
    parser.add_argument("--min-pad", type=int, default=0, help="Min transparent padding in px")
    parser.add_argument("--min-support", type=float, default=0.9,
                        help="Min share of candidate px supported by golden")
    parser.add_argument("--min-iou", type=float, default=0.85, help="Min IoU (deco golden mode)")
    parser.add_argument("--max-diff", type=float, default=60.0,
                        help="Max mean abs alpha diff (deco golden mode)")
    parser.add_argument("--max-ring-golden", type=float, default=None,
                        help="Max golden coverage ratio in ring around candidate")
    parser.add_argument("--ring-radius", type=int, default=3)
    parser.add_argument("--wide-frac", type=float, default=0.88,
                        help="Row/col coverage fraction to count as wide")
    parser.add_argument("--wide-tol", type=int, default=1, help="Row/col tolerance when matching wide lines")
    parser.add_argument("--check-golden-wide-lines", action="store_true",
                        help="Require candidate to cover golden wide rows (for horizontal line layers)")
    parser.add_argument("--check-golden-wide-cols", action="store_true",
                        help="Require candidate to cover golden wide cols (for vertical bar layers)")
    parser.add_argument("--out", help="Write JSON report here")
    args = parser.parse_args()

    cand_full = _load_alpha(args.candidate)
    golden_full = _load_alpha(args.golden)
    if golden_full.shape != cand_full.shape:
        raise SystemExit(
            f"candidate/golden size mismatch: {cand_full.shape} vs {golden_full.shape}"
        )
    H, W = cand_full.shape

    exclude_mask = None
    if args.exclude:
        ex = Image.open(args.exclude).convert("L").resize((W, H))
        exclude_mask = np.asarray(ex, dtype=np.float32) > 0

    cand_mask = cand_full > args.threshold
    golden_mask = golden_full > args.threshold
    if exclude_mask is not None:
        golden_mask = golden_mask & ~exclude_mask

    issues = []
    checks = []

    def add_check(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            issues.append(f"{name}: {detail}")

    cand_px = int(cand_mask.sum())
    add_check("non_empty", cand_px > 0, f"candidate mask px={cand_px}")

    edge = _edge_alpha(cand_full)
    golden_edge = _edge_alpha(golden_full)
    edge_excess = {k: edge[k] - golden_edge[k] for k in edge}
    worst = max(edge.values())
    worst_excess = max(edge_excess.values())
    edge_ok = (worst <= args.edge_threshold) or (worst_excess <= args.edge_tolerance)
    add_check(
        "edge_alpha",
        edge_ok,
        f"max={worst:.1f} golden={golden_edge} excess={edge_excess} tol={args.edge_tolerance}",
    )

    cand_box = _bbox(cand_mask)
    pad = _min_pad(cand_box, W, H)
    add_check("padding", pad is not None and pad >= args.min_pad, f"min_pad={pad} required={args.min_pad}")

    metrics = {
        "candidate": {
            "size": [W, H],
            "mask_px": cand_px,
            "alpha_sum": round(float(cand_full.sum()) / 255.0, 2),
            "bbox": cand_box,
            "edge_alpha": edge,
            "golden_edge_alpha": golden_edge,
            "min_pad": pad,
        },
        "threshold": args.threshold,
    }

    golden_px = int(golden_mask.sum())
    metrics["golden"] = {
        "mask_px": golden_px,
        "excluded": exclude_mask is not None,
        "bbox": _bbox(golden_mask),
    }

    mode = args.golden_mode
    if mode == "auto":
        if cand_px == 0:
            mode = "full"
        else:
            ratio = golden_px / max(1, cand_px)
            mode = "deco" if 0.4 <= ratio <= 2.5 else "full"
    metrics["golden_mode"] = mode

    if cand_px > 0:
        inter = int((cand_mask & golden_mask).sum())
        union = int((cand_mask | golden_mask).sum())
        support = inter / cand_px
        iou = inter / max(1, union)
        ring = ndimage.binary_dilation(cand_mask, iterations=args.ring_radius) & ~cand_mask
        ring_golden = float((golden_mask & ring).sum()) / max(1, int(ring.sum()))
        diff_mean = float(np.abs(cand_full - golden_full)[cand_mask].mean())
        diff_px = int((np.abs(cand_full - golden_full)[cand_mask] > 24).sum())

        metrics["compare"] = {
            "intersection_px": inter,
            "union_px": union,
            "support_ratio": round(support, 4),
            "unsupported_ratio": round(1.0 - support, 4),
            "iou": round(iou, 4),
            "ring_golden_ratio": round(ring_golden, 4),
            "diff_mean": round(diff_mean, 2),
            "diff_px_gt24": diff_px,
        }

        add_check("golden_support", support >= args.min_support,
                  f"support={support:.3f} min={args.min_support}")
        if mode == "deco":
            add_check("iou", iou >= args.min_iou, f"iou={iou:.3f} min={args.min_iou}")
            add_check("diff", diff_mean <= args.max_diff, f"diff_mean={diff_mean:.2f} max={args.max_diff}")
        if args.max_ring_golden is not None:
            add_check("ring_golden", ring_golden <= args.max_ring_golden,
                      f"ring_golden={ring_golden:.3f} max={args.max_ring_golden}")

        cand_wide_rows = _wide_rows(cand_mask, args.wide_frac)
        cand_wide_cols = _wide_cols(cand_mask, args.wide_frac)
        golden_wide_rows = _wide_rows(golden_mask, args.wide_frac)
        golden_wide_cols = _wide_cols(golden_mask, args.wide_frac)

        metrics["projection"] = {
            "candidate_wide_rows": _intervals(cand_wide_rows),
            "candidate_wide_cols": _intervals(cand_wide_cols),
            "golden_wide_rows": _intervals(golden_wide_rows),
            "golden_wide_cols": _intervals(golden_wide_cols),
            "wide_frac": args.wide_frac,
        }

        use_exclude = mode == "full" and exclude_mask is not None
        if args.check_golden_wide_lines or use_exclude:
            ok_rows, missing_rows = _has_match(cand_wide_rows, golden_wide_rows, args.wide_tol)
            metrics["projection"]["missing_wide_rows"] = missing_rows
            add_check("wide_rows", ok_rows, f"missing={missing_rows}")
        if args.check_golden_wide_cols or use_exclude:
            ok_cols, missing_cols = _has_match(cand_wide_cols, golden_wide_cols, args.wide_tol)
            metrics["projection"]["missing_wide_cols"] = missing_cols
            add_check("wide_cols", ok_cols, f"missing={missing_cols}")

    ok = all(check["ok"] for check in checks)
    report = {
        "ok": ok,
        "candidate": args.candidate,
        "golden": args.golden,
        "metrics": metrics,
        "checks": checks,
        "issues": issues,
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

