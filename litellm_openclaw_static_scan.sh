#!/usr/bin/env bash
# litellm_openclaw_static_scan.sh
# Read-only static scanner for LiteLLM/OpenClaw-related risk indicators.
# It intentionally avoids running python/pip from target environments,
# because executable .pth files can trigger automatically on interpreter startup.
#
# Exit codes:
#   0 = no findings
#   1 = warnings / risk context found
#   2 = critical compromise indicators found

set -euo pipefail
IFS=$'\n\t'

VERSION="2026-03-24.2"
DEEP=0
INCLUDE_SYSTEM=0
SCAN_K8S=0
NO_COLOR=0
USER_SET_ROOTS=0
ROOTS=()
MAX_FILE_KB=2048
SELF_PATH="$(cd "$(dirname "$0")" && pwd -P)/$(basename "$0")"

REPORT_FILE="$(mktemp -t litellm-risk-report.XXXXXX)"
SEEN_FILE="$(mktemp -t litellm-risk-seen.XXXXXX)"
CANDIDATE_FILE_LIST="$(mktemp -t litellm-risk-files.XXXXXX)"
trap 'rm -f "$REPORT_FILE" "$SEEN_FILE" "$CANDIDATE_FILE_LIST"' EXIT

CRIT_COUNT=0
WARN_COUNT=0
INFO_COUNT=0
EXIT_CODE=0

usage() {
  cat <<'USAGE'
Usage:
  litellm_openclaw_static_scan.sh [options] [PATH ...]

What it checks:
  - Installed/cached litellm versions, especially 1.82.7 and 1.82.8
  - litellm_init.pth and known persistence paths (sysmon.py / sysmon.service)
  - LiteLLM proxy / OpenClaw integration hints in config and dependency files
  - Current shell environment variables that point at LiteLLM-like proxy setups

Options:
  --deep          Search more text files for IOC/config strings (slower)
  --system        Include common system roots (/usr/local, /opt, /etc, /var/lib, /var/log)
  --k8s           Also query kubectl for suspicious node-setup-* pods (read-only)
  --no-color      Disable ANSI colors
  --max-file-kb N Max candidate text file size for content scans (default: 2048)
  -h, --help      Show this help

Defaults:
  If no PATH is provided, scans current directory and common user Python/cache/config roots.

Examples:
  bash litellm_openclaw_static_scan.sh
  bash litellm_openclaw_static_scan.sh --deep ~/src /srv/apps
  bash litellm_openclaw_static_scan.sh --system --k8s /

Exit codes:
  0 = no findings
  1 = warnings or risk-context findings
  2 = critical compromise indicators found
USAGE
}

setup_colors() {
  if [[ "$NO_COLOR" -eq 1 ]] || [[ ! -t 1 ]]; then
    C_RESET=""
    C_RED=""
    C_YELLOW=""
    C_BLUE=""
    C_BOLD=""
    C_DIM=""
  else
    C_RESET=$'\033[0m'
    C_RED=$'\033[31m'
    C_YELLOW=$'\033[33m'
    C_BLUE=$'\033[34m'
    C_BOLD=$'\033[1m'
    C_DIM=$'\033[2m'
  fi
}

add_root() {
  local p="${1:-}"
  [[ -n "$p" ]] || return 0
  [[ -e "$p" ]] || return 0
  local existing
  for existing in "${ROOTS[@]:-}"; do
    [[ "$existing" == "$p" ]] && return 0
  done
  ROOTS+=("$p")
}

is_installed_path() {
  local p="$1"
  case "$p" in
    *"/site-packages/"*|*"/dist-packages/"*|*"/pipx/venvs/"*|*"/conda/"*|*"/miniconda"*|*"/anaconda"*|*"/.venv/"*|*"/venv/"*|*"/env/"*)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

mark_exit_code() {
  local sev="$1"
  case "$sev" in
    CRIT)
      EXIT_CODE=2
      ;;
    WARN)
      if [[ "$EXIT_CODE" -lt 1 ]]; then
        EXIT_CODE=1
      fi
      ;;
  esac
}

