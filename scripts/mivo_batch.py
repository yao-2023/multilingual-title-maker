#!/usr/bin/env python3
"""Submit Mivo title generations for all languages in parallel with a persistent cache.

Cache key = code + promptSha256 + referenceSha256. A pending invocation is never resubmitted
blindly: its invocationId is recorded and polled on the next run.

Two transports:
  --helper mivo_helper.py : module exposing submit(item) -> dict and poll(invocation_id) -> dict
                            submit returns {"status": "done|pending|failed", "invocationId": str?, "output": path?}
                            poll returns {"status": "pending|done|failed", "output": path?}
  --runner-cmd '...'      : sync command per language with placeholders {prompt_file} {reference} {out} {code}
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def load_module(path):
    spec = importlib.util.spec_from_file_location("mivo_helper", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cache_key(item):
    return (item["code"] + ":" + item["promptSha256"][:16] + ":" + item["referenceSha256"][:10])


def run_runner_cmd(cmd, item, timeout):
    prompt_file = Path(tempfile.mkdtemp(prefix="mivo-prompt-")) / (item["code"] + ".txt")
    prompt_file.write_text(item["prompt"], encoding="utf-8")
    out_path = Path(item["out"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = (cmd.replace("{prompt_file}", str(prompt_file))
               .replace("{reference}", str(item["reference"]))
               .replace("{out}", str(out_path))
               .replace("{code}", item["code"]))
    env = dict(os.environ)
    env.update({"MIVO_CODE": item["code"], "MIVO_PROMPT": item["prompt"],
                "MIVO_REFERENCE": item["reference"], "MIVO_OUT": str(out_path)})
    try:
        proc = subprocess.run(text, shell=True, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return {"status": "unknown", "error": "timeout"}
    if proc.returncode == 0 and out_path.is_file():
        return {"status": "done", "output": str(out_path)}
    return {"status": "failed", "error": (proc.stderr or proc.stdout or "")[-300:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompts", required=True, help="prompts.json from mivo_prompt_builder.py")
    parser.add_argument("--out", required=True, help="Output dir for <CODE>.png")
    parser.add_argument("--helper", help="Path to mivo helper module")
    parser.add_argument("--runner-cmd", help="Sync runner command template")
    parser.add_argument("--cache", help="Cache JSON path (default: <out>/mivo-cache.json)")
    parser.add_argument("--concurrency", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--max-polls", type=int, default=20)
    parser.add_argument("--poll-interval", type=float, default=5.0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="Ignore cache and resubmit")
    args = parser.parse_args()

    if not args.helper and not args.runner_cmd:
        raise SystemExit("provide --helper or --runner-cmd")
    helper = load_module(args.helper) if args.helper else None

    prompts = json.loads(Path(args.prompts).expanduser().read_text(encoding="utf-8"))
    items = prompts.get("items") or []
    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_path = Path(args.cache).expanduser() if args.cache else out_dir / "mivo-cache.json"
    cache = {"entries": {}}
    if cache_path.is_file():
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        cache.setdefault("entries", {})

    def save_cache():
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")

    def finalize_output(item, output):
        target = out_dir / (item["code"] + ".png")
        if output and Path(output).expanduser().is_file() and Path(output).expanduser().resolve() != target.resolve():
            shutil.copyfile(Path(output).expanduser(), target)
        return str(target)

    def process(item):
        item = dict(item)
        item["out"] = str(out_dir / (item["code"] + ".png"))
        key = cache_key(item)
        entry = cache["entries"].get(key) or {}
        if not args.force and entry.get("status") == "done":
            out = Path(entry.get("output") or item["out"])
            if out.is_file():
                return {"code": item["code"], "key": key, "status": "done", "skipped": True, "output": str(out)}
        if args.dry_run:
            return {"code": item["code"], "key": key, "status": "dry-run",
                    "action": "poll" if entry.get("status") == "pending" else "submit"}

        # resume a pending invocation without resubmitting
        if entry.get("status") == "pending" and entry.get("invocationId") and helper is not None and hasattr(helper, "poll"):
            inv = entry["invocationId"]
            for _ in range(args.max_polls):
                res = helper.poll(inv)
                st = res.get("status", "pending")
                if st == "done":
                    output = finalize_output(item, res.get("output"))
                    cache["entries"][key] = {"status": "done", "invocationId": inv, "output": output, "ts": time.time()}
                    save_cache()
                    return {"code": item["code"], "key": key, "status": "done", "output": output, "resumed": True}
                if st == "failed":
                    cache["entries"][key] = {"status": "failed", "invocationId": inv, "error": res.get("error"), "ts": time.time()}
                    save_cache()
                    return {"code": item["code"], "key": key, "status": "failed", "error": res.get("error")}
                time.sleep(args.poll_interval)
            return {"code": item["code"], "key": key, "status": "pending", "invocationId": inv}

        # submit
        if helper is not None:
            res = helper.submit(item)
        else:
            res = run_runner_cmd(args.runner_cmd, item, args.timeout)
        st = res.get("status", "failed")
        inv = res.get("invocationId") or res.get("invocation_id")
        if st == "done":
            output = finalize_output(item, res.get("output"))
            cache["entries"][key] = {"status": "done", "invocationId": inv, "output": output, "ts": time.time()}
            save_cache()
            return {"code": item["code"], "key": key, "status": "done", "output": output}
        if st in ("pending", "unknown"):
            cache["entries"][key] = {"status": "pending", "invocationId": inv, "ts": time.time()}
            save_cache()
            return {"code": item["code"], "key": key, "status": "pending", "invocationId": inv}
        cache["entries"][key] = {"status": "failed", "invocationId": inv, "error": res.get("error"), "ts": time.time()}
        save_cache()
        return {"code": item["code"], "key": key, "status": "failed", "error": res.get("error")}

    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        results = list(pool.map(process, items))

    done = [r for r in results if r.get("status") == "done" and not r.get("skipped")]
    skipped = [r for r in results if r.get("skipped")]
    pending = [r for r in results if r.get("status") in ("pending", "unknown", "dry-run")]
    failed = [r for r in results if r.get("status") == "failed"]
    report = {
        "ok": len(failed) == 0 and len(pending) == 0,
        "total": len(items),
        "done": len(done),
        "skipped": len(skipped),
        "pending": len(pending),
        "failed": len(failed),
        "results": results,
    }
    (out_dir / "mivo-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("ok", "total", "done", "skipped", "pending", "failed")}, ensure_ascii=False))
    if failed or pending:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

