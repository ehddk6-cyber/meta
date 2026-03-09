#!/usr/bin/env python3
import argparse
import curses
import locale
import os
import re
import subprocess
import time
from typing import Optional, Tuple

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
WORKER_RE = re.compile(r"^worker(?:-|)(\d+)$")

TABS = ["orchestrator", "workers", "review"]
WINDOWS_POLL_INTERVAL = 1.0
CAPTURE_POLL_INTERVAL = 0.12
ASCII_LOGO = [
    "    .d8888b.   .d88888b.  .d8888b.  8888888888 Y88b   d88P",
    "   d88P  Y88b d88P\" \"Y88b d88P  Y88b 888         Y88b d88P ",
    "   888    888 888     888 Y88b.      888          Y88o88P  ",
    "   888        888     888  \"Y888b.   8888888       Y888P   ",
    "   888        888     888     \"Y88b. 888           888     ",
    "   888    888 888     888       \"888 888           888     ",
    "   Y88b  d88P Y88b. .d88P Y88b  d88P 888           888     ",
    "    \"Y8888P\"   \"Y88888P\"   \"Y8888P\"  8888888888    888     ",
    "",
    "          8888888888 8888888888        d8888 888b     d888  .d8888b.",
    "          888        888              d88888 8888b   d8888 d88P  Y88b",
    "          888        888             d88P888 88888b.d88888 Y88b.     ",
    "          8888888    8888888        d88P 888 888Y88888P888  \"Y888b.  ",
    "          888        888           d88P  888 888 Y888P 888     \"Y88b.",
    "          888        888          d88P   888 888  Y8P  888       \"888",
    "          888        888         d8888888888 888   \"   888 Y88b  d88P",
    "          8888888888 8888888888 d88P     888 888       888  \"Y8888P\" ",
]


def setup_locale() -> None:
    """Best-effort UTF-8 locale setup for proper Hangul input/rendering."""
    tried = []
    for candidate in ("", "C.UTF-8", "ko_KR.UTF-8", "en_US.UTF-8"):
        try:
            locale.setlocale(locale.LC_ALL, candidate)
            return
        except locale.Error:
            tried.append(candidate)
            continue


def run(cmd: list[str], timeout: float = 5.0) -> str:
    return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL, timeout=timeout)


def tmux(*args: str, timeout: float = 1.0) -> str:
    return run(["tmux", *args], timeout=timeout)


def strip_ansi(s: str) -> str:
    return ANSI_RE.sub("", s)


def list_windows(session: str) -> list[str]:
    try:
        out = tmux("list-windows", "-t", session, "-F", "#{window_name}", timeout=0.2)
    except Exception:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def capture_tail(session: str, window: str, lines: int = 80) -> list[str]:
    try:
        out = tmux("capture-pane", "-p", "-t", f"{session}:{window}", "-S", f"-{lines}", timeout=0.2)
    except Exception:
        return ["<no output / not ready>"]
    out = strip_ansi(out)
    arr = [x.rstrip() for x in out.splitlines()]
    return arr[-lines:] if arr else ["<empty>"]


def codex_version() -> str:
    for cmd in (["codex", "--version"], ["codex", "-V"], ["codex", "-v"]):
        try:
            return run(cmd, timeout=2.0).strip()
        except Exception:
            continue
    return "codex (version unknown)"


def git_root(fallback: str) -> str:
    try:
        return run(["git", "rev-parse", "--show-toplevel"], timeout=2.0).strip()
    except Exception:
        return fallback


def worker_windows(windows: list[str]) -> list[str]:
    def key_fn(name: str) -> tuple[int, str]:
        m = WORKER_RE.match(name)
        return (int(m.group(1)) if m else 999999, name)

    return sorted([w for w in windows if WORKER_RE.match(w)], key=key_fn)


def classify(windows: list[str]) -> tuple[int, int, int]:
    main = 1 if "orchestrator" in windows else 0
    sub = len([w for w in windows if w.startswith("sub-")])
    worker = len(worker_windows(windows))
    return main, sub, worker


