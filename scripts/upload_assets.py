#!/usr/bin/env python3
"""Upload local images into existing Figma nodes via MCP upload_assets.

Features: content-hash cache (skip duplicates), batching (<= 60 slots per call),
retry with backoff, optional crop (alpha bbox), and a JSON report."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import time
import urllib.request
from pathlib import Path

from PIL import Image

import _figma_common as fc


def content_hash(path, crop=None):
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    if crop:
        h.update(("crop:" + ",".join(str(v) for v in crop)).encode())
    return h.hexdigest()


def load_items(path):
    data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("items") or data.get("uploads") or []
    if not isinstance(data, list):
        raise SystemExit("upload map must be a list or {items: [...]}")
    return data


def post_png(url, data, retries, backoff):
    last = None
    for attempt in range(max(1, retries)):
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Content-Type", "image/png")
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                body = resp.read().decode("utf-8", "ignore")
            try:
                parsed = json.loads(body)
            except Exception:
                parsed = {}
            if parsed.get("success") or '"success":true' in body.replace(" ", ""):
                return True, parsed.get("imageHash") or "", body[:200]
            last = body[:200]
        except Exception as exc:
            last = str(exc)
        time.sleep(backoff * (1.5 ** attempt))
    return False, "", last or "failed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file-key", required=True)
    parser.add_argument("--helper", required=True, help="Path to figma_mcp helper module")
    parser.add_argument("--map", required=True, help="JSON list: [{nodeId, file, crop?, name?}]")
    parser.add_argument("--out", required=True, help="Report JSON path")
    parser.add_argument("--page-id", help="currentPageId for upload_assets")
    parser.add_argument("--cache", help="Upload cache JSON (content hash -> imageHash)")
    parser.add_argument("--max-per-call", type=int, default=40, help="Slots per upload_assets call (<=60)")
    parser.add_argument("--retries", type=int, default=4)
    parser.add_argument("--backoff", type=float, default=1.5)
    parser.add_argument("--sleep", type=float, default=0.25)
    parser.add_argument("--scale-mode", default="FILL", choices=["FILL", "FIT", "TILE"])
    args = parser.parse_args()

    helper = fc.load_helper(args.helper)
    session = helper.session_id()
    if not session:
        raise SystemExit("helper has no figma sessionId")

    items = load_items(args.map)
    cache_path = Path(args.cache).expanduser() if args.cache else None
    cache = {"uploads": {}}
    if cache_path and cache_path.is_file():
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        cache.setdefault("uploads", {})

    results = []
    pending = []
    for item in items:
        node_id = item.get("nodeId") or item.get("node_id")
        path = item.get("file")
        if not node_id or not path:
            results.append({"ok": False, "error": "item needs nodeId and file", "item": item})
            continue
        p = Path(path).expanduser()
        if not p.is_file():
            results.append({"ok": False, "nodeId": node_id, "error": f"file not found: {p}"})
            continue
        crop = item.get("crop")
        h = content_hash(p, crop)
        key = h + "|" + str(node_id)
        if key in cache["uploads"] and cache["uploads"][key].get("imageHash"):
            results.append({"ok": True, "nodeId": node_id, "skipped": True,
                            "imageHash": cache["uploads"][key]["imageHash"], "hash": h})
            continue
        pending.append({"nodeId": node_id, "file": str(p), "crop": crop, "hash": h, "key": key,
                        "name": item.get("name")})

    per_call = max(1, min(60, args.max_per_call))
    for start in range(0, len(pending), per_call):
        batch = pending[start:start + per_call]
        node_ids = [b["nodeId"] for b in batch]
        call_args = {
            "fileKey": args.file_key,
            "count": len(node_ids),
            "nodeIds": node_ids,
            "scaleMode": args.scale_mode,
            "sessionId": session,
        }
        if args.page_id:
            call_args["currentPageId"] = args.page_id
        resp = fc.call_tool_json(helper, "upload_assets", call_args)
        uploads = resp.get("uploads") or []
        by_target = {u.get("targetNodeId"): u.get("submitUrl") for u in uploads}
        for b in batch:
            url = by_target.get(b["nodeId"])
            if not url:
                results.append({"ok": False, "nodeId": b["nodeId"], "error": "no upload slot"})
                continue
            img = Image.open(b["file"]).convert("RGBA")
            if b["crop"]:
                c = b["crop"]
                img = img.crop((int(c[0]), int(c[1]), int(c[2]), int(c[3])))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            ok, image_hash, detail = post_png(url, buf.getvalue(), args.retries, args.backoff)
            if ok:
                cache["uploads"][b["key"]] = {"imageHash": image_hash, "ts": time.time()}
            results.append({"ok": ok, "nodeId": b["nodeId"], "hash": b["hash"],
                            "imageHash": image_hash, "detail": detail if not ok else None})
            time.sleep(args.sleep)

    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")

    uploaded = [r for r in results if r.get("ok") and not r.get("skipped")]
    skipped = [r for r in results if r.get("skipped")]
    failed = [r for r in results if not r.get("ok")]
    report = {
        "ok": len(failed) == 0,
        "total": len(items),
        "uploaded": len(uploaded),
        "skipped": len(skipped),
        "failed": failed,
        "results": results,
    }
    out_path = Path(args.out).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "total": report["total"], "uploaded": len(uploaded),
                      "skipped": len(skipped), "failed": len(failed)}, ensure_ascii=False))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

