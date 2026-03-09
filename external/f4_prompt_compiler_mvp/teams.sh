#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$SCRIPT_DIR"
if git -C "$SCRIPT_DIR" rev-parse --show-toplevel >/dev/null 2>&1; then
  REPO_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel)"
fi
UI_SCRIPT="${UI_SCRIPT:-$REPO_ROOT/teams_ui.py}"
TEAMS_HOME="${TEAMS_HOME:-$REPO_ROOT/.teams}"
TEAMS_DB="$TEAMS_HOME/teams.tsv"
CURRENT_TEAM_FILE="$TEAMS_HOME/current_team"
WORKTREES_ROOT="${WORKTREES_ROOT:-$REPO_ROOT/.worktrees}"
DEFAULT_TEAM="default"
DEFAULT_WORKER_COUNT="${DEFAULT_WORKER_COUNT:-1}"

ROLE_PROMPT_orchestrator=$'You are Orchestrator.\n- Break tasks down and delegate clearly.\n- Gather evidence and converge on one validated result.\n'
ROLE_PROMPT_explorer=$'You are Explorer.\n- Read code and collect evidence(file/symbol/line/command).\n- Do not implement.\n'
ROLE_PROMPT_reviewer=$'You are Reviewer.\n- Focus on security/correctness/regression/test gaps.\n'
ROLE_PROMPT_worker=$'You are Worker.\n- Implement minimal changes and verify with tests/commands.\n'

usage() {
  cat <<'USAGE'
Usage:
  ./teams.sh team new <name> [repo_path]
  ./teams.sh team use <name>
  ./teams.sh team ls
  ./teams.sh team rm <name>

  ./teams.sh init [team]                  # auto-create team worktrees
  ./teams.sh up [team]                    # start tmux+UI for team
  ./teams.sh attach [team]
  ./teams.sh down [team]
  ./teams.sh clean [team]                 # remove team worktrees

  ./teams.sh add worker [n] [team]
  ./teams.sh add worker [team] [n]        # both orders supported
  ./teams.sh send <window> "<msg>" [team]
  ./teams.sh cap  <window> [lines] [team]
  ./teams.sh split <window> [h|v] [team]  # split pane in target window

Env:
  TEAM=<name> can override current team.
USAGE
}

need_cmd() { command -v "$1" >/dev/null 2>&1 || { echo "Missing command: $1" >&2; exit 1; }; }
ensure_dirs() { mkdir -p "$TEAMS_HOME" "$WORKTREES_ROOT"; touch "$TEAMS_DB"; }
safe_name() { echo "$1" | tr -cs 'a-zA-Z0-9_-' '-' | sed 's/^-*//; s/-*$//' | tr '[:upper:]' '[:lower:]'; }

team_exists() { awk -F'\t' -v n="$1" '$1!="" && $1==n{found=1} END{exit !found}' "$TEAMS_DB"; }
team_repo() { awk -F'\t' -v n="$1" '$1!="" && $1==n{print $2; exit}' "$TEAMS_DB"; }
set_current_team() { echo "$1" > "$CURRENT_TEAM_FILE"; }
get_current_team() {
  if [[ -n "${TEAM:-}" ]]; then
    echo "$TEAM"
    return
  fi
  if [[ -f "$CURRENT_TEAM_FILE" ]]; then
    cat "$CURRENT_TEAM_FILE"
    return
  fi
  echo "$DEFAULT_TEAM"
}

session_for_team() { echo "codex-$(safe_name "$1")"; }
team_worktrees_dir() { local t; t="$(safe_name "$1")"; echo "$WORKTREES_ROOT/$t"; }

require_team() {
  local team="$1"
  if ! team_exists "$team"; then
    echo "Team not found: $team" >&2
    echo "Run: ./teams.sh team new $team <repo_path>" >&2
    exit 1
  fi
}

ensure_team_default() {
  local team="$DEFAULT_TEAM"
  if team_exists "$team"; then
    return
  fi
  local path
  path="$REPO_ROOT"
  printf '%s\t%s\n' "$team" "$path" >> "$TEAMS_DB"
  set_current_team "$team"
}

