#!/usr/bin/env python3
"""Batch Figma screenshots via MCP get_screenshot with curl download + 202 backoff.

For layout / hierarchy checks only; pixel checks should use 2x exports or original assets."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import _figma_common as fc

_MCP_LOCK = threading.Lock()


def load_tasks(args):
    tasks = []
    if args.tasks:
        data = json.loads(Path(args.tasks).expanduser().read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("tasks") or data.get("nodes") or []
        for item in data:
            tasks.append({"nodeId": item["nodeId"], "out": item["out"],
                          "maxDimension": item.get("maxDimension", args.max_dim)})
    for item in args.node or []:
        if "=" not in item:
            raise SystemExit("--node must be NODE_ID=out.png")
        nid, outp = item.split("=", 1)
        tasks.append({"nodeId": nid.strip(), "out": outp.strip(), "maxDimension": args.max_dim})
    return tasks


def download(url, out_path, retries=10, backoff=1.0):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(max(1, retries)):
        proc = subprocess.run(
            ["curl", "-sS", "-o", str(out_path), "-w", "%{http_code}", url],
            capture_output=True, text=True, timeout=180,
        )
        code = (proc.stdout or "").strip()
        if code == "200" and out_path.exists() and out_path.stat().st_size > 0:
            return True, code
        if code in ("202", "429", "500", "502", "503", "504") or code == "":
            time.sleep(backoff * (1.5 ** attempt))
            continue
        return False, code or (proc.stderr or "curl failed")[:200]
    return False, "retries exhausted"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file-key", required=True)
    parser.add_argument("--helper", required=True)
    parser.add_argument("--out", required=True, help="Report JSON path")
    parser.add_argument("--tasks", help="JSON list: [{nodeId, out, maxDimension?}]")
    parser.add_argument("--node", action="append", default=[], help="NODE_ID=out.png (repeatable)")
    parser.add_argument("--max-dim", type=int, default=2000)
    parser.add_argument("--concurrency", type=int, default=3, help="Parallel download workers (MCP calls stay serialized)")
    parser.add_argument("--retries", type=int, default=10)
    parser.add_argument("--backoff", type=float, default=1.0)
    args = parser.parse_args()

    helper = fc.load_helper(args.helper)
    session = helper.session_id()
    if not session:
        raise SystemExit("helper has no figma sessionId")

    tasks = load_tasks(args)
    if not tasks:
        raise SystemExit("no screenshot tasks (use --tasks or --node)")

    def run_one(task):
        try:
            with _MCP_LOCK:
                res = helper.call_tool("get_screenshot", {
                    "fileKey": args.file_key, "nodeId": task["nodeId"],
                    "sessionId": session, "maxDimension": task["maxDimension"],
                })
            meta = None
            content = None
            if isinstance(res, dict):
                result = res.get("result")
                result_content = result.get("content") if isinstance(result, dict) else result
                content = result_content or res.get("content")
            for item in (content or []):
                if isinstance(item, dict) and item.get("type") == "text":
                    try:
                        cand = json.loads(item.get("text", ""))
                        if isinstance(cand, dict) and cand.get("image_url"):
                            meta = cand
                            break
                    except Exception:
                        continue
            if meta is None:
                text = fc.content_text(res).strip()
                meta = json.loads(text)
            url = meta.get("image_url")
            if not url:
                return {"ok": False, "nodeId": task["nodeId"], "out": task["out"], "error": "no image_url"}
            ok, code = download(url, task["out"], args.retries, args.backoff)
            return {"ok": ok, "nodeId": task["nodeId"], "out": task["out"],
                    "width": meta.get("width"), "height": meta.get("height"), "http": code}
        except Exception as exc:
            return {"ok": False, "nodeId": task["nodeId"], "out": task["out"], "error": str(exc)}

    results = []
    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        for res in pool.map(run_one, tasks):
            results.append(res)

    failed = [r for r in results if not r.get("ok")]
    report = {"ok": len(failed) == 0, "total": len(tasks), "results": results}
    out_path = Path(args.out).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "total": len(tasks), "failed": len(failed)}, ensure_ascii=False))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

