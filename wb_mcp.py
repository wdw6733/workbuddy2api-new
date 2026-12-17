# -*- coding: utf-8 -*-
"""wb_mcp.py — MCP（Streamable HTTP / JSON-RPC 2.0）端点。

借鉴 misakano7545/workbuddy2api-panel：agent 配一行就能拿到生图/生视频工具。
工具调用转发到本网关自己的 /v1 媒体接口（loopback，带调用方的 Authorization），
记账/选号/限流与直连 HTTP 走同一条路径，不另开后门。
"""
import json
import urllib.error
import urllib.request

TOOLS = [
    {"name": "generate_image", "description": "文生图，返回图片直链",
     "inputSchema": {"type": "object", "properties": {
         "prompt": {"type": "string"}, "model": {"type": "string"},
         "size": {"type": "string"}}, "required": ["prompt"]}},
    {"name": "generate_video", "description": "提交生视频任务，返回 task_id（异步）",
     "inputSchema": {"type": "object", "properties": {
         "prompt": {"type": "string"}, "model": {"type": "string"},
         "seconds": {"type": "number"}, "aspect_ratio": {"type": "string"},
         "image": {"type": "string"}}, "required": ["prompt"]}},
    {"name": "get_video_task", "description": "查生视频任务状态，出片后含成品直链",
     "inputSchema": {"type": "object", "properties": {
         "task_id": {"type": "string"}}, "required": ["task_id"]}},
    {"name": "list_media_models", "description": "列出媒体模型",
     "inputSchema": {"type": "object", "properties": {}}},
]


def _call(base, auth, method, path, payload=None):
    req = urllib.request.Request(
        base + path,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={"Content-Type": "application/json",
                 **({"Authorization": auth} if auth else {})},
        method=method)
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise RuntimeError("HTTP %d: %s" % (exc.code, body[:500]))


def handle(payload, base, auth):
    """payload: JSON-RPC 请求 dict。返回响应 dict（通知返回 None）。"""
    method = payload.get("method")
    rid = payload.get("id")
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        result = {"protocolVersion": "2025-03-26",
                  "capabilities": {"tools": {}},
                  "serverInfo": {"name": "workbuddy2api", "version": "1.0"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = payload.get("params") or {}
        name, args = params.get("name"), params.get("arguments") or {}
        try:
            if name == "generate_image":
                out = _call(base, auth, "POST", "/v1/images/generations", args)
            elif name == "generate_video":
                out = _call(base, auth, "POST", "/v1/videos", args)
            elif name == "get_video_task":
                out = _call(base, auth, "GET",
                            "/v1/videos/%s" % args.get("task_id", ""))
            elif name == "list_media_models":
                out = _call(base, auth, "GET", "/v1/models")
            else:
                raise RuntimeError("unknown tool: %s" % name)
            result = {"content": [{"type": "text",
                                   "text": json.dumps(out, ensure_ascii=False)}]}
        except Exception as exc:
            result = {"content": [{"type": "text", "text": str(exc)}],
                      "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": rid,
                "error": {"code": -32601, "message": "method not found"}}
    return {"jsonrpc": "2.0", "id": rid, "result": result}