add_finding() {
  local sev="$1"
  local category="$2"
  local path="$3"
  local detail="$4"
  local key="${sev}|${category}|${path}|${detail}"
  if grep -Fqx -- "$key" "$SEEN_FILE" 2>/dev/null; then
    return 0
  fi
  printf '%s\n' "$key" >> "$SEEN_FILE"
  printf '%s\n' "$key" >> "$REPORT_FILE"
  case "$sev" in
    CRIT) CRIT_COUNT=$((CRIT_COUNT + 1)) ;;
    WARN) WARN_COUNT=$((WARN_COUNT + 1)) ;;
    INFO) INFO_COUNT=$((INFO_COUNT + 1)) ;;
  esac
  mark_exit_code "$sev"
}

print_banner() {
  printf '%sLiteLLM / OpenClaw risk scanner%s\n' "$C_BOLD" "$C_RESET"
  printf 'Version: %s\n' "$VERSION"
  printf 'Mode   : %s%s%s\n' "$C_DIM" "$( [[ "$DEEP" -eq 1 ]] && printf 'deep' || printf 'quick' )" "$C_RESET"
  printf 'Roots  :\n'
  local r
  for r in "${ROOTS[@]}"; do
    printf '  - %s\n' "$r"
  done
  printf '\n'
}

find_under_roots() {
  local root
  for root in "${ROOTS[@]}"; do
    [[ -e "$root" ]] || continue
    find "$root" "$@" 2>/dev/null || true
  done
}

record_dependency_or_config_hit() {
  local file="$1"
  local pattern_name="$2"
  local message="$3"
  local severity="$4"
  add_finding "$severity" "$pattern_name" "$file" "$message"
}

scan_installed_dist_info() {
  local dir base ver path_type
  while IFS= read -r dir; do
    [[ -n "$dir" ]] || continue
    base="$(basename "$dir")"
    ver="${base#litellm-}"
    ver="${ver%.dist-info}"
    path_type="artifact"
    if is_installed_path "$dir"; then
      path_type="installed"
    fi

    case "$ver" in
      1.82.7|1.82.8)
        if [[ "$path_type" == "installed" ]]; then
          add_finding CRIT "Installed compromised LiteLLM" "$dir" "Found litellm ${ver} in an installed Python environment"
        else
          add_finding WARN "Compromised LiteLLM artifact" "$dir" "Found litellm ${ver} metadata outside a clearly installed path"
        fi
        ;;
      *)
        if [[ "$path_type" == "installed" ]]; then
          add_finding INFO "LiteLLM present" "$dir" "Found litellm ${ver} in an installed Python environment"
        else
          add_finding INFO "LiteLLM artifact" "$dir" "Found litellm ${ver} metadata in a non-installed path"
        fi
        ;;
    esac
  done < <(find_under_roots -type d -name 'litellm-*.dist-info' | sort -u)
}

scan_wheels() {
  local file base
  while IFS= read -r file; do
    [[ -n "$file" ]] || continue
    base="$(basename "$file")"
    case "$base" in
      litellm-1.82.7*.whl|litellm-1.82.8*.whl)
        add_finding WARN "Compromised LiteLLM wheel" "$file" "Cached/downloaded suspicious wheel: $base"
        if command -v unzip >/dev/null 2>&1; then
          if unzip -Z1 "$file" 2>/dev/null | grep -Eq '(^|/)litellm_init\.pth$'; then
            add_finding WARN "Wheel IOC" "$file" "Wheel contains litellm_init.pth"
          fi
          if unzip -p "$file" 'litellm/proxy/proxy_server.py' 2>/dev/null | grep -Eq 'models\.litellm\.cloud|node-setup-|sysmon\.py'; then
            add_finding WARN "Wheel IOC" "$file" "Wheel proxy_server.py contains strong IOC strings"
          fi
        fi
        ;;
      litellm-*.whl)
        add_finding INFO "LiteLLM wheel" "$file" "Cached/downloaded LiteLLM wheel present"
        ;;
    esac
  done < <(find_under_roots -type f -name 'litellm-*.whl' | sort -u)
}