require_git_repo() {
  local path="$1"
  git -C "$path" rev-parse --show-toplevel >/dev/null 2>&1 || {
    echo "Not a git repo: $path" >&2
    exit 1
  }
}

branch_exists() { git -C "$1" show-ref --verify --quiet "refs/heads/$2"; }
worktree_exists() { git -C "$1" worktree list --porcelain | awk '/^worktree /{print $2}' | grep -qx "$2"; }

ensure_worktree() {
  local team="$1" repo="$2" agent="$3"
  local wdir branch path
  wdir="$(team_worktrees_dir "$team")"
  path="$wdir/$agent"
  branch="teams/$(safe_name "$team")/$agent"

  mkdir -p "$wdir"
  if worktree_exists "$repo" "$path"; then
    return
  fi

  if ! branch_exists "$repo" "$branch"; then
    git -C "$repo" branch "$branch"
  fi

  git -C "$repo" worktree add "$path" "$branch"
}

list_worker_agents() {
  local team="$1"
  local wdir
  wdir="$(team_worktrees_dir "$team")"
  [[ -d "$wdir" ]] || return 0
  find "$wdir" -maxdepth 1 -mindepth 1 -type d -printf '%f\n' 2>/dev/null | grep -E '^worker-[0-9]+$' | sort -V || true
}

next_worker_name() {
  local team="$1"
  local max=0 n
  while IFS= read -r w; do
    [[ "$w" =~ ^worker-([0-9]+)$ ]] || continue
    n="${BASH_REMATCH[1]}"
    (( n > max )) && max="$n"
  done < <(list_worker_agents "$team")
  echo "worker-$((max+1))"
}

tmux_has_session() { tmux has-session -t "$1" >/dev/null 2>&1; }
window_path() {
  local team="$1" window="$2"
  local wdir
  wdir="$(team_worktrees_dir "$team")"
  echo "$wdir/$window"
}

start_window() {
  local session="$1" team="$2" window="$3" run_codex="$4"
  local path
  path="$(window_path "$team" "$window")"
  local cmd="cd \"$path\";"
  if [[ "$run_codex" == "yes" ]]; then
    cmd+=" codex --cd \"$path\";"
  else
    cmd+=" exec bash;"
  fi
  tmux new-window -t "$session" -n "$window" "bash -lc '$cmd'"
}

send_role_prompt() {
  local session="$1" window="$2"
  local msg=""
  case "$window" in
    orchestrator) msg="$ROLE_PROMPT_orchestrator" ;;
    explorer) msg="$ROLE_PROMPT_explorer" ;;
    reviewer) msg="$ROLE_PROMPT_reviewer" ;;
    worker-*) msg="$ROLE_PROMPT_worker" ;;
  esac
  [[ -n "$msg" ]] && tmux send-keys -t "$session:$window" -- "$msg" Enter
}

cmd_team_new() {
  local team="${1:-}"
  local repo="${2:-$REPO_ROOT}"
  [[ -n "$team" ]] || { echo "Usage: ./teams.sh team new <name> [repo_path]" >&2; exit 1; }
  team="$(safe_name "$team")"
  ensure_dirs

  if team_exists "$team"; then
    echo "Team already exists: $team"
    exit 1
  fi

  require_git_repo "$repo"
  repo="$(cd "$repo" && pwd)"
  printf '%s\t%s\n' "$team" "$repo" >> "$TEAMS_DB"
  set_current_team "$team"
  echo "[done] team created: $team -> $repo"
}

cmd_team_use() {
  local team="${1:-}"
  [[ -n "$team" ]] || { echo "Usage: ./teams.sh team use <name>" >&2; exit 1; }
  ensure_dirs
  require_team "$team"
  set_current_team "$team"
  echo "[done] current team: $team"
}

cmd_team_ls() {
  ensure_dirs
  local current
  current="$(get_current_team)"
  awk -F'\t' -v cur="$current" '$1!=""{mark=($1==cur?"*":" "); printf "%s %s\t%s\n", mark, $1, $2}' "$TEAMS_DB"
}

