#!/usr/bin/env python3
"""Regenerate cordis.patch.yml from server.py.

The bundle patch cannot rely on a relative path: the host spawns the MCP child
process with its own working directory (verified: the profile directory), not
the package directory, so `./server.py` never resolves. Embedding the source as
a compressed, base64 payload inside a `python -c` argument makes the bridge
independent of the working directory on every machine.

Usage:  python scripts/embed.py      (rewrite ..\\cordis.patch.yml in place)
"""

from pathlib import Path
import base64
import textwrap
import zlib

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "server.py"
PATCH = ROOT / "cordis.patch.yml"

PAYLOAD = base64.b64encode(zlib.compress(SERVER.read_bytes(), 9)).decode("ascii")

LAUNCHER = (
    "import base64,zlib;"
    "exec(zlib.decompress(base64.b64decode('" + PAYLOAD + "')))"
)

TEMPLATE = """\
# douyin-open-cli MCP bridge.
#
# serverName 必须是全局唯一：同一 profile 里再插一条同名的 dsh-mcp-client 会直接报错。
#
# 这里不引用 './server.py'：宿主启动 MCP 子进程时的工作目录是 profile 目录而不是本包
# 目录（实测 cwd = %USERPROFILE%\\.dsh\\profiles\\<profile>），相对路径会让 python
# 立刻退出。所以 server.py 的源码以 zlib+base64 内联在 -c 参数里，与工作目录无关。
# 改 server.py 之后请重新运行 scripts/embed.py 生成本文件。
- insert:
    - id: douyin-mcp
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: douyin
        transport: stdio
        command: python
        args:
          - '-u'
          - '-c'
          - |-
{launcher}
        failOnStartupError: false
        startupTimeoutMs: 20000
        toolCallTimeoutMs: 150000
"""

PATCH.write_text(
    TEMPLATE.format(launcher=textwrap.indent(LAUNCHER, " " * 12)),
    encoding="utf-8",
)

print(f"server.py {SERVER.stat().st_size} bytes -> payload {len(PAYLOAD)} chars")
print(f"written {PATCH} ({PATCH.stat().st_size} bytes)")