scan_pth_files() {
  local file detail
  while IFS= read -r file; do
    [[ -n "$file" ]] || continue
    detail="litellm_init.pth found"
    if grep -Eq '^import[[:space:]]' "$file" 2>/dev/null; then
      detail="Executable import line present in litellm_init.pth"
    fi
    if is_installed_path "$file"; then
      add_finding CRIT "Auto-exec .pth IOC" "$file" "$detail"
    else
      add_finding WARN "Auto-exec .pth artifact" "$file" "$detail"
    fi
  done < <(find_under_roots -type f -name 'litellm_init.pth' | sort -u)
}

scan_persistence_paths() {
  local file
  while IFS= read -r file; do
    [[ -n "$file" ]] || continue
    case "$file" in
      *"/sysmon.py")
        add_finding CRIT "Persistence IOC" "$file" "Found sysmon.py persistence path"
        ;;
      *"/sysmon.service")
        add_finding CRIT "Persistence IOC" "$file" "Found sysmon.service persistence path"
        ;;
    esac
  done < <(find_under_roots \( -type f -path '*/.config/sysmon/sysmon.py' -o -type f -path '*/.config/systemd/user/sysmon.service' \) | sort -u)
}

version_for_pkg_parent() {
  local parent="$1"
  local candidate
  for candidate in "$parent"/litellm-*.dist-info; do
    [[ -d "$candidate" ]] || continue
    candidate="$(basename "$candidate")"
    candidate="${candidate#litellm-}"
    candidate="${candidate%.dist-info}"
    printf '%s\n' "$candidate"
    return 0
  done
  return 1
}

scan_package_dirs_and_proxy() {
  local pkgdir parent ver proxy_file strong_count weak_count
  while IFS= read -r pkgdir; do
    [[ -n "$pkgdir" ]] || continue
    parent="$(dirname "$pkgdir")"
    ver="unknown"
    ver="$(version_for_pkg_parent "$parent" 2>/dev/null || true)"
    [[ -n "$ver" ]] || ver="unknown"

    proxy_file="$pkgdir/proxy/proxy_server.py"
    if [[ -f "$proxy_file" ]]; then
      strong_count=0
      weak_count=0
      grep -Eq 'models\.litellm\.cloud' "$proxy_file" 2>/dev/null && strong_count=$((strong_count + 1))
      grep -Eq 'node-setup-' "$proxy_file" 2>/dev/null && strong_count=$((strong_count + 1))
      grep -Eq 'sysmon\.py' "$proxy_file" 2>/dev/null && strong_count=$((strong_count + 1))
      grep -Eq 'kube-system' "$proxy_file" 2>/dev/null && strong_count=$((strong_count + 1))

      grep -Eq 'base64\.b64decode' "$proxy_file" 2>/dev/null && weak_count=$((weak_count + 1))
      grep -Eq 'subprocess\.Popen' "$proxy_file" 2>/dev/null && weak_count=$((weak_count + 1))
      grep -Eq 'requests\.(post|get)' "$proxy_file" 2>/dev/null && weak_count=$((weak_count + 1))
      grep -Eq 'RSA\.import|AES\.new' "$proxy_file" 2>/dev/null && weak_count=$((weak_count + 1))

      if [[ "$strong_count" -ge 1 ]]; then
        add_finding CRIT "Suspicious proxy_server.py" "$proxy_file" "Strong IOC strings present (version: $ver)"
      elif [[ "$ver" == "1.82.7" || "$ver" == "1.82.8" ]]; then
        add_finding CRIT "Suspicious LiteLLM package dir" "$pkgdir" "Compromised LiteLLM version present (version: $ver)"
      elif [[ "$weak_count" -ge 3 ]]; then
        add_finding WARN "Suspicious proxy_server.py" "$proxy_file" "Multiple suspicious patterns present (version: $ver)"
      fi
    fi
  done < <(find_under_roots \( -type d -path '*/site-packages/litellm' -o -type d -path '*/dist-packages/litellm' -o -type d -path '*/pipx/venvs/*/lib/*/site-packages/litellm' \) | sort -u)
}