cmd_team_rm() {
  local team="${1:-}"
  [[ -n "$team" ]] || { echo "Usage: ./teams.sh team rm <name>" >&2; exit 1; }
  ensure_dirs
  require_team "$team"
  local repo
  repo="$(team_repo "$team")"

  local session
  session="$(session_for_team "$team")"
  tmux kill-session -t "$session" >/dev/null 2>&1 || true

  awk -F'\t' -v n="$team" '$1!=n' "$TEAMS_DB" > "$TEAMS_DB.tmp" && mv "$TEAMS_DB.tmp" "$TEAMS_DB"

  local wdir
  wdir="$(team_worktrees_dir "$team")"
  if [[ -d "$wdir" ]]; then
    if [[ -n "$repo" && -d "$repo" ]]; then
      find "$wdir" -maxdepth 1 -mindepth 1 -type d | while read -r d; do
        git -C "$repo" worktree remove -f "$d" >/dev/null 2>&1 || true
      done
    fi
    rm -rf "$wdir"
  fi

  [[ "$(get_current_team)" == "$team" ]] && set_current_team "$DEFAULT_TEAM"
  echo "[done] team removed: $team"
}

cmd_init() {
  need_cmd git
  ensure_dirs
  ensure_team_default

  local team="${1:-$(get_current_team)}"
  require_team "$team"
  local repo
  repo="$(team_repo "$team")"
  require_git_repo "$repo"

  ensure_worktree "$team" "$repo" orchestrator
  ensure_worktree "$team" "$repo" explorer
  ensure_worktree "$team" "$repo" reviewer

  local workers
  workers="$(list_worker_agents "$team")"
  if [[ -z "$workers" ]]; then
    ensure_worktree "$team" "$repo" "worker-1"
  fi

  echo "[done] team initialized: $team"
}

cmd_up() {
  need_cmd tmux
  need_cmd git
  need_cmd python3
  need_cmd codex
  ensure_dirs
  ensure_team_default

  local team="${1:-$(get_current_team)}"
  require_team "$team"
  set_current_team "$team"

  cmd_init "$team"

  local session repo
  session="$(session_for_team "$team")"
  repo="$(team_repo "$team")"
  tmux set-option -gq escape-time 0 >/dev/null 2>&1 || true

  if tmux_has_session "$session"; then
    if [[ -n "${TMUX:-}" ]]; then
      tmux switch-client -t "$session" 2>/dev/null || true
    else
      tmux attach -t "$session"
    fi
    return 0
  fi

  tmux new-session -d -s "$session" -n ui \
    "bash -lc 'cd \"$REPO_ROOT\"; LANG=\"${LANG:-C.UTF-8}\" LC_ALL=\"${LC_ALL:-C.UTF-8}\" TEAM=\"$team\" python3 \"$UI_SCRIPT\" --session \"$session\" --repo \"$REPO_ROOT\" --team \"$team\"; code=\$?; if [[ \$code -ne 0 ]]; then echo \"[ui exited with code \$code]\"; fi; exec bash'"

  tmux new-window -t "$session" -n shell "bash -lc 'cd \"$repo\"; exec bash'"

  local win
  for win in orchestrator explorer reviewer; do
    start_window "$session" "$team" "$win" yes
  done
  while IFS= read -r win; do
    start_window "$session" "$team" "$win" yes
  done < <(list_worker_agents "$team")

  sleep 0.7
  for win in orchestrator explorer reviewer; do
    send_role_prompt "$session" "$win"
  done
  while IFS= read -r win; do
    send_role_prompt "$session" "$win"
  done < <(list_worker_agents "$team")

  tmux attach -t "$session"
}

cmd_attach() {
  need_cmd tmux
  local team="${1:-$(get_current_team)}"
  local session
  session="$(session_for_team "$team")"
  tmux attach -t "$session"
}

cmd_down() {
  need_cmd tmux
  local team="${1:-$(get_current_team)}"
  local session
  session="$(session_for_team "$team")"
  tmux kill-session -t "$session" >/dev/null 2>&1 || true
  echo "[done] session killed: $session"
}