HELP = """/help
/agent <name> <message>       특정 창으로 메시지 전송
/task <message>               전체 전파: orchestrator/explorer/workers/reviewer
/add worker [n]               worker-N 자동 추가
/split <window> [h|v]         해당 창 pane 분할 + codex 실행
/tab orchestrator|workers|review
/next                         Workers 탭 다음 페이지
/prev                         Workers 탭 이전 페이지
/cap <name> [lines]           해당 창 크게 보기
/quit
(일반 문장 입력 => orchestrator로 전송)
"""


def send_to(session: str, win: str, msg: str) -> None:
    subprocess.run(["tmux", "send-keys", "-t", f"{session}:{win}", "--", msg, "Enter"], check=False)


def sh_quote(s: str) -> str:
    return "'" + s.replace("'", "'\"'\"'") + "'"


def run_teams(repo_root: str, team: str, args: str) -> tuple[bool, str]:
    cmd = f"cd {sh_quote(repo_root)} && TEAM={sh_quote(team)} ./teams.sh {args}"
    proc = subprocess.run(["bash", "-lc", cmd], check=False, text=True, capture_output=True)
    msg = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    detail = msg if msg else err
    return proc.returncode == 0, detail


def split_window(session: str, name: str, orient: str = "v") -> bool:
    if orient not in ("h", "v"):
        orient = "v"
    flag = "-h" if orient == "h" else "-v"
    try:
        path = tmux("display-message", "-p", "-t", f"{session}:{name}", "#{pane_current_path}", timeout=2.0).strip()
        esc = path.replace("\\", "\\\\").replace('"', '\\"')
        cmd = f'bash -lc "cd \\"{esc}\\"; codex --cd \\"{esc}\\""'
        split_proc = subprocess.run(
            ["tmux", "split-window", flag, "-t", f"{session}:{name}", cmd],
            check=False,
            text=True,
            capture_output=True,
        )
        if split_proc.returncode != 0:
            return False
        subprocess.run(["tmux", "select-layout", "-t", f"{session}:{name}", "tiled"], check=False)
        return True
    except Exception:
        return False


def draw_box(stdscr, y, x, h, w, title=""):
    stdscr.attron(curses.A_DIM)
    stdscr.addstr(y, x, "+" + "-" * (w - 2) + "+")
    for i in range(1, h - 1):
        stdscr.addstr(y + i, x, "|")
        stdscr.addstr(y + i, x + w - 1, "|")
    stdscr.addstr(y + h - 1, x, "+" + "-" * (w - 2) + "+")
    stdscr.attroff(curses.A_DIM)
    if title:
        t = f" {title} "
        if len(t) < w - 2:
            stdscr.addstr(y, x + 2, t[: w - 4])


def tab_label(active: str) -> str:
    labels = []
    for t in TABS:
        labels.append(f"[{t.upper()}]" if t == active else t)
    return "탭: " + " | ".join(labels) + "  (TAB 전환, j/k 워커 스크롤)"


def draw_window_block(stdscr, y: int, x: int, width: int, title: str, lines: list[str], max_lines: int):
    stdscr.attron(curses.A_BOLD)
    stdscr.addstr(y, x, f"[{title}]"[:width])
    stdscr.attroff(curses.A_BOLD)
    arr = [ln for ln in lines if ln.strip()][-max_lines:]
    for i in range(max_lines):
        ln = arr[i] if i < len(arr) else ""
        stdscr.addstr(y + 1 + i, x, ln[:width])


def _targets_for_poll(state: dict) -> list[str]:
    windows = state.get("windows", [])
    cap_view = state.get("cap_view")
    if cap_view:
        return [cap_view[0]]

    tab = state.get("tab", "orchestrator")
    if tab == "orchestrator":
        return [w for w in ("orchestrator", "explorer") if w in windows]
    if tab == "review":
        return ["reviewer"] if "reviewer" in windows else []

    workers = worker_windows(windows)
    start = max(0, int(state.get("worker_offset", 0)))
    return workers[start : start + 3]


