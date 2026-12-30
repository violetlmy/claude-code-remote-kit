# 远端 Linux 常驻运行 Claude Code 实战清单

这份清单面向把 Claude Code（或同类终端 AI 编程 Agent）部署在远端 Linux 主机（自有 VPS、云开发机或公司内网机）的开发者，目标是解决 4 个高频痛点：**合盖断连、长任务中断、并行分支互踩、手机端审 diff 不方便**。

---

## 1. 用 `tmux` 隔离会话，避免合盖或切网中断

直接裸跑 SSH 终端时，Wi-Fi 波动、笔记本合盖或手机锁屏都会向进程发送 `SIGHUP`，导致正在执行的重构任务中断。

```bash
# 启动常驻会话（自动加 cc- 前缀，开启 50,000 行滚动日志和退出保留现场）
./bin/cc-session.sh start feat-auth /srv/repos/my-app

# 随时查看所有受管会话
./bin/cc-session.sh list

# 手机或另一台电脑重新接管现场
./bin/cc-session.sh attach feat-auth

# 不进入交互界面，只抓最近 80 行输出做快速巡检
./bin/cc-session.sh logs feat-auth 80
```

推荐在远端 `~/.tmux.conf` 增加两项基础配置：

```tmux
set -g mouse on
set -g history-limit 50000
set -g status-interval 10
```

---

## 2. 加固 SSH 保活与多路复用

执行只读体检，确认本机 SSH 配置是否已开启心跳保活和复用：

```bash
python3 scripts/ssh_healthcheck.py --host devbox
# 生成推荐配置模板
python3 scripts/ssh_healthcheck.py --host devbox --snippet
```

关键参数说明：
- `ServerAliveInterval 30` + `ServerAliveCountMax 5`：每 30 秒发一次心跳，允许短时丢包（例如进电梯/切 5G），超过 150 秒无响应才优雅断开。
- `ControlMaster auto` + `ControlPersist 10m`：复用同一条 SSH 通道，开第二个终端跑测试或看 `git diff` 无需重新握手。
- 高丢包移动网络可额外搭配 `mosh`（UDP 漫游）。

---

## 3. 并行任务用 `git worktree` 隔离，不要共用同一目录

同时开多个终端 Agent 时，让每个会话独占一个 worktree，避免修改同一份工作区文件导致冲突：

```bash
git worktree add ../my-app-feat-a -b feat/a
git worktree add ../my-app-feat-b -b feat/b

./bin/cc-session.sh start feat-a ../my-app-feat-a
./bin/cc-session.sh start feat-b ../my-app-feat-b
```

---

## 4. 移动端快速审阅 `git diff` 与风险排查

在手机小屏上看原始 `git diff` 很容易折行混乱，也容易漏看误提交的 `.env` 或大段误删：

```bash
# 查看当前工作区变更（按 52 列宽度折行）
python3 scripts/mobile_diff.py --width 52

# 只看暂存区并输出 Markdown 摘要
python3 scripts/mobile_diff.py --staged --format markdown

# 对比最近一次提交并输出 JSON（便于接入通知脚本）
python3 scripts/mobile_diff.py --range HEAD~1..HEAD --format json
```

内置提醒项：
- `sensitive-path`：检测到 `.env`、私钥、凭证文件名变更；
- `possible-secret`：新增行疑似包含 API Key / Token / 私钥头；
- `large-deletion`：单文件删除超过 100 行且删除量显著高于新增量；
- `lockfile`：自动折叠 lockfile 细目，只保留行数统计。

---

## 5. 安全边界（必读）

- 永远不要把个人 API Key、OAuth Token、Session Cookie 或私钥提交到任何仓库或写入日志。
- 远端主机保持最小权限运行（非 root 普通开发账号、防火墙仅放行必要端口、关闭密码登录仅用 SSH 公钥）。
- 重要分支开启受保护规则，AI 产出的改动经 `git diff` 与单测核验后再合并推送。
