#!/usr/bin/env bash
# cc-session.sh — Zero-dependency tmux keep-alive manager for remote Claude Code sessions.
# Runs entirely on standard bash + tmux. Does not read or store API keys or tokens.

set -euo pipefail

PREFIX="${CC_SESSION_PREFIX:-cc-}"
DEFAULT_CMD="${CC_CMD:-claude}"
HISTORY_LIMIT="${CC_HISTORY_LIMIT:-50000}"

usage() {
  cat <<'EOF'
Usage: cc-session.sh <command> [args]

Commands:
  start <name> [workdir]   Start (or reuse) a detached tmux session running $CC_CMD
  attach <name>            Attach to an existing session
  list                     List active managed sessions
  logs <name> [lines]      Print last N lines (default: 80) from the session pane
  health <name>            Check whether the session and its pane process are alive
  stop <name>              Gracefully terminate the tmux session

Environment variables:
  CC_SESSION_PREFIX        Session name prefix (default: cc-)
  CC_CMD                   Command launched inside tmux (default: claude)
  CC_HISTORY_LIMIT         tmux scrollback lines (default: 50000)
EOF
}

require_tmux() {
  if ! command -v tmux >/dev/null 2>&1; then
    echo "Error: tmux is not installed. Install it first (e.g. sudo apt install tmux)." >&2
    exit 127
  fi
}

session_name() {
  local raw="${1:-}"
  if [[ -z "$raw" ]]; then
    echo "Error: session name is required." >&2
    exit 2
  fi
  if [[ ! "$raw" =~ ^[a-zA-Z0-9._-]+$ ]]; then
    echo "Error: session name may only contain letters, digits, '.', '_' or '-'." >&2
    exit 2
  fi
  if [[ "$raw" == "${PREFIX}"* ]]; then
    printf '%s\n' "$raw"
  else
    printf '%s%s\n' "$PREFIX" "$raw"
  fi
}

cmd_start() {
  require_tmux
  local name workdir
  name="$(session_name "${1:-}")"
  workdir="${2:-$PWD}"
  if [[ ! -d "$workdir" ]]; then
    echo "Error: working directory does not exist: $workdir" >&2
    exit 2
  fi

  if tmux has-session -t "$name" 2>/dev/null; then
    echo "Session '$name' already exists. Use 'cc-session.sh attach ${1}' to reconnect."
    return 0
  fi

  tmux new-session -d -s "$name" -c "$workdir" "$DEFAULT_CMD"
  tmux set-option -t "$name" history-limit "$HISTORY_LIMIT" >/dev/null
  tmux set-option -t "$name" remain-on-exit on >/dev/null
  echo "Started detached session '$name' in '$workdir' (cmd: $DEFAULT_CMD)."
  echo "Reconnect anytime with: cc-session.sh attach ${1}"
}

cmd_attach() {
  require_tmux
  local name
  name="$(session_name "${1:-}")"
  if ! tmux has-session -t "$name" 2>/dev/null; then
    echo "Error: session '$name' not found." >&2
    exit 1
  fi
  exec tmux attach-session -t "$name"
}

cmd_list() {
  require_tmux
  local out
  out="$(tmux list-sessions -F '#{session_name} | windows=#{session_windows} | attached=#{session_attached} | created=#{session_created_string}' 2>/dev/null || true)"
  if [[ -z "$out" ]]; then
    echo "No active tmux sessions."
    return 0
  fi
  printf '%s\n' "$out" | grep -E "^${PREFIX}" || echo "No active sessions matching prefix '${PREFIX}'."
}

cmd_logs() {
  require_tmux
  local name lines
  name="$(session_name "${1:-}")"
  lines="${2:-80}"
  if [[ ! "$lines" =~ ^[0-9]+$ ]]; then
    echo "Error: lines must be a positive integer." >&2
    exit 2
  fi
  if ! tmux has-session -t "$name" 2>/dev/null; then
    echo "Error: session '$name' not found." >&2
    exit 1
  fi
  tmux capture-pane -p -t "$name" -S "-${lines}"
}

cmd_health() {
  require_tmux
  local name dead cmd pid
  name="$(session_name "${1:-}")"
  if ! tmux has-session -t "$name" 2>/dev/null; then
    echo "status=missing session=$name"
    exit 1
  fi
  dead="$(tmux display-message -p -t "$name" '#{pane_dead}')"
  cmd="$(tmux display-message -p -t "$name" '#{pane_current_command}')"
  pid="$(tmux display-message -p -t "$name" '#{pane_pid}')"
  if [[ "$dead" == "1" ]]; then
    echo "status=exited session=$name pid=$pid last_cmd=$cmd"
    exit 1
  fi
  echo "status=alive session=$name pid=$pid cmd=$cmd"
}

cmd_stop() {
  require_tmux
  local name
  name="$(session_name "${1:-}")"
  if ! tmux has-session -t "$name" 2>/dev/null; then
    echo "Session '$name' is not running."
    return 0
  fi
  tmux kill-session -t "$name"
  echo "Stopped session '$name'."
}

main() {
  local sub="${1:-}"
  case "$sub" in
    start)  shift; cmd_start "$@" ;;
    attach) shift; cmd_attach "$@" ;;
    list)   cmd_list ;;
    logs)   shift; cmd_logs "$@" ;;
    health) shift; cmd_health "$@" ;;
    stop)   shift; cmd_stop "$@" ;;
    -h|--help|help|"") usage ;;
    *)
      echo "Unknown command: $sub" >&2
      usage >&2
      exit 2
      ;;
  esac
}

main "$@"