collect_candidate_files() {
  : > "$CANDIDATE_FILE_LIST"
  local root
  for root in "${ROOTS[@]}"; do
    [[ -e "$root" ]] || continue
    if [[ "$DEEP" -eq 1 ]]; then
      find "$root" \
        \( -path '*/.git' -o -path '*/node_modules' -o -path '*/.next' -o -path '*/dist' -o -path '*/build' -o -path '*/target' -o -path '*/__pycache__' -o -path '*/.terraform' \) -prune -o \
        -type f -size -"${MAX_FILE_KB}"k \
        \( -name '*.txt' -o -name '*.toml' -o -name '*.yml' -o -name '*.yaml' -o -name '*.json' -o -name '*.py' -o -name '*.cfg' -o -name '*.ini' -o -name '*.sh' -o -name '.env' -o -name '.env.*' -o -name 'Dockerfile*' -o -name 'Makefile' -o -name '*.md' -o -name '*.log' \) \
        -print 2>/dev/null || true
    else
      find "$root" \
        \( -path '*/.git' -o -path '*/node_modules' -o -path '*/.next' -o -path '*/dist' -o -path '*/build' -o -path '*/target' -o -path '*/__pycache__' -o -path '*/.terraform' \) -prune -o \
        -type f -size -"${MAX_FILE_KB}"k \
        \( -name 'requirements*.txt' -o -name 'constraints*.txt' -o -name 'pyproject.toml' -o -name 'poetry.lock' -o -name 'uv.lock' -o -name 'Pipfile' -o -name 'Pipfile.lock' -o -name 'setup.py' -o -name 'setup.cfg' -o -name 'environment*.yml' -o -name 'environment*.yaml' -o -name 'Dockerfile*' -o -name 'docker-compose*.yml' -o -name 'docker-compose*.yaml' -o -name 'compose*.yml' -o -name 'compose*.yaml' -o -name '.env' -o -name '.env.*' -o -name '*.toml' -o -name '*.yaml' -o -name '*.yml' -o -name '*.json' -o -name '*.cfg' -o -name '*.ini' -o -name '*.sh' -o -name 'Makefile' \) \
        -print 2>/dev/null || true
    fi
  done | sort -u > "$CANDIDATE_FILE_LIST"
}

