"""Shared helpers for Figma scripts: load the host's figma_mcp helper, call tools, parse JSON."""

from __future__ import annotations

import importlib.util
import json


def load_helper(path):
    spec = importlib.util.spec_from_file_location("figma_mcp_helper", str(path))
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load helper module: {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def content_text(resp):
    if isinstance(resp, str):
        return resp
    if isinstance(resp, list):
        parts = [content_text(x) for x in resp]
        return "".join(parts)
    if isinstance(resp, dict):
        if resp.get("type") == "text" and "text" in resp:
            return resp["text"]
        if "content" in resp:
            return content_text(resp["content"])
        if "result" in resp:
            return content_text(resp["result"])
        return json.dumps(resp, ensure_ascii=False)
    return str(resp)


def call_tool_json(helper, name, args):
    res = helper.call_tool(name, args)
    text = content_text(res).strip()
    try:
        return json.loads(text)
    except Exception:
        return {"raw": text}


def call_use_figma(helper, file_key, session, code, description="figma script", skill_names=None):
    args = {"fileKey": file_key, "code": code, "description": description, "sessionId": session}
    if skill_names:
        args["skillNames"] = skill_names
    return call_tool_json(helper, "use_figma", args)


def page_inventory_js():
    return (
        "const pages = figma.root.children.map(p => ({id: p.id, name: p.name, "
        "children: p.children.map(c => ({id: c.id, name: c.name, type: c.type}))})); "
        "return pages;"
    )

