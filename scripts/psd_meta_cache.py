#!/usr/bin/env python3
"""Cache PSD metadata (inspect_psd build_info) keyed by path + mtime + size.

Avoids re-opening a large PSD on every step. Subcommands: get / status / clear."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path


def load_cache(cache_path):
    p = Path(cache_path).expanduser()
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"version": 1, "entries": {}}


def save_cache(cache_path, cache):
    p = Path(cache_path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")


def stat_key(psd_path):
    st = os.stat(psd_path)
    return str(Path(psd_path).expanduser().resolve()), st.st_mtime, st.st_size


def cmd_get(args):
    psd_path = Path(args.psd).expanduser()
    if not psd_path.is_file():
        raise SystemExit(f"PSD not found: {psd_path}")
    key, mtime, size = stat_key(psd_path)
    cache = load_cache(args.cache)
    entry = cache.get("entries", {}).get(key)
    hit = bool(entry and entry.get("mtime") == mtime and entry.get("size") == size and not args.force)
    if hit:
        info = entry["info"]
    else:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import inspect_psd  # sibling module
        info = inspect_psd.build_info(psd_path)
        cache.setdefault("entries", {})[key] = {
            "mtime": mtime,
            "size": size,
            "cachedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "info": info,
        }
        save_cache(args.cache, cache)
    if args.out:
        out_path = Path(args.out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    summary = info.get("summary") or {}
    print(json.dumps({"cache": "hit" if hit else "miss", "psd": key,
                      "layerCount": summary.get("layerCount"), "out": args.out},
                     ensure_ascii=False))


def cmd_status(args):
    cache = load_cache(args.cache)
    entries = cache.get("entries", {})
    print(f"cache: {args.cache}  entries={len(entries)}")
    for path, entry in entries.items():
        info = entry.get("info") or {}
        summary = info.get("summary") or {}
        print(f"  {path}  size={entry.get('size')}  cachedAt={entry.get('cachedAt')}  "
              f"layers={summary.get('layerCount')}")


def cmd_clear(args):
    cache = load_cache(args.cache)
    if args.psd:
        key = str(Path(args.psd).expanduser().resolve())
        cache.get("entries", {}).pop(key, None)
    else:
        cache = {"version": 1, "entries": {}}
    save_cache(args.cache, cache)
    print("cleared" if not args.psd else f"cleared {args.psd}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_get = sub.add_parser("get", help="Get PSD info from cache or build and store it")
    p_get.add_argument("--psd", required=True)
    p_get.add_argument("--cache", required=True)
    p_get.add_argument("--out", help="Write psd.json here")
    p_get.add_argument("--force", action="store_true", help="Rebuild even on cache hit")
    p_get.set_defaults(func=cmd_get)

    p_status = sub.add_parser("status", help="List cached PSD entries")
    p_status.add_argument("--cache", required=True)
    p_status.set_defaults(func=cmd_status)

    p_clear = sub.add_parser("clear", help="Clear cache (all or one PSD)")
    p_clear.add_argument("--cache", required=True)
    p_clear.add_argument("--psd")
    p_clear.set_defaults(func=cmd_clear)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