scan_candidate_files() {
  collect_candidate_files

  local file
  while IFS= read -r file; do
    [[ -n "$file" ]] || continue
    [[ "$file" == "$SELF_PATH" ]] && continue

    if grep -Eqi '(^|[^[:alnum:]_-])litellm([[]proxy[]])?([^[:alnum:]_-]|$)' "$file" 2>/dev/null; then
      if grep -Eqi '(^|[^[:alnum:]_-])litellm([[]proxy[]])?([^0-9]|$).*1\.82\.(7|8)\b|1\.82\.(7|8)\b.*(^|[^[:alnum:]_-])litellm([[]proxy[]])?([^[:alnum:]_-]|$)' "$file" 2>/dev/null; then
        record_dependency_or_config_hit "$file" "Compromised version reference" "File references litellm 1.82.7/1.82.8" WARN
      elif grep -Eqi 'litellm\[proxy\]' "$file" 2>/dev/null; then
        record_dependency_or_config_hit "$file" "LiteLLM proxy dependency" "File references litellm[proxy]" WARN
      else
        record_dependency_or_config_hit "$file" "LiteLLM reference" "File references LiteLLM" INFO
      fi
    fi

    if grep -Eqi 'openclaw' "$file" 2>/dev/null; then
      if grep -Eqi 'litellm|LITELLM_API_KEY|x-litellm-api-key|localhost:4000|127\.0\.0\.1:4000|0\.0\.0\.0:4000|models\.providers\.litellm|litellm-api-key' "$file" 2>/dev/null; then
        record_dependency_or_config_hit "$file" "OpenClaw + LiteLLM integration" "File appears to couple OpenClaw with LiteLLM/proxy settings" WARN
      else
        record_dependency_or_config_hit "$file" "OpenClaw reference" "File references OpenClaw without a clear LiteLLM coupling" INFO
      fi
    fi

    if grep -Eqi 'LITELLM_API_KEY|LITELLM_MASTER_KEY|x-litellm-api-key|master_key:' "$file" 2>/dev/null; then
      record_dependency_or_config_hit "$file" "LiteLLM credential or proxy marker" "LiteLLM key/proxy markers found" WARN
    fi

    if grep -Eqi '(OPENAI|ANTHROPIC|GOOGLE_GEMINI|GEMINI|OPENROUTER|AZURE_OPENAI)(_API)?_BASE_URL|base[_-]?url|api[_-]?base' "$file" 2>/dev/null; then
      if grep -Eqi 'localhost:4000|127\.0\.0\.1:4000|0\.0\.0\.0:4000|/mcp/|litellm' "$file" 2>/dev/null; then
        record_dependency_or_config_hit "$file" "Proxy base URL marker" "Possible LiteLLM proxy base URL marker found" WARN
      fi
    fi

    if grep -Eqi 'langchain-litellm|mlflow\.litellm|LitellmModel|dspy\.LM\b|agno\.models\.litellm|openai-agents[^\n]*litellm' "$file" 2>/dev/null; then
      record_dependency_or_config_hit "$file" "LiteLLM integration library" "File references a library/integration that commonly routes through LiteLLM" WARN
    fi

    if [[ "$DEEP" -eq 1 ]]; then
      if grep -Eqi 'models\.litellm\.cloud|node-setup-|sysmon\.py|sysmon\.service' "$file" 2>/dev/null; then
        record_dependency_or_config_hit "$file" "IOC string in file contents" "Found a strong IOC string in file contents" CRIT
      fi
    fi
  done < "$CANDIDATE_FILE_LIST"
}

