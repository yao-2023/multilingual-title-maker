#!/usr/bin/env python3
"""Generate a designer-readable Chinese check report from existing validation / audit JSONs.

Reads (all optional, auto-discovered with --workdir or passed explicitly):
  - validate_outputs.py report        (--validate)
  - check_generated_title.py reports  (--generated, repeatable)
  - validate_deco_layers.py reports   (--deco, repeatable)
  - figma_audit.py report             (--audit)
  - figma_apply_glow.py glow json     (--glow-json)
  - deliverable-spec.json / manifest.json (--spec / --manifest)

Writes a one-page Markdown summary in plain Chinese (designer language, no metrics dump).
Output defaults to <workdir>/check-report.md (or ./check-report.md); never writes into the
skill directory."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]


def _load(path):
    if not path:
        return None
    p = Path(path).expanduser()
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _checks(report):
    return {c.get("name"): c for c in (report or {}).get("checks", []) if isinstance(c, dict)}


def _hex(color):
    if isinstance(color, str):
        return color.upper().lstrip("#")
    if isinstance(color, (list, tuple)) and len(color) >= 3:
        return "".join("%02X" % int(round(float(v))) for v in color[:3])
    return "?"


def _item(ok, text, section, detail=""):
    return {"ok": bool(ok), "text": text, "section": section, "detail": detail}


# ---------- translate raw check issues into designer language ----------

def _translate_lang_issue(code, issue):
    low = issue.lower()
    if "missing required layers" in low:
        return f"{code}：缺少图层 {issue.split(':', 1)[-1].strip()}"
    if "out of frame" in low:
        return f"{code}：有图层超出画框（会被裁掉）"
    if "aspect mismatch" in low:
        return f"{code}：图片比例和摆放框不一致，放进去会被裁切"
    if "副标题 / 底 does not contain" in issue:
        return f"{code}：副标题底没有包住文字"
    if "tight bbox mismatch" in low:
        return f"{code}：装饰层没有按自身范围紧裁"
    if "duplicate layer names" in low:
        return f"{code}：有重名图层"
    if "layer order does not follow spec z" in low:
        return f"{code}：图层叠放顺序不对"
    if "empty layer size" in low:
        return f"{code}：有图层是空的"
    if "lines > maxlines" in low:
        return f"{code}：文字行数超过上限"
    if "empty text" in low:
        return f"{code}：有文字是空的"
    if "linecount" in low:
        return f"{code}：文字行数记录不一致"
    return f"{code}：{issue}"


def _translate_variant_issue(code, issue):
    low = issue.lower()
    if low.startswith("size "):
        return f"{code}：画板尺寸和规范不一致"
    if "layer names/order mismatch" in low:
        return f"{code}：图层名字或上下顺序和清单不一致"
    if "has no image fill" in low:
        return f"{code}：有图片层没填上图"
    if "not text" in low:
        return f"{code}：该是文字可编辑的图层不是文字"
    if "characters mismatch" in low:
        return f"{code}：文字内容和清单对不上"
    if "layer not found" in low or "layer .* not found" in low:
        return f"{code}：找不到指定图层"
    if any(k in low for k in (".x ", ".y ", ".width ", ".height ")):
        return f"{code}：图层位置或大小有偏移"
    return f"{code}：{issue}"


def _translate_glow_issue(code, problem):
    low = problem.lower()
    if "missing drop_shadow" in low:
        return f"{code}：主标题没有外发光"
    if "spread" in low:
        return f"{code}：外发光扩展不是 0，会铺成整块亮带"
    if "showshadowbehindnode" in low:
        return f"{code}：没勾选「显示在透明区域后面」，边缘会马赛克"
    if "radius" in low:
        return f"{code}：外发光半径和设定不一致"
    if "color" in low:
        return f"{code}：外发光颜色和设定不一致"
    if "opacity" in low:
        return f"{code}：外发光透明度和设定不一致"
    if "offset" in low:
        return f"{code}：外发光位置不是居中（X/Y 应为 0）"
    if "not visible" in low:
        return f"{code}：外发光被隐藏了"
    return f"{code}：{problem}"


# ---------- section summarizers ----------

def summarize_validate(report, spec, manifest):
    items = []
    checks = _checks(report)
    spec_langs = [str(c).upper() for c in (spec or {}).get("languages", [])]
    if not spec_langs and manifest:
        spec_langs = [str(k).upper() for k in (manifest.get("languages") or {}).keys()]
    n_langs = len(spec_langs)
    c = checks.get("languages")
    if c is not None:
        if c.get("ok"):
            items.append(_item(True, f"{n_langs} 个语言都在：{'、'.join(spec_langs)}" if spec_langs
                               else "语言齐全", "validate"))
        else:
            detail = c.get("detail", "")
            missing = ""
            if "missing=" in detail:
                missing = detail.split("missing=", 1)[1]
            items.append(_item(False, f"有语言缺失：{missing or detail}", "validate", detail))
    frame = (spec or {}).get("frame") or {}
    c = checks.get("frame_size")
    if c is not None:
        size = f"{frame.get('width', '?')}×{frame.get('height', '?')}"
        if c.get("ok"):
            items.append(_item(True, f"每个语言的画框一样大（{size}）", "validate"))
        else:
            items.append(_item(False, f"画框尺寸和规范不一致（应为 {size}）", "validate", c.get("detail", "")))

    lang_checks = [(name, chk) for name, chk in checks.items() if name and name.startswith("lang:")]
    failed = []
    for name, chk in lang_checks:
        if chk.get("ok"):
            continue
        code = name.split(":", 1)[1]
        for raw in [s.strip() for s in str(chk.get("detail", "")).split(";") if s.strip()]:
            if raw == "ok":
                continue
            failed.append(_translate_lang_issue(code, raw))
    if lang_checks:
        if not failed:
            items.append(_item(True, f"每个语言的图层齐全、不越界、比例正确（{len(lang_checks)} 个语言）", "validate"))
        else:
            items.append(_item(False, "本地合成里有图层/位置问题（见下方）", "validate", "; ".join(failed)))

    # subtitle plate contains text
    if manifest:
        plate_langs, text_only_langs, max_lines = 0, 0, 0
        plate_bad = []
        for code, entry in (manifest.get("languages") or {}).items():
            by_name = {l.get("name"): l for l in (entry.get("layers") or [])}
            plate = by_name.get("副标题 / 底")
            text = by_name.get("副标题 / 文字")
            if text:
                lines = text.get("lines") or []
                max_lines = max(max_lines, len(lines))
            if plate and text:
                plate_langs += 1
                px, py, pw, ph = (float(plate.get(k, 0)) for k in ("x", "y", "width", "height"))
                tx, ty, tw, th = (float(text.get(k, 0)) for k in ("x", "y", "width", "height"))
                tol = 0.6
                if not (tx >= px - tol and ty >= py - tol and tx + tw <= px + pw + tol and ty + th <= py + ph + tol):
                    plate_bad.append(str(code).upper())
            elif text:
                text_only_langs += 1
        if plate_langs and not plate_bad:
            line_word = "两行字" if max_lines == 2 else f"{max_lines} 行字"
            items.append(_item(True, f"副标题底能包住{line_word}（{plate_langs} 个语言）", "validate"))
        if plate_bad:
            items.append(_item(False, f"副标题底没包住文字：{'、'.join(plate_bad)}", "validate"))
        if text_only_langs and not plate_langs:
            items.append(_item(True, f"副标题文字直接放在画框上（本次没有副标题底，最多 {max_lines} 行）", "validate"))
    return items


def summarize_generated(reports):
    items = []
    if not reports:
        return items
    names = []
    problems = []
    min_margin = None
    color_pairs = []
    bg_checked = 0
    bg_problem = False
    for path, report in reports:
        if not isinstance(report, dict):
            continue
        img = report.get("image") or str(path)
        label = Path(str(img)).stem
        names.append(label)
        checks = _checks(report)
        metrics = report.get("metrics") or {}
        edge_ok = all(checks.get(k, {}).get("ok", True) for k in ("non_empty", "edge_alpha", "truncation", "corner_alpha"))
        if edge_ok:
            pass
        else:
            if not checks.get("non_empty", {}).get("ok", True):
                problems.append(f"{label}：图里没有内容")
            if not checks.get("edge_alpha", {}).get("ok", True):
                problems.append(f"{label}：文字贴到画布边缘，可能被切/有白边")
            if not checks.get("truncation", {}).get("ok", True):
                problems.append(f"{label}：文字顶到画布边，可能缺字")
            if not checks.get("corner_alpha", {}).get("ok", True):
                problems.append(f"{label}：画布角上有残留")
        m = metrics.get("min_margin_pct")
        if m is not None:
            min_margin = m if min_margin is None else min(min_margin, m)
        if "safe_margin" in checks and not checks["safe_margin"].get("ok", True):
            problems.append(f"{label}：四周留边太窄（{m}%，会显得贴边）")
        if "color_diff" in checks:
            ref = metrics.get("reference") or {}
            color_pairs.append((label, ref.get("color_diff"), checks["color_diff"].get("ok")))
            if not checks["color_diff"].get("ok", True):
                problems.append(f"{label}：颜色和简中差得比较多（色差 {ref.get('color_diff')}）")
        if "background_residue" in checks:
            bg_checked += 1
            if not checks["background_residue"].get("ok", True):
                bg_problem = True
                problems.append(f"{label}：背景不干净，字缝里有多余奶油色底")
        if "seams" in checks and not checks["seams"].get("ok", True):
            problems.append(f"{label}：有长直线接缝，可能是拼图痕迹")
        if "aspect" in checks and not checks["aspect"].get("ok", True):
            problems.append(f"{label}：图片比例不对")

    if not problems:
        items.append(_item(True, f"主标题边缘没有白边/切边（{len(names)} 张生成图：{'、'.join(names)}）", "generated"))
    else:
        items.append(_item(False, "生成的主标题有质量问题（切边/留边/背景残留，见下方）", "generated", "; ".join(problems)))
    if bg_checked and not bg_problem:
        items.append(_item(True, f"主标题背景干净，没有多余底色（{bg_checked} 张）", "generated"))
    if min_margin is not None:
        items.append(_item(True, f"主标题四周留了安全边距（最小 {min_margin}%）", "generated"))
    good_colors = [c for c in color_pairs if c[2] and c[1] is not None]
    if good_colors:
        worst = max(c[1] for c in good_colors)
        items.append(_item(True, f"主标题颜色和简中接近（色差最大 {worst}，越接近越像）", "generated"))
    return items


def _deco_label(candidate):
    name = Path(str(candidate)).name.lower()
    if "line" in name:
        return "线谱"
    if "note" in name or "star" in name:
        return "音符星点"
    return Path(str(candidate)).stem


def summarize_deco(reports):
    items = []
    if not reports:
        return items
    ring_ok, wide_ok, support_ok, edge_ok = [], [], [], []
    problems = []
    for path, report in reports:
        if not isinstance(report, dict):
            continue
        label = _deco_label(report.get("candidate") or path)
        checks = _checks(report)
        if "ring_golden" in checks:
            (ring_ok if checks["ring_golden"].get("ok") else problems).append(
                label if checks["ring_golden"].get("ok") else f"{label}：描边可能缺了（漏了 {checks['ring_golden'].get('detail', '')}）")
        if "wide_rows" in checks:
            (wide_ok if checks["wide_rows"].get("ok") else problems).append(
                label if checks["wide_rows"].get("ok") else f"{label}：横线少了（{checks['wide_rows'].get('detail', '')}）")
        if "golden_support" in checks:
            (support_ok if checks["golden_support"].get("ok") else problems).append(
                label if checks["golden_support"].get("ok") else f"{label}：和简中参考图对不上")
        if "edge_alpha" in checks:
            (edge_ok if checks["edge_alpha"].get("ok") else problems).append(
                label if checks["edge_alpha"].get("ok") else f"{label}：边界有切边")
        for chk_name, chk in checks.items():
            if chk_name in ("ring_golden", "wide_rows", "golden_support", "edge_alpha", "non_empty", "padding"):
                continue
            if not chk.get("ok", True):
                problems.append(f"{label}：{chk_name} 没通过")
    if not problems:
        if ring_ok:
            items.append(_item(True, f"装饰描边完整，没有缺描边（{'、'.join(sorted(set(ring_ok)))}）", "deco"))
        if wide_ok:
            items.append(_item(True, f"装饰横线齐全（{'、'.join(sorted(set(wide_ok)))}）", "deco"))
        if support_ok:
            items.append(_item(True, f"装饰和简中参考图对得上（{'、'.join(sorted(set(support_ok)))}）", "deco"))
        if edge_ok:
            items.append(_item(True, f"装饰边界没有切边（{'、'.join(sorted(set(edge_ok)))}）", "deco"))
    else:
        items.append(_item(False, "装饰层和简中对照有问题（见下方）", "deco", "; ".join(problems)))
    return items


def summarize_glow(glow, audit):
    items = []
    if glow:
        eff = glow.get("effect") or glow.get("figma") or {}
        radius = eff.get("radius")
        color = _hex(eff.get("color"))
        opacity = eff.get("opacity")
        if isinstance(opacity, (int, float)):
            pct = round(opacity * 100) if opacity <= 1 else round(opacity)
        else:
            pct = "?"
        spread = eff.get("spread", 0)
        text = f"外发光和简中一致，半径可调：半径 {radius}、颜色 #{color}、不透明度 {pct}%、扩展 {spread}"
        items.append(_item(True, text, "glow"))
        if abs(float(spread or 0)) > 0.001:
            items.append(_item(False, "外发光扩展不是 0，会铺成整块亮带（应设为 0）", "glow"))
        if eff.get("showShadowBehindNode") is False:
            items.append(_item(False, "外发光没勾选「显示在透明区域后面」，边缘会马赛克", "glow"))

    if audit:
        checks = _checks(audit)
        glow_checks = [(n, c) for n, c in checks.items() if n and n.startswith("glow:")]
        bad = []
        ok_codes = []
        for name, chk in glow_checks:
            code = name.split(":", 1)[1]
            if chk.get("ok"):
                ok_codes.append(code)
            else:
                for raw in [s.strip() for s in str(chk.get("detail", "")).split(";") if s.strip()]:
                    bad.append(_translate_glow_issue(code, raw))
        if ok_codes and not bad:
            items.append(_item(True, f"{len(ok_codes)} 个语言的主标题外发光复核通过（含「显示在透明区域后面」）", "glow"))
        if bad:
            items.append(_item(False, "Figma 里的外发光和设定不一致（见下方）", "glow", "; ".join(bad)))
    return items


def summarize_audit(audit, spec):
    items = []
    if not audit:
        return items
    checks = _checks(audit)
    vals = ((audit.get("variantGroupProperties") or {}).get("语言") or {}).get("values") or []
    spec_langs = [str(c).upper() for c in (spec or {}).get("languages", [])]
    c_prop = checks.get("variantProperty")
    c_count = checks.get("variantCount")
    if c_prop and c_prop.get("ok") and (not c_count or c_count.get("ok")):
        items.append(_item(True, f"{len(vals)} 个语言都在组件母版里（变体属性「语言」）：{'、'.join(vals)}", "audit"))
    elif c_prop is not None or c_count is not None:
        got = len(vals)
        exp = len(spec_langs) if spec_langs else "?"
        detail = "；".join(filter(None, [c_prop.get("detail") if c_prop and not c_prop.get("ok") else "",
                                        c_count.get("detail") if c_count and not c_count.get("ok") else ""]))
        items.append(_item(False, f"组件母版里的语言（{got} 个）和本次清单（{exp} 个）对不上", "audit", detail))

    variant_checks = [(n, c) for n, c in checks.items() if n and n.startswith("variant:")]
    bad = []
    for name, chk in variant_checks:
        if chk.get("ok"):
            continue
        code = name.split(":", 1)[1]
        for raw in [s.strip() for s in str(chk.get("detail", "")).split(";") if s.strip()]:
            if raw == "ok":
                continue
            bad.append(_translate_variant_issue(code, raw))
    if variant_checks:
        if not bad:
            items.append(_item(True, f"每个语言的图层、位置、文字、图片都和清单一致（{len(variant_checks)} 个语言）", "audit"))
        else:
            items.append(_item(False, "Figma 里的图层/尺寸/文字和清单不一致（见下方）", "audit", "; ".join(bad)))

    c = checks.get("crossPageAudit")
    if c is not None:
        if c.get("ok"):
            detail = c.get("detail", "")
            n_pages = detail.split("pages=")[-1] if "pages=" in detail else ""
            extra = f"（{n_pages} 页）" if n_pages else ""
            items.append(_item(True, f"其它页面没有被改动{extra}", "audit"))
        else:
            items.append(_item(False, f"有其它页面被改动了：{c.get('detail', '')}", "audit"))
    return items


# ---------- discovery & rendering ----------

def discover(workdir):
    w = Path(workdir).expanduser()

    def first(*rel):
        for r in rel:
            p = w / r
            if p.is_file():
                return p
        return None

    def glob_all(*patterns):
        out = []
        for pat in patterns:
            for p in sorted(w.glob(pat)):
                if p.is_file():
                    out.append(p)
        # de-dup keep order
        seen, uniq = set(), []
        for p in out:
            if p not in seen:
                seen.add(p)
                uniq.append(p)
        return uniq

    validate_path = first("out-local/validate.json", "validate.json", "outputs/validate.json")
    spec_candidates = []
    vreport = _load(validate_path) if validate_path else None
    if vreport and vreport.get("spec"):
        base = Path(str(vreport["spec"])).name
        spec_candidates = [base, f"inputs/{base}"]
    found = {
        "spec": first(*(spec_candidates + ["deliverable-spec.json", "spec-small.json", "spec.json",
                                           "inputs/deliverable-spec.json", "inputs/spec-small.json"])),
        "manifest": first("out-local/manifest.json", "manifest.json", "outputs/manifest.json"),
        "validate": validate_path,
        "audit": first("out-local/audit.json", "audit.json", "outputs/audit.json"),
        "glow": first("figma-glow.json", "glow.json", "outputs/figma-glow.json",
                      "outputs/figma-glow-setup.json"),
        "generated": glob_all("validation/check-*.json", "check-*.json", "out-local/validation/gen-*.json",
                              "outputs/validation/check-*.json", "validation/gen-*.json"),
        "deco": glob_all("validation/val-*.json", "val-*.json", "deco-*.json",
                         "outputs/validation/val-*.json", "validation/deco-*.json",
                         "validation/*-deco.json"),
    }
    return found


def render_markdown(sections, meta, items):
    fails = [i for i in items if not i["ok"]]
    lines = []
    title = "标题字检查报告"
    if meta.get("task"):
        title += f" · {meta['task']}"
    lines.append(f"# {title}")
    lines.append("")
    if meta.get("generatedAt"):
        lines.append(f"_生成时间：{meta['generatedAt']}_")
        lines.append("")
    if not items:
        lines.append("**结论**：没有找到可读的检查结果。请先跑校验/复核脚本，或用参数指定报告文件。")
        lines.append("")
    elif not fails:
        lines.append("**结论**：✅ 全部通过，可以交付。")
        lines.append("")
    else:
        lines.append(f"**结论**：⚠️ 有 {len(fails)} 项需要注意，处理后再交付（见最后「需要处理」）。")
        lines.append("")
    if items:
        lines.append("## 一眼能看懂的检查结果")
        lines.append("")
        for it in items:
            icon = "✅" if it["ok"] else "❌"
            lines.append(f"- {icon} {it['text']}")
        lines.append("")
    if fails:
        lines.append("## 需要处理")
        lines.append("")
        for it in fails:
            lines.append(f"- ❌ {it['text']}")
            if it.get("detail"):
                for part in str(it["detail"]).split(";"):
                    part = part.strip()
                    if part:
                        lines.append(f"  - {part}")
        lines.append("")
    used = meta.get("used") or []
    if used:
        lines.append("---")
        lines.append("")
        lines.append("依据：" + "、".join(used) + "。")
        lines.append("")
    return "\n".join(lines)


def build_report(inputs):
    spec = _load(inputs.get("spec"))
    manifest = _load(inputs.get("manifest"))
    validate = _load(inputs.get("validate"))
    audit = _load(inputs.get("audit"))
    glow = _load(inputs.get("glow"))
    generated = [(p, _load(p)) for p in (inputs.get("generated") or [])]
    deco = [(p, _load(p)) for p in (inputs.get("deco") or [])]

    items = []
    used = []
    if validate:
        items += summarize_validate(validate, spec, manifest)
        used.append("本地合成校验")
    elif manifest:
        items += summarize_validate({"checks": []}, spec, manifest)
    if generated:
        items += summarize_generated(generated)
        used.append(f"生成图检查（{len(generated)} 张）")
    if deco:
        items += summarize_deco(deco)
        used.append(f"装饰对照（{len(deco)} 项）")
    if glow:
        items += summarize_glow(glow, audit)
        used.append("外发光设置")
    if audit:
        items += summarize_audit(audit, spec)
        used.append("Figma 写后复核")

    meta = {
        "task": (spec or {}).get("task") or "",
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "used": used,
    }
    return meta, items


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", help="Task directory; auto-discovers reports under it")
    parser.add_argument("--spec")
    parser.add_argument("--manifest")
    parser.add_argument("--validate", help="validate_outputs.py report JSON")
    parser.add_argument("--audit", help="figma_audit.py report JSON")
    parser.add_argument("--glow-json", help="figma_apply_glow.py glow JSON")
    parser.add_argument("--generated", action="append", default=[], help="check_generated_title.py report (repeatable)")
    parser.add_argument("--deco", action="append", default=[], help="validate_deco_layers.py report (repeatable)")
    parser.add_argument("--out", help="Markdown output path (default: <workdir>/check-report.md or ./check-report.md)")
    parser.add_argument("--json-out", help="Optional structured JSON output path")
    parser.add_argument("--allow-fail", action="store_true", help="Always exit 0 even if issues are found")
    args = parser.parse_args()

    inputs = {"generated": list(args.generated), "deco": list(args.deco)}
    if args.workdir:
        found = discover(args.workdir)
        for key in ("spec", "manifest", "validate", "audit", "glow"):
            inputs[key] = found.get(key)
        inputs["generated"] = list(args.generated) or found.get("generated", [])
        inputs["deco"] = list(args.deco) or found.get("deco", [])
    for key, val in (("spec", args.spec), ("manifest", args.manifest), ("validate", args.validate),
                     ("audit", args.audit), ("glow", args.glow_json)):
        if val:
            inputs[key] = val

    meta, items = build_report(inputs)
    md = render_markdown(None, meta, items)

    if args.out:
        out_path = Path(args.out).expanduser()
    elif args.workdir:
        out_path = Path(args.workdir).expanduser() / "check-report.md"
    else:
        out_path = Path.cwd() / "check-report.md"
    out_path = out_path.resolve()
    try:
        out_path.relative_to(SKILL_DIR)
        raise SystemExit(f"拒绝写入 skill 目录：{out_path}；请用 --out 指到任务目录")
    except ValueError:
        pass
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md, encoding="utf-8")

    if args.json_out:
        jp = Path(args.json_out).expanduser()
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps({"ok": all(i["ok"] for i in items), "meta": meta, "items": items},
                                 ensure_ascii=False, indent=2), encoding="utf-8")

    ok = all(i["ok"] for i in items)
    print(md)
    print(f"\n报告已写入：{out_path}")
    if not ok and not args.allow_fail:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