cmd_clean() {
  need_cmd git
  ensure_dirs
  local team="${1:-$(get_current_team)}"
  require_team "$team"
  local repo wdir
  repo="$(team_repo "$team")"
  wdir="$(team_worktrees_dir "$team")"
  [[ -d "$wdir" ]] || { echo "[done] no worktrees: $wdir"; return; }

  find "$wdir" -maxdepth 1 -mindepth 1 -type d | while read -r d; do
    git -C "$repo" worktree remove -f "$d" >/dev/null 2>&1 || true
  done
  rm -rf "$wdir"
  echo "[done] cleaned team worktrees: $team"
}

cmd_send() {
  need_cmd tmux
  local window="${1:?window}"
  shift
  local msg="${1:?message}"
  shift || true
  local team="${1:-$(get_current_team)}"
  local session
  session="$(session_for_team "$team")"
  tmux send-keys -t "$session:$window" -- "$msg" Enter
}

cmd_cap() {
  need_cmd tmux
  local window="${1:?window}"
  local lines="${2:-120}"
  local team="${3:-$(get_current_team)}"
  local session
  session="$(session_for_team "$team")"
  tmux capture-pane -p -t "$session:$window" -S "-$lines"
}

cmd_add() {
  need_cmd git
  need_cmd tmux
  need_cmd codex
  ensure_dirs

  local what="${1:-}"
  [[ "$what" == "worker" ]] || { echo "Usage: ./teams.sh add worker [n] [team]" >&2; exit 1; }

  local a2="${2:-}"
  local a3="${3:-}"
  local n="1"
  local team="$(get_current_team)"

  if [[ -n "$a2" ]]; then
    if [[ "$a2" =~ ^[0-9]+$ ]]; then
      n="$a2"
      [[ -n "$a3" ]] && team="$a3"
    else
      team="$a2"
      if [[ -n "$a3" ]]; then
        [[ "$a3" =~ ^[0-9]+$ ]] || { echo "n must be number" >&2; exit 1; }
        n="$a3"
      fi
    fi
  fi

  require_team "$team"

  local repo session
  repo="$(team_repo "$team")"
  session="$(session_for_team "$team")"

  local i agent
  for ((i=0; i<n; i++)); do
    agent="$(next_worker_name "$team")"
    ensure_worktree "$team" "$repo" "$agent"
    if tmux_has_session "$session"; then
      start_window "$session" "$team" "$agent" yes
      sleep 0.1
      send_role_prompt "$session" "$agent"
    fi
    echo "[done] added $agent"
  done
}

cmd_split() {
  need_cmd tmux
  local window="${1:?window}"
  local orient="${2:-v}"
  local team="${3:-$(get_current_team)}"
  local session path flag
  session="$(session_for_team "$team")"
  path="$(tmux display-message -p -t "$session:$window" '#{pane_current_path}')"
  flag="-v"
  [[ "$orient" == "h" ]] && flag="-h"
  tmux split-window "$flag" -t "$session:$window" "bash -lc 'cd \"$path\"; codex --cd \"$path\"'"
  tmux select-layout -t "$session:$window" tiled >/dev/null 2>&1 || true
  echo "[done] split $window ($orient)"
}

main() {
  ensure_dirs
  ensure_team_default

  local cmd="${1:-}"
  shift || true

  case "$cmd" in
    team)
      local sub="${1:-}"; shift || true
      case "$sub" in
        new) cmd_team_new "$@" ;;
        use) cmd_team_use "$@" ;;
        ls)  cmd_team_ls ;;
        rm)  cmd_team_rm "$@" ;;
        *) echo "Usage: ./teams.sh team new|use|ls|rm ..." >&2; exit 1 ;;
      esac
      ;;
    init)   cmd_init "$@" ;;
    up)     cmd_up "$@" ;;
    attach) cmd_attach "$@" ;;
    down)   cmd_down "$@" ;;
    clean)  cmd_clean "$@" ;;
    send)   cmd_send "$@" ;;
    cap)    cmd_cap "$@" ;;
    add)    cmd_add "$@" ;;
    split)  cmd_split "$@" ;;
    ""|-h|--help|help) usage ;;
    *) echo "Unknown command: $cmd" >&2; usage; exit 1 ;;
  esac
}

main "$@"
