# dsh-plugin-douyin

把抖音开放平台官方 CLI（[`douyin-open-cli`](https://open.douyin.com)）接进 DeepSeek Harness，让 agent 用 10 个工具读你自己的抖音数据。

## 它给你什么

| 工具 | 作用 |
| --- | --- |
| `mcp__douyin__dy_profile` | 当前授权账号资料 |
| `mcp__douyin__dy_auth_status` | 登录状态 / 到期时间 / 已授权 scope |
| `mcp__douyin__dy_favorites` | 收藏列表（微秒游标翻页） |
| `mcp__douyin__dy_search_video` | 关键词搜视频（相关度/点赞/最新） |
| `mcp__douyin__dy_video_get` | 单条视频详情 |
| `mcp__douyin__dy_video_text` | 官方 ASR 文字稿 |
| `mcp__douyin__dy_comments` | 评论分页 |
| `mcp__douyin__dy_history` | 观看/直播/评论/搜索历史 |
| `mcp__douyin__dy_shortlink` | `v.douyin.com` 短链 → item_id |
| `mcp__douyin__dy_cli` | 任意子命令透传 |

## 前置条件

1. **Python 3.10+ 在 PATH 里**（`python --version` 能跑）。MCP server 只用标准库，不装任何依赖。
2. **装好官方 CLI 并登录**：

   ```bash
   # macOS / Linux
   curl -fsSL https://lf-aihub.douyinpic.com/obj/developer/douyin-open-cli/install.sh | sh
   douyin-open-cli auth login
   ```

   ```powershell
   # Windows
   irm https://lf-aihub.douyinpic.com/obj/developer/douyin-open-cli/install.ps1 | iex
   douyin-open-cli auth login
   ```

   扫码后凭据存在本机（Windows: DPAPI + 注册表），有效期约 6 小时，过期重扫。

## 安装

插件市场里搜 `douyin` 安装，或：

```bash
dsh plugin install dsh-plugin-douyin
```

装完在 **插件 → 已安装** 里能找到 `douyin-mcp` 这一行，可随时开关。

## 路径不对时

`args` 默认是相对本包目录的 `./server.py`。如果宿主从别的工作目录启动进程，直接改成绝对路径：

```yaml
- id: douyin-mcp
  name: '@deepseek-ai/dsh-mcp-client'
  config:
    serverName: douyin
    transport: stdio
    command: python
    args: ['-u', '/absolute/path/to/node_modules/dsh-plugin-douyin/server.py']
```

## 边界

- 只读工具不动账号状态；`dy_cli` 可透传写操作（发视频、发评论），要自己加 `--yes`。
- 数据来源是官方 OpenAPI，受你账号的授权 scope 限制；未授权的接口会返回权限错误而不是伪造数据。
- 不绕过风控、不做爬虫：一次 `auth login` 只覆盖本人的数据。

MIT.
