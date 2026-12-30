# claude-code-remote-kit

零第三方依赖的 **Claude Code 远端 Linux 开发实用工具集与实战指南**（MIT License），解决合盖断连、长耗时任务保活、SSH 心跳配置与手机小屏审阅 `git diff` 的高频痛点。

> **独立开源声明**：本项目为独立维护的通用 Linux / `tmux` / `git` 开源脚本与笔记，与 Anthropic 无隶属或官方合作关系。所有脚本均可在任意自有 Linux 服务器、VPS 或云主机上完全离线/独立运行，不接触、不存储任何账号密码或 API Token。

## English Summary

Zero-dependency toolkit (`bash` + Python 3 stdlib) for running **Claude Code** or other terminal coding agents reliably on remote Linux hosts:
- `bin/cc-session.sh` — `tmux` session keep-alive manager (`start`, `attach`, `list`, `logs`, `health`, `stop`) with 50k scrollback and `remain-on-exit`.
- `scripts/mobile_diff.py` — Compact, mobile-screen-friendly `git diff` reviewer (`text` / `markdown` / `json`) with secret-leak, `.env`, lockfile, and large-deletion flags.
- `scripts/ssh_healthcheck.py` — Read-only `~/.ssh/config` auditor for `ServerAliveInterval`, `ControlMaster`, `ControlPersist`, and `IdentitiesOnly`.
- `docs/remote-linux-checklist.md` — Practical setup guide covering `tmux`, SSH multiplexing, and `git worktree` isolation.

## 目录结构

```text
.
├── bin/
│   └── cc-session.sh              # tmux 远端会话保活 / 巡检 / 日志抓取脚本
├── scripts/
│   ├── mobile_diff.py             # 适合手机小屏审阅的 git diff 摘要与风险提示工具
│   └── ssh_healthcheck.py         # 只读体检 ~/.ssh/config 保活与复用参数
├── docs/
│   └── remote-linux-checklist.md  # 远端 Linux 常驻开发与 git worktree 并行实战清单
├── tests/
│   └── test_toolkit.py            # Python 标准库单元测试
├── .github/workflows/ci.yml       # 自动校验 bash 语法与单元测试
└── LICENSE                        # MIT License
```

## 快速开始

### 1. 远端 `tmux` 会话保活（防合盖/切网断连）

```bash
chmod +x bin/cc-session.sh

# 在指定仓库目录启动常驻会话（默认运行 claude，可通过 CC_CMD 替换任意 CLI）
./bin/cc-session.sh start refactor-api /srv/repos/my-project

# 巡检存活状态或只看最近 80 行输出
./bin/cc-session.sh health refactor-api
./bin/cc-session.sh logs refactor-api 80

# 随时重新接管
./bin/cc-session.sh attach refactor-api
```

### 2. 手机小屏友好 `git diff` 摘要与风险提醒

```bash
# 直接检查当前仓库变更（默认 56 列折行，自动标出 .env / 疑似密钥 / 大段删除）
python3 scripts/mobile_diff.py --width 52

# 检查暂存区并生成 Markdown 审阅卡片
python3 scripts/mobile_diff.py --staged --format markdown

# 从管道读取任意 diff
git diff HEAD~1..HEAD | python3 scripts/mobile_diff.py --stdin
```

### 3. 本机 SSH 保活配置体检（只读）

```bash
python3 scripts/ssh_healthcheck.py --host devbox
python3 scripts/ssh_healthcheck.py --host devbox --snippet
```

### 4. 运行单元测试

```bash
python3 -m unittest discover -s tests -v
```

## 安全说明

- 所有工具仅调用本地标准 `tmux`、`git` 与只读文件解析，不发起网络请求，不读取 SSH 私钥、API Key 或会话凭证。
- 详细运维规范见 [docs/remote-linux-checklist.md](docs/remote-linux-checklist.md)。

## 相关托管方案（作者自营）

如果你不想自己从零维护云端 Linux 主机与移动端接入环境，也可以了解作者自营的 [ReClaude.si](https://reclaude.si)（面向 Claude Code 的独立云端 Linux 开发主机与移动端伴侣）。本仓库全部脚本与文档均按 MIT 协议开源，可完全独立部署在任意自有服务器上，无任何绑定。

## License

MIT — 详见 [LICENSE](LICENSE)。