def poll_runtime_state(session: str, state: dict, force: bool = False) -> None:
    now = time.time()

    if force or (now - state.get("last_windows_poll", 0.0) >= WINDOWS_POLL_INTERVAL):
        state["windows"] = list_windows(session)
        state["last_windows_poll"] = now

    targets = _targets_for_poll(state)
    if not targets:
        return

    if force or (now - state.get("last_capture_poll", 0.0) >= CAPTURE_POLL_INTERVAL):
        idx = int(state.get("poll_idx", 0)) % len(targets)
        name = targets[idx]
        lines = 220 if state.get("cap_view") else 80
        captures = state.setdefault("captures", {})
        captures[name] = capture_tail(session, name, lines=lines)
        state["poll_idx"] = idx + 1
        state["last_capture_poll"] = now


def cached_tail(state: dict, name: str) -> list[str]:
    return state.get("captures", {}).get(name, ["<수집 중...>"])


def render(stdscr, session: str, repo_root: str, team: str, input_buf: str, log_lines: list[str], state: dict):
    stdscr.erase()
    h, w = stdscr.getmaxyx()

    windows = state.get("windows", [])
    main_n, sub_n, worker_n = classify(windows)

    if h < 28 or w < 90:
        stdscr.addstr(h - 2, 0, "터미널이 작습니다. 창 크기를 키워주세요."[: w - 1])
        stdscr.refresh()
        return

    # Top title / mascot area
    stdscr.addstr(0, 1, "  ^_^")
    stdscr.addstr(1, 1, " (o.o)")
    stdscr.addstr(2, 1, " > ^ <")
    stdscr.attron(curses.A_BOLD)
    stdscr.addstr(1, 10, "COSEX TEAMS 0.1.0")
    stdscr.attroff(curses.A_BOLD)

    # Main logo box
    logo_h = 20
    draw_box(stdscr, 3, 0, logo_h, w, title="")
    for i, line in enumerate(ASCII_LOGO):
        y = 4 + i
        if y >= 3 + logo_h - 1:
            break
        stdscr.addstr(y, 2, line[: w - 4])

    # BOOT INFO
    y0 = 3 + logo_h + 1
    boot_h = 4
    draw_box(stdscr, y0, 0, boot_h, w, title="[ 부트 정보 ]")
    stdscr.addstr(y0 + 1, 2, f"codex-cli        {state['codex_ver']}"[: w - 4])
    stdscr.addstr(y0 + 2, 2, f"작업 루트        {state['git_root']}"[: w - 4])

    # TEAMS
    y1 = y0 + boot_h + 1
    teams_h = 4
    draw_box(stdscr, y1, 0, teams_h, w, title="[ 팀 ]")
    stdscr.addstr(y1 + 1, 2, f"현재 팀  {team}"[: w - 4])
    stdscr.addstr(y1 + 2, 2, f"Main {main_n}   SUB {sub_n}   WORKER {worker_n}"[: w - 4])

    # INFORMATION
    y2 = y1 + teams_h + 1
    info_h = 5
    draw_box(stdscr, y2, 0, info_h, w, title="[ 안내 ]")
    stdscr.addstr(y2 + 1, 2, "도움말 /help     워커 추가 /add worker [n]"[: w - 4])
    stdscr.addstr(y2 + 2, 2, "에이전트 /agent <name> <message>   분할 /split <window> [h|v]"[: w - 4])
    stdscr.addstr(y2 + 3, 2, tab_label(state["tab"])[: w - 4])

    # Snapshot / tab area
    top = y2 + info_h + 1
    box_h = h - top - 4
    if box_h < 8:
        stdscr.refresh()
        return

    cap_view = state.get("cap_view")
    if cap_view:
        win_name, lines = cap_view
        draw_box(stdscr, top, 0, box_h, w, title=f"출력 보기: {win_name} (최근 {lines}) [ESC 닫기]")
        tail = cached_tail(state, win_name)
        inner_h = box_h - 2
        inner_w = w - 2
        tail = tail[-inner_h:]
        for i, line in enumerate(tail):
            stdscr.addstr(top + 1 + i, 1, line[:inner_w])
    else:
        active = state["tab"]
        draw_box(stdscr, top, 0, box_h, w, title=f"실시간 스냅샷: {active.upper()}")
        inner_h = box_h - 2
        inner_w = w - 2

        if active == "orchestrator":
            left = "orchestrator"
            right = "explorer"
            col_w = max(20, inner_w // 2 - 1)
            rows = max(3, inner_h - 1)
            draw_window_block(stdscr, top + 1, 1, col_w, left, cached_tail(state, left), rows)
            draw_window_block(stdscr, top + 1, 2 + col_w, col_w, right, cached_tail(state, right), rows)

        elif active == "review":
            rows = max(3, inner_h - 1)
            draw_window_block(stdscr, top + 1, 1, inner_w, "reviewer", cached_tail(state, "reviewer"), rows)

        else:  # workers
            workers = worker_windows(windows)
            per_worker_h = 8  # title + 7 lines
            visible = max(1, inner_h // per_worker_h)
            max_offset = max(0, len(workers) - visible)
            offset = max(0, min(state["worker_offset"], max_offset))
            state["worker_offset"] = offset

            shown = workers[offset : offset + visible]
            if not shown:
                stdscr.addstr(top + 1, 1, "워커 창이 없습니다.")
            else:
                y0 = top + 1
                for wk in shown:
                    draw_window_block(stdscr, y0, 1, inner_w, wk, cached_tail(state, wk), 7)
                    y0 += per_worker_h
            page = f"워커 {offset + 1}-{min(offset + visible, len(workers))}/{len(workers)}" if workers else "워커 0/0"
            stdscr.addstr(top + box_h - 1, 2, page[: max(1, w - 4)])

    log_y = top + box_h
    draw_box(stdscr, log_y, 0, 3, w, title="로그")
    log = (log_lines[-1] if log_lines else "").strip()
    stdscr.addstr(log_y + 1, 1, log[: w - 2])
    stdscr.addstr(h - 2, 1, "[메인 오케스트레이터에게 지시사항을 말해주세요.]"[: w - 2])
    stdscr.addstr(h - 1, 0, ("YOU > " + input_buf)[: w - 1])
    stdscr.refresh()


def parse_and_execute(session: str, repo_root: str, team: str, cmd: str, log_lines: list[str], state: dict):
    cmd = cmd.strip()

    def log(msg: str):
        log_lines.append(msg)

    windows = state.get("windows", []) or list_windows(session)
    state["windows"] = windows
    agents = [x for x in windows if x not in ("ui", "shell")]

    if not cmd:
        return

    if cmd in ("/quit", "/exit"):
        raise SystemExit(0)

    if cmd == "/help":
        log(HELP.replace("\n", " | "))
        return

    if cmd.startswith("/tab "):
        name = cmd.split(maxsplit=1)[1].strip().lower()
        if name in TABS:
            state["tab"] = name
            log(f"tab -> {name}")
        else:
            log("사용법: /tab orchestrator|workers|review")
        return

    if cmd == "/next":
        state["worker_offset"] += 1
        state["tab"] = "workers"
        log("workers page +1")
        return

    if cmd == "/prev":
        state["worker_offset"] = max(0, state["worker_offset"] - 1)
        state["tab"] = "workers"
        log("workers page -1")
        return

    if cmd.startswith("/cap "):
        parts = cmd.split()
        if len(parts) >= 2:
            name = parts[1]
            lines = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 250
            state["cap_view"] = (name, min(max(lines, 20), 1200))
            log(f"capture {name}")
        else:
            log("사용법: /cap <window> [lines]")
        return

    if cmd.startswith("/add "):
        parts = cmd.split()
        if len(parts) >= 2 and parts[1] == "worker":
            n = parts[2] if len(parts) >= 3 and parts[2].isdigit() else "1"
            ok, detail = run_teams(repo_root, team, f"add worker {n}")
            if ok:
                state["tab"] = "workers"
                log(f"added workers: {n}")
            else:
                msg = detail if detail else "teams.sh add worker failed"
                log(f"추가 실패: {msg}")
        else:
            log("사용법: /add worker [n]")
        return

    if cmd.startswith("/split "):
        parts = cmd.split()
        if len(parts) >= 2:
            win = parts[1]
            orient = parts[2] if len(parts) >= 3 else "v"
            ok = split_window(session, win, orient)
            log(f"분할 {'성공' if ok else '실패'}: {win} ({orient})")
        else:
            log("사용법: /split <window> [h|v]")
        return

    if cmd.startswith("/agent "):
        rest = cmd[len("/agent "):].strip()
        if " " not in rest:
            log("사용법: /agent <window> <message>")
            return
        win, msg = rest.split(" ", 1)
        if win not in agents:
            log(f"없는 창: {win}")
            return
        send_to(session, win, msg)
        log(f"sent to {win}")
        return

    if cmd.startswith("/task "):
        msg = cmd[len("/task "):].strip()
        if not msg:
            log("사용법: /task <message>")
            return
        targets = []
        for name in ("orchestrator", "explorer"):
            if name in agents:
                targets.append(name)
        targets += worker_windows(agents)
        if "reviewer" in agents:
            targets.append("reviewer")
        for target in targets:
            send_to(session, target, f"TASK: {msg}")
        log(f"broadcast -> {', '.join(targets)}")
        return

    # default: send to orchestrator
    if "orchestrator" in agents:
        send_to(session, "orchestrator", cmd)
        log("orchestrator로 전송")
    else:
        log("orchestrator 창을 찾지 못했습니다")


def fallback_loop(session: str, repo_root: str, team: str) -> None:
    log_lines: list[str] = ["curses 사용 불가: 텍스트 UI로 전환"]
    state = {"tab": "orchestrator", "worker_offset": 0, "cap_view": None, "windows": [], "captures": {}}

    while True:
        poll_runtime_state(session, state)
        windows = state.get("windows", [])
        main_n, sub_n, worker_n = classify(windows)
        os.system("clear")
        print("CODEX TEAMS (대체 UI)")
        print(f"team={team} session={session}")
        print(f"Main {main_n} SUB {sub_n} WORKER {worker_n} | tab={state['tab']}")
        print("명령: /help /tab /next /prev /add worker [n] /split <window> [h|v] /agent /task /cap /quit")
        print("")

        cap_view = state.get("cap_view")
        if cap_view:
            name, lines = cap_view
            print(f"[CAPTURE {name} last {lines}]")
            for line in capture_tail(session, name, lines=lines):
                print(line)
            input("Enter를 누르면 캡처를 닫습니다...")
            state["cap_view"] = None
            continue

        tab = state["tab"]
        if tab == "orchestrator":
            for name in ("orchestrator", "explorer"):
                print(f"[{name}]")
                for ln in capture_tail(session, name, lines=10):
                    if ln.strip():
                        print(ln)
                print("")
        elif tab == "review":
            print("[reviewer]")
            for ln in capture_tail(session, "reviewer", lines=14):
                if ln.strip():
                    print(ln)
            print("")
        else:
            workers = worker_windows(windows)
            start = state["worker_offset"]
            shown = workers[start : start + 4]
            for name in shown:
                print(f"[{name}]")
                for ln in capture_tail(session, name, lines=8):
                    if ln.strip():
                        print(ln)
                print("")
            print(f"워커 페이지 {start + 1}-{min(start + 4, len(workers))}/{len(workers)}")

        if log_lines:
            print(f"LOG: {log_lines[-1]}")

        try:
            cmd = input("YOU > ")
        except EOFError:
            # Non-interactive stdin: exit cleanly instead of traceback.
            return
        try:
            parse_and_execute(session, repo_root, team, cmd, log_lines, state)
        except SystemExit:
            return


def main():
    setup_locale()
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", required=True)
    parser.add_argument("--repo", default=os.getcwd(), help="teams.sh location (repo root)")
    parser.add_argument("--team", default=os.environ.get("TEAM", "default"))
    args = parser.parse_args()

    session = args.session
    repo_root = args.repo
    team = args.team

    log_lines: list[str] = []
    state = {
        "tab": "orchestrator",
        "worker_offset": 0,
        "cap_view": None,
        "codex_ver": codex_version(),
        "git_root": git_root(repo_root),
        "windows": [],
        "captures": {},
        "last_windows_poll": 0.0,
        "last_capture_poll": 0.0,
        "poll_idx": 0,
    }

    def curses_main(stdscr):
        try:
            curses.curs_set(1)
        except curses.error:
            pass
        stdscr.nodelay(False)
        stdscr.timeout(20)
        stdscr.keypad(True)

        input_buf = ""
        last_refresh = 0.0

        while True:
            now = time.time()
            poll_runtime_state(session, state)
            if now - last_refresh > 0.08:
                try:
                    render(stdscr, session, repo_root, team, input_buf, log_lines, state)
                except curses.error:
                    pass
                last_refresh = now

            try:
                key = stdscr.get_wch()
            except Exception:
                key = None

            if key is None:
                time.sleep(0.01)
                continue

            if isinstance(key, int):
                ch = key

                if ch == curses.KEY_RESIZE:
                    state["last_windows_poll"] = 0.0
                    state["last_capture_poll"] = 0.0
                    last_refresh = 0.0
                    continue

                if ch in (curses.KEY_BTAB,):
                    idx = TABS.index(state["tab"]) if state["tab"] in TABS else 0
                    state["tab"] = TABS[(idx + 1) % len(TABS)]
                    state["last_capture_poll"] = 0.0
                    last_refresh = 0.0
                    continue

                if ch in (curses.KEY_DOWN,):
                    if state["tab"] == "workers":
                        state["worker_offset"] += 1
                        state["last_capture_poll"] = 0.0
                        last_refresh = 0.0
                    continue

                if ch in (curses.KEY_UP,):
                    if state["tab"] == "workers":
                        state["worker_offset"] = max(0, state["worker_offset"] - 1)
                        state["last_capture_poll"] = 0.0
                        last_refresh = 0.0
                    continue

                if ch in (curses.KEY_ENTER,):
                    cmd = input_buf
                    input_buf = ""
                    try:
                        parse_and_execute(session, repo_root, team, cmd, log_lines, state)
                    except SystemExit:
                        return
                    state["last_windows_poll"] = 0.0
                    state["last_capture_poll"] = 0.0
                    last_refresh = 0.0
                    continue

                if ch in (curses.KEY_BACKSPACE,):
                    input_buf = input_buf[:-1]
                    continue

                continue

            # key is str (Unicode-safe input path)
            s = key

            if s == "\x1b" and state.get("cap_view") is not None:
                state["cap_view"] = None
                continue

            if s == "\t":
                idx = TABS.index(state["tab"]) if state["tab"] in TABS else 0
                state["tab"] = TABS[(idx + 1) % len(TABS)]
                state["last_capture_poll"] = 0.0
                last_refresh = 0.0
                continue

            if s in ("\n", "\r"):
                cmd = input_buf
                input_buf = ""
                try:
                    parse_and_execute(session, repo_root, team, cmd, log_lines, state)
                except SystemExit:
                    return
                state["last_windows_poll"] = 0.0
                state["last_capture_poll"] = 0.0
                last_refresh = 0.0
                continue

            if s in ("\b", "\x7f"):
                input_buf = input_buf[:-1]
                continue

            # Workers tab scroll shortcuts
            if s == "j" and state["tab"] == "workers":
                state["worker_offset"] += 1
                state["last_capture_poll"] = 0.0
                last_refresh = 0.0
                continue

            if s == "k" and state["tab"] == "workers":
                state["worker_offset"] = max(0, state["worker_offset"] - 1)
                state["last_capture_poll"] = 0.0
                last_refresh = 0.0
                continue

            if ord(s) >= 32:
                input_buf += s

    try:
        curses.wrapper(curses_main)
    except curses.error:
        fallback_loop(session, repo_root, team)


if __name__ == "__main__":
    main()
