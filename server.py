#!/usr/bin/env python3
"""douyin-open-cli 的 MCP (stdio) 封装。

把本机已登录的 douyin-open-cli 暴露成 mcp__douyin__* 工具，
供 DSH / Claude Code / Codex / Cursor 等 harness 直接调用。

协议：MCP stdio，JSON-RPC 2.0，一行一条消息。仅依赖标准库。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

SERVER_NAME = "douyin-open-cli-mcp"
SERVER_VERSION = "1.0.0"
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_CHARS = int(os.environ.get("DY_MCP_MAX_CHARS", "60000"))
TIMEOUT = int(os.environ.get("DY_MCP_TIMEOUT", "120"))

DEFAULT_EXE = os.path.expandvars(
    r"%LOCALAPPDATA%\douyin-open-cli\bin\douyin-open-cli.exe"
)


def log(msg: str) -> None:
    """stderr 只用于日志，stdout 是协议通道。"""
    try:
        sys.stderr.write(f"[douyin-mcp] {msg}\n")
        sys.stderr.flush()
    except Exception:
        pass


def find_cli() -> str:
    cand = os.environ.get("DOUYIN_CLI_PATH")
    if cand and os.path.isfile(cand):
        return cand
    if os.path.isfile(DEFAULT_EXE):
        return DEFAULT_EXE
    for name in ("douyin-open-cli.exe", "douyin-open-cli"):
        hit = shutil.which(name)
        if hit:
            return hit
    raise RuntimeError(
        "找不到 douyin-open-cli，可设环境变量 DOUYIN_CLI_PATH 指向可执行文件"
    )


def run_cli(args: list[str], timeout: int = TIMEOUT) -> tuple[int, str, str]:
    exe = find_cli()
    proc = subprocess.run(
        [exe, *args],
        capture_output=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def truncate(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    return text[:MAX_CHARS] + f"\n…[截断，原始 {len(text)} 字符]"


def cli_json(args: list[str]) -> str:
    code, out, err = run_cli(args)
    out = (out or "").strip()
    if code != 0:
        detail = (err or out or "").strip()
        return json.dumps(
            {"ok": False, "exit_code": code, "cmd": args, "error": detail[:4000]},
            ensure_ascii=False,
        )
    if not out:
        return json.dumps({"ok": True, "empty": True, "cmd": args}, ensure_ascii=False)
    try:
        json.loads(out)
    except Exception:
        return json.dumps({"ok": True, "raw": out[:4000]}, ensure_ascii=False)
    return truncate(out)


# ---------------------------------------------------------------- tools

TOOLS = [
    {
        "name": "dy_profile",
        "description": "读取当前扫码授权的抖音账号资料（昵称、OpenUid、粉丝数、作品数、签名）。用来确认登录的是谁。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "dy_auth_status",
        "description": "查看 douyin-open-cli 的登录状态与授权有效期。过期需要用户本人在终端执行 douyin-open-cli auth login 扫码。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "dy_favorites",
        "description": "列出当前账号『收藏的视频』。返回 item_id、标题、作者、点赞数、收藏时间与下一页 Cursor（用 --max-time 语义传 max_time 继续翻页）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "count": {"type": "integer", "minimum": 1, "maximum": 30, "default": 20, "description": "每页条数 1-30"},
                "max_time": {"type": "integer", "description": "排他上界，微秒时间戳；翻页时用上一页返回的 Cursor"},
                "min_time": {"type": "integer", "description": "包含下界，微秒时间戳"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "dy_search_video",
        "description": "按关键词搜索抖音视频（V3）。返回 item_id/标题/作者/点赞/封面/链接；翻页需带上一页的 cursor 与 search_id。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "搜索关键词"},
                "count": {"type": "integer", "minimum": 1, "maximum": 20, "default": 10},
                "sort_type": {"type": "integer", "enum": [0, 1, 2], "description": "0=相关度 1=点赞 2=最新", "default": 0},
                "publish_time": {"type": "integer", "enum": [0, 1, 7, 180], "description": "0=不限 1=一天 7=七天 180=半年", "default": 0},
                "cursor": {"type": "integer", "description": "上一页返回的 cursor"},
                "search_id": {"type": "string", "description": "首页返回的 search_id，翻页必填"},
            },
            "required": ["keyword"],
            "additionalProperties": False,
        },
    },
    {
        "name": "dy_video_get",
        "description": "取单条视频详情：标题、文案、发布时间、是否已收藏/已点赞、作者 OpenUid。",
        "inputSchema": {
            "type": "object",
            "properties": {"video_id": {"type": "string", "description": "数字 item_id"}},
            "required": ["video_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "dy_video_text",
        "description": "取单条视频的文字稿（官方 ASR 口播 + 部分画面描述），用于『听懂这条视频在说什么』。",
        "inputSchema": {
            "type": "object",
            "properties": {"video_id": {"type": "string", "description": "数字 item_id"}},
            "required": ["video_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "dy_comments",
        "description": "分页读取某条视频的评论（原文、点赞数、作者昵称、时间），用于判断真实口碑。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_id": {"type": "string"},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
                "page_token": {"type": "string", "description": "数字分页游标，默认 0"},
            },
            "required": ["video_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "dy_history",
        "description": "读本人的观看/直播/评论/搜索历史记录（只能读自己账号）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["video", "live", "comment", "search"], "default": "video"},
                "count": {"type": "integer", "minimum": 1, "maximum": 30, "default": 20},
                "max_time": {"type": "integer", "description": "翻页游标，用上一页 Cursor"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "dy_shortlink",
        "description": "把 v.douyin.com 分享短链解析成真实视频链接与 item_id，不跟随跳转。",
        "inputSchema": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "分享短链或含短链的整段分享文案"}},
            "required": ["url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "dy_cli",
        "description": "透传：直接执行 douyin-open-cli 的任意子命令（不含可执行的二进制名）。例：[\"user\",\"likes\",\"--count\",\"20\"]。写操作需自行加 --yes。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "args": {"type": "array", "items": {"type": "string"}, "description": "argv 数组，例如 [\"video\",\"list\",\"--count\",\"5\"]"}
            },
            "required": ["args"],
            "additionalProperties": False,
        },
    },
]


def tool_profile(_: dict) -> str:
    return cli_json(["user", "profile", "--output", "json"])


def tool_auth_status(_: dict) -> str:
    return cli_json(["auth", "status", "--output", "json"])


def opt(args: list[str], flag: str, value) -> None:
    if value is None or value == "":
        return
    args += [flag, str(value)]


def tool_favorites(a: dict) -> str:
    args = ["user", "favorites", "--output", "json"]
    opt(args, "--count", a.get("count", 20))
    opt(args, "--max-time", a.get("max_time"))
    opt(args, "--min-time", a.get("min_time"))
    return cli_json(args)


def tool_search_video(a: dict) -> str:
    args = ["search", "video", "--output", "json"]
    opt(args, "--keyword", a.get("keyword"))
    opt(args, "--count", a.get("count", 10))
    opt(args, "--sort-type", a.get("sort_type"))
    opt(args, "--publish-time", a.get("publish_time"))
    opt(args, "--cursor", a.get("cursor"))
    opt(args, "--search-id", a.get("search_id"))
    return cli_json(args)


def tool_video_get(a: dict) -> str:
    return cli_json(["video", "get", "--output", "json", "--video-id", str(a["video_id"])])


def tool_video_text(a: dict) -> str:
    return cli_json(["video", "text", "--output", "json", "--video-id", str(a["video_id"])])


def tool_comments(a: dict) -> str:
    args = ["comment", "list", "--output", "json", "--video-id", str(a["video_id"])]
    opt(args, "--page-size", a.get("page_size", 20))
    opt(args, "--page-token", a.get("page_token"))
    return cli_json(args)


def tool_history(a: dict) -> str:
    kind = a.get("kind", "video")
    args = ["history", kind, "--output", "json"]
    opt(args, "--count", a.get("count", 20))
    opt(args, "--max-time", a.get("max_time"))
    return cli_json(args)


def tool_shortlink(a: dict) -> str:
    import re

    text = str(a.get("url", ""))
    m = re.search(r"https?://[^\s\u4e00-\u9fff]+", text)
    url = m.group(0).rstrip("，。、)）") if m else text.strip()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_args, **_kwargs):  # noqa: D401
            return None

    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=20) as resp:
            location = resp.headers.get("Location") or ""
            code = resp.status
    except urllib.error.HTTPError as exc:
        location = exc.headers.get("Location") or ""
        code = exc.code
    except Exception as exc:
        return json.dumps({"ok": False, "error": str(exc), "input": url}, ensure_ascii=False)

    ids = re.findall(r"/(?:share/)?video/(\d+)", location)
    return json.dumps(
        {"ok": True, "status": code, "location": location, "video_id": ids[0] if ids else None},
        ensure_ascii=False,
    )


def tool_cli(a: dict) -> str:
    args = a.get("args") or []
    if isinstance(args, str):
        args = args.split()
    if not isinstance(args, list) or not all(isinstance(x, str) for x in args):
        return json.dumps({"ok": False, "error": "args 必须是字符串数组"}, ensure_ascii=False)
    if args and "output" not in args and args[0] not in {"auth", "self", "help"}:
        args = [*args, "--output", "json"]
    return cli_json(args)


HANDLERS = {
    "dy_profile": tool_profile,
    "dy_auth_status": tool_auth_status,
    "dy_favorites": tool_favorites,
    "dy_search_video": tool_search_video,
    "dy_video_get": tool_video_get,
    "dy_video_text": tool_video_text,
    "dy_comments": tool_comments,
    "dy_history": tool_history,
    "dy_shortlink": tool_shortlink,
    "dy_cli": tool_cli,
}


# ---------------------------------------------------------------- rpc

def send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def reply(mid, result: dict) -> None:
    send({"jsonrpc": "2.0", "id": mid, "result": result})


def fail(mid, code: int, message: str) -> None:
    send({"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}})


def handle(msg: dict) -> None:
    method = msg.get("method")
    mid = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        want = params.get("protocolVersion")
        proto = want if want in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
        reply(
            mid,
            {
                "protocolVersion": proto,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": (
                    "使用 douyin-open-cli 读取当前扫码授权账号的数据。"
                    "查询类工具返回值可能较大，先取小 count 再翻页。"
                ),
            },
        )
        return

    if method in ("notifications/initialized", "initialized"):
        return

    if method == "ping":
        reply(mid, {})
        return

    if method == "tools/list":
        reply(mid, {"tools": TOOLS})
        return

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        handler = HANDLERS.get(name)
        if handler is None:
            reply(
                mid,
                {"content": [{"type": "text", "text": f"未知工具: {name}"}], "isError": True},
            )
            return
        try:
            text = handler(args)
            reply(mid, {"content": [{"type": "text", "text": text}], "isError": False})
        except subprocess.TimeoutExpired:
            reply(
                mid,
                {"content": [{"type": "text", "text": f"CLI 超时（>{TIMEOUT}s）"}], "isError": True},
            )
        except Exception as exc:  # noqa: BLE001
            reply(
                mid,
                {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True},
            )
        return

    if method in ("shutdown", "exit"):
        reply(mid, {})
        raise SystemExit(0)

    if mid is not None:
        fail(mid, -32601, f"Method not found: {method}")


def main() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    log(f"started, cli={find_cli() if _safe_cli() else 'NOT FOUND'}")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            log("bad json line")
            continue
        try:
            handle(msg)
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001
            log(f"handle error: {exc}")


def _safe_cli() -> bool:
    try:
        find_cli()
        return True
    except Exception:
        return False


if __name__ == "__main__":
    main()
