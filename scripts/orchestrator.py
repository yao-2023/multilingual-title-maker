#!/usr/bin/env python3
"""Two-stage orchestrator for multilingual-title-maker.

Stage 1 (local):  inspect_psd -> extract_layers -> validate_deco -> prompts -> mivo
                  -> check_generated -> compose -> validate_outputs   (checkpoint/resume)
Stage 2 (handoff): figma_build_component_set -> figma_audit   (requires explicit --confirm)

Never crosses the human review / authorization gate: handoff refuses without --confirm and
requires the local validate_outputs report to be ok."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent


def load_state(workdir):
    p = Path(workdir) / "pipeline-state.json"
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"workdir": str(workdir), "steps": {}}


def save_state(workdir, state):
    state["updatedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    p = Path(workdir) / "pipeline-state.json"
    p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def run_script(workdir, state, name, script, args, outputs, resume, required=True):
    prev = state["steps"].get(name) or {}
    outs = [Path(workdir) / o for o in outputs]
    if resume and prev.get("status") == "done" and all(p.exists() for p in outs):
        print(f"[skip] {name} (cached)")
        return True
    print(f"[run ] {name}")
    proc = subprocess.run([sys.executable, str(SCRIPTS / script)] + [str(a) for a in args],
                          capture_output=True, text=True)
    ok = proc.returncode == 0
    state["steps"][name] = {
        "status": "done" if ok else "failed",
        "ts": time.time(),
        "script": script,
        "outputs": [str(Path(workdir) / o) for o in outputs],
        "error": None if ok else (proc.stderr or proc.stdout)[-500:],
    }
    save_state(workdir, state)
    if not ok:
        print(f"[fail] {name}: {(proc.stderr or proc.stdout)[-300:]}")
        if required:
            raise SystemExit(f"step failed: {name}")
    return ok


def cmd_local(args):
    workdir = Path(args.workdir).expanduser()
    state = load_state(workdir)
    resume = args.resume

    if args.psd:
        run_script(workdir, state, "inspect_psd", "inspect_psd.py",
                   ["--psd", args.psd, "--out", workdir / "psd.json"],
                   ["psd.json"], resume)

    if args.psd and args.plan and args.spec:
        run_script(workdir, state, "extract_layers", "extract_title_layers.py",
                   ["--psd", args.psd, "--plan", args.plan, "--spec", args.spec, "--out", workdir / "raw"],
                   ["raw/layers.json"], resume)

    if args.golden and (workdir / "raw" / "layers.json").is_file():
        layers = json.loads((workdir / "raw" / "layers.json").read_text(encoding="utf-8"))
        for entry in layers.get("entries", []):
            name = entry.get("name", "")
            flags = []
            if "线谱" in name:
                flags = ["--check-golden-wide-lines"]
            elif "音符" in name or "星点" in name:
                flags = ["--max-ring-golden", "0.15"]
            out = Path(workdir) / "validation" / (entry["id"] + ".json")
            run_script(workdir, state, f"validate_deco:{entry['id']}", "validate_deco_layers.py",
                       ["--candidate", workdir / "raw" / entry["file"], "--golden", args.golden]
                       + flags + ["--out", out],
                       [str(out.relative_to(workdir))], resume, required=False)

    if args.spec and args.translations and args.golden:
        cmd = ["--spec", args.spec, "--translations", args.translations, "--reference", args.golden,
               "--out", workdir / "prompts.json"]
        for neg in args.negative or []:
            cmd += ["--negative", neg]
        if args.style_notes:
            cmd += ["--style-notes", args.style_notes]
        run_script(workdir, state, "prompts", "mivo_prompt_builder.py", cmd, ["prompts.json"], resume)

    prompts_path = workdir / "prompts.json"
    if prompts_path.is_file() and (args.mivo_helper or args.mivo_cmd):
        mcmd = ["--prompts", prompts_path, "--out", workdir / "mivo", "--concurrency", args.mivo_concurrency]
        if args.mivo_helper:
            mcmd += ["--helper", args.mivo_helper]
        else:
            mcmd += ["--runner-cmd", args.mivo_cmd]
        run_script(workdir, state, "mivo", "mivo_batch.py", mcmd, ["mivo/mivo-report.json"], resume)

    mivo_dir = workdir / "mivo"
    if args.golden and mivo_dir.is_dir():
        for img in sorted(mivo_dir.glob("*.png")):
            out = Path(workdir) / "validation" / ("gen-" + img.stem + ".json")
            run_script(workdir, state, f"check_generated:{img.stem}", "check_generated_title.py",
                       ["--image", img, "--reference", args.golden, "--out", out],
                       [str(out.relative_to(workdir))], resume, required=False)

    if args.spec and args.compose:
        run_script(workdir, state, "compose", "compose_frames.py",
                   ["--spec", args.spec, "--compose", args.compose, "--out", workdir / "out-local", "--contact-sheet"],
                   ["out-local/manifest.json"], resume)

    manifest = workdir / "out-local" / "manifest.json"
    if args.spec and manifest.is_file():
        run_script(workdir, state, "validate_outputs", "validate_outputs.py",
                   ["--spec", args.spec, "--manifest", manifest, "--out", workdir / "out-local" / "validate.json"],
                   ["out-local/validate.json"], resume)
        # Designer-readable one-page report (plain Chinese). Non-blocking: it only summarizes.
        run_script(workdir, state, "check_report", "check_report.py",
                   ["--workdir", workdir, "--out", workdir / "check-report.md"],
                   ["check-report.md"], resume, required=False)

    print("local pipeline state:", ", ".join(f"{k}={v.get('status')}" for k, v in state["steps"].items()))


def cmd_handoff(args):
    workdir = Path(args.workdir).expanduser()
    state = load_state(workdir)
    validate_path = workdir / "out-local" / "validate.json"
    if not validate_path.is_file():
        raise SystemExit("missing out-local/validate.json; run orchestrator.py local first")
    vreport = json.loads(validate_path.read_text(encoding="utf-8"))
    if not vreport.get("ok"):
        raise SystemExit("local validate_outputs report is not ok; fix issues before handoff")

    if not args.confirm:
        print("Handoff needs explicit user authorization. Re-run with --confirm after reviewing "
              "out-local/contact-sheet.png and out-local/validate.json.")
        raise SystemExit(2)

    spec = args.spec or str(workdir / "deliverable-spec.json")
    manifest = args.manifest or str(workdir / "out-local" / "manifest.json")
    baseline = workdir / "out-local" / "baseline.json"
    build_out = workdir / "out-local" / "build.json"

    run_script(workdir, state, "figma_build", "figma_build_component_set.py",
               ["--spec", spec, "--manifest", manifest, "--file-key", args.file_key,
                "--parent-id", args.parent_id, "--helper", args.helper,
                "--baseline-out", baseline, "--out", build_out]
               + (["--page-id", args.page_id] if args.page_id else []),
               ["out-local/build.json"], args.resume)

    build = json.loads(build_out.read_text(encoding="utf-8"))
    set_id = build.get("setId")
    if not set_id:
        raise SystemExit("build report has no setId")

    audit_args = ["--spec", spec, "--manifest", manifest, "--component-set-id", set_id,
                  "--file-key", args.file_key, "--helper", args.helper,
                  "--baseline", baseline, "--out", workdir / "out-local" / "audit.json"]
    if args.glow_radius:
        glow_out = workdir / "figma-glow.json"
        run_script(workdir, state, "figma_apply_glow", "figma_apply_glow.py",
                   ["--component-set-id", set_id, "--file-key", args.file_key, "--helper", args.helper,
                    "--radius", args.glow_radius, "--color", args.glow_color,
                    "--opacity", args.glow_opacity, "--spread", args.glow_spread,
                    "--out", glow_out],
                   ["figma-glow.json"], args.resume)
        audit_args += ["--glow-json", glow_out]

    run_script(workdir, state, "figma_audit", "figma_audit.py", audit_args,
               ["out-local/audit.json"], args.resume)
    print("handoff done; componentSetId =", set_id)


def cmd_status(args):
    workdir = Path(args.workdir).expanduser()
    state = load_state(workdir)
    for name, info in state.get("steps", {}).items():
        print(f"{name}: {info.get('status')}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_local = sub.add_parser("local", help="Stage 1: local generation, validation, previews")
    p_local.add_argument("--workdir", required=True)
    p_local.add_argument("--psd")
    p_local.add_argument("--spec")
    p_local.add_argument("--plan")
    p_local.add_argument("--golden")
    p_local.add_argument("--translations")
    p_local.add_argument("--compose")
    p_local.add_argument("--mivo-helper")
    p_local.add_argument("--mivo-cmd")
    p_local.add_argument("--mivo-concurrency", type=int, default=3)
    p_local.add_argument("--style-notes", default="")
    p_local.add_argument("--negative", action="append", default=[])
    p_local.add_argument("--resume", action="store_true")
    p_local.set_defaults(func=cmd_local)

    p_handoff = sub.add_parser("handoff", help="Stage 2: Figma write + audit (needs --confirm)")
    p_handoff.add_argument("--workdir", required=True)
    p_handoff.add_argument("--spec")
    p_handoff.add_argument("--manifest")
    p_handoff.add_argument("--file-key", required=True)
    p_handoff.add_argument("--parent-id", required=True)
    p_handoff.add_argument("--page-id")
    p_handoff.add_argument("--helper", required=True)
    p_handoff.add_argument("--confirm", action="store_true")
    p_handoff.add_argument("--glow-radius", type=float, default=None,
                           help="If set, apply Figma drop-shadow glow (figma_apply_glow.py) before audit")
    p_handoff.add_argument("--glow-color", default="FEFDD9")
    p_handoff.add_argument("--glow-opacity", type=float, default=79.0)
    p_handoff.add_argument("--glow-spread", type=float, default=0.0)
    p_handoff.add_argument("--resume", action="store_true")
    p_handoff.set_defaults(func=cmd_handoff)

    p_status = sub.add_parser("status", help="Print pipeline state")
    p_status.add_argument("--workdir", required=True)
    p_status.set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