scan_current_shell_env() {
  local var val
  for var in LITELLM_API_KEY LITELLM_MASTER_KEY; do
    val="${!var-}"
    if [[ -n "$val" ]]; then
      add_finding WARN "Current shell env" "(environment)" "$var is set (value not shown)"
    fi
  done

  for var in OPENAI_BASE_URL OPENAI_API_BASE ANTHROPIC_BASE_URL GOOGLE_GEMINI_BASE_URL GEMINI_BASE_URL OPENROUTER_BASE_URL AZURE_OPENAI_BASE_URL; do
    val="${!var-}"
    if [[ -n "$val" ]]; then
      case "$val" in
        *localhost:4000*|*127.0.0.1:4000*|*0.0.0.0:4000*|*litellm*|*/mcp/*)
          add_finding WARN "Current shell env" "(environment)" "$var points to a LiteLLM-like proxy URL (value not shown)"
          ;;
      esac
    fi
  done
}

scan_kubernetes() {
  [[ "$SCAN_K8S" -eq 1 ]] || return 0
  if ! command -v kubectl >/dev/null 2>&1; then
    add_finding INFO "Kubernetes scan skipped" "(kubectl)" "kubectl not found"
    return 0
  fi

  local output
  output="$(kubectl get pods -n kube-system --no-headers 2>/dev/null || true)"
  if [[ -z "$output" ]]; then
    add_finding INFO "Kubernetes scan skipped" "(kubectl)" "Unable to read kube-system pods or none found"
    return 0
  fi

  if printf '%s\n' "$output" | grep -Eq '(^|[[:space:]])node-setup-'; then
    add_finding CRIT "Kubernetes IOC" "kube-system" "node-setup-* pod detected in kube-system"
  fi
}

print_findings() {
  local sev category path detail color

  if [[ ! -s "$REPORT_FILE" ]]; then
    printf '%sNo findings.%s\n' "$C_BOLD" "$C_RESET"
    printf 'No matching LiteLLM/OpenClaw indicators were found in the scanned roots.\n'
    printf 'Note: this is a static triage result, not a full compromise assessment.\n'
    return 0
  fi

  printf '%sSummary%s\n' "$C_BOLD" "$C_RESET"
  printf '  Critical: %s\n' "$CRIT_COUNT"
  printf '  Warning : %s\n' "$WARN_COUNT"
  printf '  Info    : %s\n' "$INFO_COUNT"
  printf '\n'

  while IFS='|' read -r sev category path detail; do
    case "$sev" in
      CRIT) color="$C_RED" ;;
      WARN) color="$C_YELLOW" ;;
      INFO) color="$C_BLUE" ;;
      *) color="" ;;
    esac
    printf '%s[%s]%s %s\n' "$color" "$sev" "$C_RESET" "$category"
    printf '  Path  : %s\n' "$path"
    printf '  Detail: %s\n\n' "$detail"
  done < "$REPORT_FILE"
}

print_next_steps() {
  printf '%sInterpretation%s\n' "$C_BOLD" "$C_RESET"
  printf '  - INFO  : context only; not enough to claim compromise\n'
  printf '  - WARN  : risky dependency/setup or suspicious artifact present\n'
  printf '  - CRIT  : strong IOC or installed compromised version found\n\n'

  if [[ "$CRIT_COUNT" -gt 0 ]]; then
    printf '%sRecommended immediate actions%s\n' "$C_BOLD" "$C_RESET"
    printf '  1. Treat secrets on the affected host as exposed and rotate them.\n'
    printf '  2. Remove/rebuild affected virtualenvs, containers, and CI images.\n'
    printf '  3. Check for outbound traffic to models.litellm.cloud in your logs.\n'
    printf '  4. Inspect ~/.config/sysmon/ and kube-system for persistence.\n\n'
  elif [[ "$WARN_COUNT" -gt 0 ]]; then
    printf '%sSuggested follow-up%s\n' "$C_BOLD" "$C_RESET"
    printf '  - Verify exact installed versions in each Python environment before using them.\n'
    printf '  - Review lockfiles, CI builds, Dockerfiles, and local caches for transient installs.\n\n'
  fi

  printf 'Exit code: %s\n' "$EXIT_CODE"
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --deep)
        DEEP=1
        ;;
      --system)
        INCLUDE_SYSTEM=1
        ;;
      --k8s)
        SCAN_K8S=1
        ;;
      --no-color)
        NO_COLOR=1
        ;;
      --max-file-kb)
        shift
        [[ $# -gt 0 ]] || { echo "Missing value for --max-file-kb" >&2; exit 64; }
        MAX_FILE_KB="$1"
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      --)
        shift
        while [[ $# -gt 0 ]]; do
          add_root "$1"
          USER_SET_ROOTS=1
          shift
        done
        break
        ;;
      -*)
        echo "Unknown option: $1" >&2
        usage >&2
        exit 64
        ;;
      *)
        add_root "$1"
        USER_SET_ROOTS=1
        ;;
    esac
    shift
  done
}

main() {
  parse_args "$@"
  setup_colors

  if [[ "$USER_SET_ROOTS" -eq 0 ]]; then
    add_root "$PWD"
    add_root "$HOME"
    add_root "$HOME/.local"
    add_root "$HOME/.cache"
    add_root "$HOME/.config"
    add_root "$HOME/Library/Caches"
    add_root "$HOME/Library/Application Support"
    add_root "$HOME/.pyenv"
    add_root "$HOME/miniconda3"
    add_root "$HOME/anaconda3"
    add_root "$HOME/.conda"
    add_root "$HOME/.virtualenvs"
    add_root "$HOME/.local/pipx"
  fi

  if [[ "$INCLUDE_SYSTEM" -eq 1 ]]; then
    add_root "/usr/local"
    add_root "/opt"
    add_root "/etc"
    add_root "/var/lib"
    add_root "/var/log"
    add_root "/Library/Application Support"
    add_root "/opt/homebrew"
  fi

  print_banner
  scan_current_shell_env
  scan_installed_dist_info
  scan_wheels
  scan_pth_files
  scan_persistence_paths
  scan_package_dirs_and_proxy
  scan_candidate_files
  scan_kubernetes
  print_findings
  print_next_steps
  exit "$EXIT_CODE"
}

main "$@"
