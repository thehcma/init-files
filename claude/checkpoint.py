#!/usr/bin/env python3
"""Checkpoint and restore the Claude Code sessions running on this host.

Called by the `claude_checkpoint` entrypoint (see claude/README.md, "Checkpoint and restore"). Standard library only; the
iTerm layout half lives in iterm_layout.py because it needs the `iterm2` package from a private venv.

A checkpoint is one JSON file (mode 0600) holding, for every live interactive Claude session:
  * its identity and state, read from the session's own file (~/.claude/sessions/<pid>.json): session id, name,
    working directory, idle/busy status, version;
  * how it was started: the launcher (claude, claude_bhe, claude_brk_commons, claude_brk_tech) and its arguments,
    from the launch record the bashrc wrapper writes (exact), or inferred from the process (marked as such);
  * the shell command that resumes it; and
  * where it sat in iTerm: windows, tabs and the split tree.
Secrets are not stored. Of the environment only the presence of the gateway variables is kept, plus the two non-secret
directories the brk-tech launcher depends on; command-line arguments that look like credentials are left out (see
omit_secret_args).
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import datetime as dt
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

# The bashrc runner behind each launcher (see _init_files_run_session_agent). The launch record stores the runner
# name; the launcher is the interactive command that restart types.
LAUNCHER_BY_RUNNER = {
    "_init_files_claude_bhe_run": "claude_bhe",
    "_init_files_claude_brk_commons_run": "claude_brk_commons",
    "_init_files_claude_brk_tech_run": "claude_brk_tech",
    "_init_files_claude_run": "claude",
}
LAUNCHERS = frozenset(LAUNCHER_BY_RUNNER.values())

# Flags that pick which conversation a start belongs to. A restart supplies its own `--resume <id>`.
SESSION_SELECTING_FLAGS = ("--session-id", "--resume", "-r", "--continue", "-c", "--fork-session", "--from-pr", "--teleport")
SESSION_SELECTING_WITH_VALUE = frozenset({"--session-id", "--resume", "-r", "--from-pr", "--teleport"})

# Environment names read from a process only to tell the launchers apart. Values are kept only for NON_SECRET.
ENV_PROBES = ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "AZURE_CONFIG_DIR", "BRK_TECH_AZURE_CONFIG_DIR", "BRK_TECH_OPS_DIR",
              "CLAUDE_CONFIG_DIR")
NON_SECRET_ENV = frozenset({"AZURE_CONFIG_DIR", "BRK_TECH_AZURE_CONFIG_DIR", "BRK_TECH_OPS_DIR", "CLAUDE_CONFIG_DIR"})


def claude_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def claude_dirs() -> list[Path]:
    """Every configuration directory whose sessions/ is scanned: this shell's (CLAUDE_CONFIG_DIR, else ~/.claude) and the
    extra directories named in INIT_FILES_CLAUDE_EXTRA_CONFIG_DIRS (colon-separated), so sessions kept in another
    configuration directory (CLAUDE_CONFIG_DIR set for just that session) are found when the host lists it. A directory
    that is not named is not scanned: Claude Code gives no way to ask a running process which one it uses."""
    dirs = [claude_dir()]
    dirs += [Path(p) for p in os.environ.get("INIT_FILES_CLAUDE_EXTRA_CONFIG_DIRS", "").split(":") if p]
    seen: list[Path] = []
    for path in dirs:
        if path not in seen:
            seen.append(path)
    return seen


def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "init-files"


def launch_dir() -> Path:
    return Path(os.environ.get("INIT_FILES_CLAUDE_LAUNCH_DIR") or state_dir() / "claude-launch" / host_key())


DEFAULT_KEEP = 5
# A checkpoint the tool wrote: <date>-<time>-<microseconds>.json (older ones: <date>-<time>.json). Nothing else in the directory is ever pruned.
CHECKPOINT_NAME = re.compile(r"^\d{8}-\d{6}(?:-\d{6})?\.json$")


def use_color(fd: int = 1) -> bool:
    """Same rule as lib/error's init_files_use_color: never with NO_COLOR, always with CLICOLOR_FORCE, else only on a
    terminal whose TERM is not dumb. Color is decoration only: every word is the same without it."""
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("CLICOLOR_FORCE", "0") not in ("", "0"):
        return True
    if os.environ.get("TERM") == "dumb":
        return False
    try:
        return os.isatty(fd)
    except OSError:
        return False


def paint(fd: int, code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if use_color(fd) else text


# The palette, shared with browser_profile: bold for headings, 36 (cyan) for names, 32 / 33 / 31 for good / caution /
# bad, 2 (dim) for the detail that is only there to be read when needed.
def heading(fd: int, text: str) -> str:
    return paint(fd, "1", text)


def dim(fd: int, text: str) -> str:
    return paint(fd, "2", text)


STATUS_COLOR = {"idle": "32", "busy": "33"}


def checkpoint_dir() -> Path:
    return Path(os.environ.get("INIT_FILES_CLAUDE_CHECKPOINT_DIR") or Path.home() / "scratch" / "agent-checkpoints")


def keep_count(value: str | None = None) -> int:
    """How many checkpoints to keep per host: --keep, else INIT_FILES_CLAUDE_CHECKPOINT_KEEP, else 5."""
    raw = value or os.environ.get("INIT_FILES_CLAUDE_CHECKPOINT_KEEP") or str(DEFAULT_KEEP)
    if not raw.isdigit() or int(raw) < 1:
        raise SystemExit(f"claude_checkpoint: the number of checkpoints to keep must be a positive integer, got {raw!r}")
    return int(raw)


def stale_checkpoints(host_dir: Path, keep: int, incoming: int = 0, protect: Path | None = None) -> list[Path]:
    """The oldest checkpoints beyond `keep`, counting `incoming` more that are about to be written (the names sort by
    time, so the oldest sort first). Only files the tool named are considered, and `protect` (the one just published)
    is never among them, whatever the clock says."""
    files = sorted(p for p in host_dir.glob("*.json") if CHECKPOINT_NAME.match(p.name))
    excess = len(files) + incoming - keep
    stale: list[Path] = []
    for path in files:
        if len(stale) >= max(excess, 0):
            break
        if protect is not None and path.name == protect.name:
            continue
        stale.append(path)
    return stale


def prune_checkpoints(host_dir: Path, keep: int, dry_run: bool = False, protect: Path | None = None) -> list[Path]:
    stale = stale_checkpoints(host_dir, keep, protect=protect)
    if not dry_run:
        for path in stale:
            try:
                path.unlink()
            except FileNotFoundError:
                pass
    return stale


@contextlib.contextmanager
def host_lock(host_dir: Path) -> Any:
    """An exclusive lock on this host's checkpoint directory, held across write, latest.json and prune, so two saves
    (or a save and a prune) cannot each prune the file the other just published. Released when the process exits."""
    host_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(host_dir, 0o700)
    fd = os.open(host_dir / ".lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def sanitize_host(raw: str) -> str:
    """Same rule as bashrc's _init_files_sanitize_host: first label, then anything outside [A-Za-z0-9._-] becomes _."""
    host = re.sub(r"[^A-Za-z0-9._-]", "_", raw.split(".")[0])
    return host or "unknown-host"


def host_key() -> str:
    """The per-host scope key. The bashrc wrapper passes its own (init_files_host) as CLAUDE_CHECKPOINT_HOST, so the
    directory name always agrees with the rest of init-files; the fallback, for a run outside the wrapper, follows the
    same rules: ComputerName on macOS, termux-<model> on Termux, else the short hostname, sanitized."""
    passed = os.environ.get("CLAUDE_CHECKPOINT_HOST")
    if passed:
        return passed
    if sys.platform == "darwin":
        out = run(["scutil", "--get", "ComputerName"])
        if out.strip():
            return sanitize_host(out.strip())
    if sys.platform == "android" or "com.termux" in os.environ.get("PREFIX", ""):
        model = run(["getprop", "ro.product.model"]).strip()
        if model:
            return sanitize_host(f"termux-{model}")
    return sanitize_host(socket.gethostname())


def run(cmd: list[str], timeout: float = 10.0) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout if proc.returncode == 0 else ""


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def proc_field(pid: int, field: str) -> str:
    return run(["ps", "-ww", "-o", f"{field}=", "-p", str(pid)]).strip()


def proc_args(pid: int) -> tuple[list[str], bool]:
    """The command line of a process, and whether it is exact: from /proc on Linux it is; from ps elsewhere it is not,
    because ps prints the words joined with their quoting already lost."""
    cmdline = Path(f"/proc/{pid}/cmdline")
    try:
        raw = cmdline.read_bytes()
        if raw:
            parts = raw.split(b"\0")
            if parts and parts[-1] == b"":
                parts.pop()  # only the terminator after the last argument; an empty argument in the middle is real
            return [a.decode(errors="replace") for a in parts], True
    except OSError:
        pass
    text = proc_field(pid, "args")
    if not text:
        return [], False
    return parse_ps_args(text), False


def parse_ps_args(text: str) -> list[str]:
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def args_from_ps_safe(args: list[str], exact: bool) -> tuple[list[str], int]:
    """Arguments that can be kept. A ps line is not exact (an inline JSON argument is cut at its spaces, so a token can
    land in a word that does not look secret), so when anything on it looks like a credential, or like quoted text that shlex
    may have cut, every argument is dropped rather than filtered word by word."""
    if exact:
        return args, 0
    # shlex has guessed at the quoting: a word with a quote, brace, backslash or dollar was probably cut or rewritten.
    if any(SECRET_ARG.search(word) or re.search(r"[\"'{}\\$]", word) for word in args):
        return [], 1
    return args, 0


def proc_tty(pid: int) -> str:
    tty = proc_field(pid, "tty")
    return "" if tty in ("", "?", "??") else tty


def ancestors(pid: int, limit: int = 32) -> list[int]:
    chain: list[int] = []
    cur = pid
    while cur > 1 and len(chain) < limit:
        ppid = proc_field(cur, "ppid")
        if not ppid.isdigit() or int(ppid) == cur:
            break
        cur = int(ppid)
        chain.append(cur)
    return chain


def proc_env_hints(pid: int) -> dict[str, Any]:
    """Which launcher-relevant variables a process has. `ps eww` appends the environment to the command line on macOS
    and /proc/<pid>/environ holds it on Linux; both are readable only for our own processes."""
    hints: dict[str, Any] = {}
    environ = Path(f"/proc/{pid}/environ")
    try:
        # Entries are NUL-separated, so a value with spaces (CLAUDE_CONFIG_DIR='/tmp/my claude') is read whole.
        for entry in environ.read_bytes().decode(errors="replace").split("\0"):
            name, sep, value = entry.partition("=")
            if sep and name in ENV_PROBES:
                hints[name] = value if name in NON_SECRET_ENV else True
        return hints
    except OSError:
        pass
    # `ps eww` joins the entries with spaces, so a value is certain only when the next word starts another NAME= entry
    # (or the text ends); an ambiguous one is left out rather than guessed truncated.
    text = run(["ps", "eww", "-o", "command=", "-p", str(pid)])
    for name in ENV_PROBES:
        match = re.search(rf"(?:^|\s){name}=(\S*)(?=$|\s+[A-Za-z_][A-Za-z0-9_]*=|\s*$)", text)
        if not match:
            continue
        hints[name] = match.group(1) if name in NON_SECRET_ENV else True
    return hints


def infer_launcher(hints: dict[str, Any]) -> str:
    """Best guess from the environment alone, used only when there is no launch record.

    claude_brk_tech sets AZURE_CONFIG_DIR / BRK_TECH_OPS_DIR on top of the gateway; claude_brk_commons only the gateway;
    claude_bhe and plain `claude` leave no trace (claude_bhe just clears variables), so those read as `claude`."""
    # BRK_TECH_OPS_DIR is the wrapper's own, and so is an AZURE_CONFIG_DIR that is the wrapper's default
    # (~/.azure-brktech) or BRK_TECH_AZURE_CONFIG_DIR; a different AZURE_CONFIG_DIR alone can be inherited by a plain
    # `claude`, so it does not count.
    azure = hints.get("AZURE_CONFIG_DIR")
    own = hints.get("BRK_TECH_AZURE_CONFIG_DIR")
    if (
        "BRK_TECH_OPS_DIR" in hints
        or (isinstance(azure, str) and (Path(azure).name == ".azure-brktech" or (isinstance(own, str) and azure == own)))
    ):
        return "claude_brk_tech"
    if "ANTHROPIC_BASE_URL" in hints:
        return "claude_brk_commons"
    return "claude"


# An argument that carries a credential (an inline --settings JSON with a token, an --mcp-config with an auth header) is
# never written to a checkpoint or a launch record. The session is marked, and its resume command says so.
# `sk-` counts only as the start of a long key (sk-ant-...), so words like task-runner or disk-1 are not credentials.
SECRET_ARG = re.compile(
    r"token|secret|passw(?:or)?d|api[_-]?key|(?:^|[^a-z])key(?:$|[^a-z])|authorization|bearer|credential|"
    r"(?:^|[^a-z0-9])sk-[a-z0-9_-]{16,}", re.I
)


def omit_secret_args(args: list[str]) -> tuple[list[str], int]:
    """The arguments without any that look like they carry a credential, and how many were dropped. A dropped argument is
    not replayed, so the operator has to add it back by hand. The value of a secret-named option (`--token VALUE`) goes
    with it. A value that was dropped takes its option along only when no safe value follows: `--mcp-config SECRET
    cfg.json` keeps `--mcp-config cfg.json`, `--settings SECRET --model opus` loses `--settings` (a bare one would
    swallow `--model` on resume)."""
    kept: list[str] = []
    dropped = 0
    pending: int | None = None  # index of an option whose values so far were all dropped
    skip_value = False
    for arg in args:
        if skip_value:
            skip_value = False
            if not arg.startswith("-"):
                continue
        if SECRET_ARG.search(arg):
            dropped += 1
            if arg.startswith("-"):
                skip_value = "=" not in arg
            elif kept and kept[-1] in VARIADIC_FLAGS and pending is None:
                pending = len(kept) - 1
            elif kept and kept[-1] in VALUE_FLAGS:
                del kept[-1]  # a scalar option has one value; without it the option would swallow the next word
            continue
        if pending is not None:
            if arg.startswith("-"):
                del kept[pending]
            pending = None
        kept.append(arg)
    if pending is not None:
        del kept[pending]
    return kept, dropped


# Options of `claude --help` that take a value, so the word after one is its value and not a prompt. Variadic ones
# (`<x...>`) also take every following word up to the next option, as claude itself reads them.
VALUE_FLAGS = frozenset({
    "--agent", "--agents", "--autocompact", "--betas", "--cloud", "--debug-file", "--effort", "--environment",
    "--fallback-model", "--input-format", "--json-schema", "--max-budget-usd", "--model", "-n", "--name",
    "--output-format", "--permission-mode", "--permission-prompts", "--plugin-dir", "--plugin-url",
    "--prompt-suggestions", "--remote-control", "--remote-control-session-name-prefix", "--setting-sources",
    "--settings", "--system-prompt", "--system-prompt-file", "--append-system-prompt", "--append-system-prompt-file",
    "--system-prompt-snapshot", "-w", "--worktree", "-d", "--debug",
})
VARIADIC_FLAGS = frozenset({
    "--add-dir", "--allowedTools", "--allowed-tools", "--disallowedTools", "--disallowed-tools", "--file",
    "--mcp-config", "--tools",
})


def restart_env(hints: dict[str, Any], launcher: str = "claude") -> dict[str, str]:
    """The non-secret variables a resume needs. claude_brk_tech reads its own inputs (BRK_TECH_OPS_DIR, and
    BRK_TECH_AZURE_CONFIG_DIR, which it exports as AZURE_CONFIG_DIR), so the running session's values go back under
    those names: otherwise the wrapper picks its defaults and its own `cd` overrides the saved working directory."""
    env: dict[str, str] = {}
    value = hints.get("CLAUDE_CONFIG_DIR")
    if isinstance(value, str) and value:
        env["CLAUDE_CONFIG_DIR"] = value
    if launcher == "claude_brk_tech":
        ops = hints.get("BRK_TECH_OPS_DIR")
        if isinstance(ops, str) and ops:
            env["BRK_TECH_OPS_DIR"] = ops
        azure = hints.get("AZURE_CONFIG_DIR")
        if isinstance(azure, str) and azure:
            env["BRK_TECH_AZURE_CONFIG_DIR"] = azure
    return env


def strip_session_flags(args: list[str]) -> list[str]:
    """Drop the flags that select a conversation (and their values) and the initial prompt, keeping the other options,
    including any that come after the prompt (`claude "fix it" --model opus`). The prompt is a word that is neither an
    option nor an option's value, and everything from a `--` on is positional: with --resume a positional prompt is sent
    as a new message, so replaying it would submit it again into the resumed conversation."""
    out: list[str] = []
    index = 0
    while index < len(args):
        arg = args[index]
        flag = arg.split("=", 1)[0]
        if arg == "--":
            break
        if not arg.startswith("-"):
            index += 1  # the initial prompt
            continue
        if flag in SESSION_SELECTING_FLAGS:
            index += 1
            if "=" not in arg and flag in SESSION_SELECTING_WITH_VALUE:
                # A value-taking flag consumes the next word unless that is another option (`--resume` alone).
                if index < len(args) and not args[index].startswith("-"):
                    index += 1
            continue
        out.append(arg)
        index += 1
        if "=" in arg:
            continue
        if flag in VARIADIC_FLAGS or flag in VALUE_FLAGS:
            while index < len(args) and not args[index].startswith("-"):
                out.append(args[index])
                index += 1
                if flag not in VARIADIC_FLAGS:
                    break
    return out


def parse_launch_record(path: Path) -> dict[str, Any] | None:
    """Read one record written by the bashrc wrapper: NUL-separated `name=value` fields (runner, cwd, started_at) then
    one `arg=value` per argument. The file name is the pid of the shell that launched claude."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if not path.stem.isdigit():
        return None
    record: dict[str, Any] = {"shell_pid": int(path.stem), "args": []}
    for field in raw.split(b"\0"):
        if not field:
            continue
        name, sep, value = field.decode(errors="replace").partition("=")
        if not sep:
            continue
        if name == "arg":
            record["args"].append(value)
        elif name == "omitted":
            record["omitted"] = int(value) if value.isdigit() else 0
        elif name == "started_at":
            record[name] = int(value) if value.isdigit() else 0
        else:
            record[name] = value
    return record if "runner" in record else None


def process_start(pid: int) -> float | None:
    """When a process started, as epoch seconds, from ps's elapsed time ([[dd-]hh:]mm:ss, which macOS and Linux both
    print). None when the process is gone or ps says something unreadable."""
    text = proc_field(pid, "etime")
    if not text:
        return None
    days, _, rest = text.rpartition("-")
    try:
        parts = [int(x) for x in rest.split(":")]
        seconds = 0
        for part in parts:
            seconds = seconds * 60 + part
        return time.time() - (int(days or 0) * 86400 + seconds)
    except ValueError:
        return None


def session_predates_process(started_ms: float, process_start_s: float) -> bool:
    """True when a session file's start time is clearly earlier than the process that now has its pid."""
    return started_ms / 1000 < process_start_s - RECORD_START_SLACK_S


# A record's recorded time and the shell's start time are read a moment apart, and ps rounds to whole seconds.
RECORD_START_SLACK_S = 5


def record_is_live(record: dict[str, Any]) -> bool:
    """A record is trusted only while the shell that wrote it is the same process: alive, and started no later than the
    record. A killed shell leaves its file behind, and its pid can be given to a new shell that launched claude some
    other way; that shell started after the record was written, so the record is not its."""
    start = process_start(record["shell_pid"])
    if start is None:
        return False
    written = record.get("started_at")
    return not isinstance(written, (int, float)) or start <= written + RECORD_START_SLACK_S


def read_launch_records(prune: bool = False) -> list[dict[str, Any]]:
    """The launch records whose shell is still the one that wrote them. With prune, the files of the others are removed,
    so records of killed shells (a closed iTerm window never runs the shell's trap) do not pile up."""
    records: list[dict[str, Any]] = []
    for path in sorted(launch_dir().glob("*.rec")):
        record = parse_launch_record(path)
        if record is not None and record_is_live(record):
            records.append(record)
        elif prune and record is not None:
            try:
                path.unlink()
            except OSError:
                pass
    return records


def launch_record_for(pid: int, records: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The newest record whose shell is an ancestor of the claude process, which is how a record is tied to a session
    without trusting a reused tty."""
    chain = set(ancestors(pid))
    matches = [r for r in records if r["shell_pid"] in chain]
    if not matches:
        return None
    return max(matches, key=lambda r: r.get("started_at", 0))


def quote(words: list[str]) -> str:
    return " ".join(shlex.quote(w) for w in words)


def restart_command(launcher: str, extra_args: list[str], session_id: str, cwd: str, env: dict[str, str] | None = None) -> str:
    """What to type into a fresh shell: change to the working directory, then the same launcher resuming the session,
    with the non-secret environment the session ran under (today only CLAUDE_CONFIG_DIR, so a session kept in another
    configuration directory is found)."""
    words = [launcher, *extra_args, "--resume", session_id]
    prefix = "".join(f"{name}={shlex.quote(value)} " for name, value in (env or {}).items())
    return f"cd {shlex.quote(cwd)} && {prefix}{quote(words)}"


def describe_session(path: Path, records: list[dict[str, Any]]) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    pid = data.get("pid")
    session_id = data.get("sessionId")
    if not isinstance(pid, int) or not isinstance(session_id, str) or not pid_alive(pid):
        return None
    started = data.get("startedAt")
    begun = process_start(pid)
    if isinstance(started, (int, float)) and begun is not None and session_predates_process(started, begun):
        # The file belongs to an earlier process that had this pid; the new one has not rewritten it yet.
        return None
    args, exact = proc_args(pid)
    if not args or Path(args[0]).name != "claude":
        # The pid was reused by something else, or the session file outlived its process.
        return None
    cwd = data.get("cwd") or ""
    record = launch_record_for(pid, records)
    hints = proc_env_hints(pid)
    if record is not None:
        launcher = LAUNCHER_BY_RUNNER.get(str(record.get("runner")), str(record.get("launcher") or "claude"))
        source = "record"
        argv = [str(a) for a in record.get("args", [])]
        cwd = record.get("cwd") or cwd
        omitted_by_record = int(record.get("omitted") or 0)
    else:
        launcher = infer_launcher(hints)
        source = "inferred"
        argv, omitted_by_record = args_from_ps_safe(args[1:], exact)
    # Credentials never leave this function; the conversation-selecting flags are dropped because the resume command
    # supplies its own. `cwd` is the session file's; `restart.cwd` is the launch record's (the directory the wrapper
    # was run from) and is the one resume changes into.
    argv, dropped = omit_secret_args(argv)
    process_args, _ = omit_secret_args(args_from_ps_safe(args[1:], exact)[0])
    extra = strip_session_flags(argv)
    return {
        "session_id": session_id,
        "pid": pid,
        "name": data.get("name"),
        "name_source": data.get("nameSource"),
        "cwd": data.get("cwd") or cwd,
        "status": data.get("status"),
        "kind": data.get("kind"),
        "entrypoint": data.get("entrypoint"),
        "version": data.get("version"),
        "started_at": data.get("startedAt"),
        "updated_at": data.get("updatedAt"),
        "tty": proc_tty(pid),
        "messaging_socket": data.get("messagingSocketPath"),
        "process_args": process_args,
        "omitted_args": dropped + omitted_by_record,
        "launcher": {"command": launcher, "source": source, "args": extra, "env_hints": hints},
        "restart": {"cwd": cwd, "shell_command": restart_command(launcher, extra, session_id, cwd, restart_env(hints, launcher))},
    }


def collect_sessions(prune_records: bool = False) -> list[dict[str, Any]]:
    records = read_launch_records(prune=prune_records)
    found: list[dict[str, Any]] = []
    seen_pids: set[int] = set()
    for config in claude_dirs():
        for path in sorted((config / "sessions").glob("*.json")):
            info = describe_session(path, records)
            if info is not None and info.get("kind") in (None, "interactive") and info["pid"] not in seen_pids:
                seen_pids.add(info["pid"])
                found.append(info)
    found.sort(key=lambda s: (s["tty"], s["pid"]))
    return found


def init_files_commit() -> str:
    root = Path(__file__).resolve().parent.parent
    return run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"]).strip()


def merge_responses(sessions: list[dict[str, Any]], responses: dict[str, Any]) -> None:
    """Attach each agent's answer to the notice (what it was doing, what is next, what a restart loses) to its session.
    Keys are session ids (a unique prefix of at least 8 characters is accepted); unknown keys are ignored."""
    for key, reply in responses.items():
        matches = [s for s in sessions if s["session_id"] == key or (len(key) >= 8 and s["session_id"].startswith(key))]
        if len(matches) == 1:
            matches[0]["agent_reply"] = reply


def collect(
    layout: dict[str, Any] | None, responses: dict[str, Any] | None = None, prune_records: bool = False
) -> dict[str, Any]:
    sessions = collect_sessions(prune_records)
    if responses:
        merge_responses(sessions, responses)
    return {
        "version": SCHEMA_VERSION,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "host": host_key(),
        "user": os.environ.get("USER") or "",
        "platform": sys.platform,
        "init_files_commit": init_files_commit(),
        "claude_sessions": sessions,
        "iterm": layout,
    }


def write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    existed = path.parent.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Make private only a directory this tool owns: the per-host checkpoint directory, or one it just created. An
    # existing directory the caller chose with --output (/tmp, a home directory) keeps its mode.
    root = checkpoint_dir().resolve()
    if not existed or root == path.parent.resolve() or root in path.parent.resolve().parents:
        os.chmod(path.parent, 0o700)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def default_checkpoint_path(host: str, stamp: str) -> Path:
    return checkpoint_dir() / host / f"{stamp}.json"


# Launchers were once hyphenated functions (claude-brk-commons); the shell now defines only the underscore names, so a
# checkpoint written before the rename would type a command the shell does not know ("command not found").
LEGACY_LAUNCHERS = {
    "claude-bhe": "claude_bhe",
    "claude-brk-commons": "claude_brk_commons",
    "claude-brk-tech": "claude_brk_tech",
}
# The restart command is `cd <cwd> && [NAME=value ...] <launcher> <args>`: only the launcher word is rewritten, never a
# directory, an argument or an environment value that happens to contain the old name.
SHELL_WORD = r"(?:'[^']*'|\"[^\"]*\"|[^\s'\"])+"
LEGACY_LAUNCHER_WORD = re.compile(
    r"^((?:[A-Za-z_][A-Za-z0-9_]*=" + SHELL_WORD + r"\s+)*)(" + "|".join(map(re.escape, LEGACY_LAUNCHERS)) + r")(?=\s|$)"
)


def migrate_launchers(data: dict[str, Any]) -> dict[str, Any]:
    """Rewrite legacy hyphenated launcher names in a loaded checkpoint to the current underscore names, in the launcher
    field and in the launcher word of the restart command."""
    for sess in data.get("claude_sessions", []):
        launcher = sess.get("launcher")
        if not isinstance(launcher, dict) or launcher.get("command") not in LEGACY_LAUNCHERS:
            continue
        launcher["command"] = LEGACY_LAUNCHERS[launcher["command"]]
        restart = sess.get("restart")
        if not isinstance(restart, dict) or not isinstance(restart.get("shell_command"), str):
            continue
        command, cwd = restart["shell_command"], restart.get("cwd")
        head = f"cd {shlex.quote(cwd)} && " if isinstance(cwd, str) else ""
        if head and command.startswith(head):
            restart["shell_command"] = head + LEGACY_LAUNCHER_WORD.sub(
                lambda m: m.group(1) + LEGACY_LAUNCHERS[m.group(2)], command[len(head):], count=1
            )
    return data


def load_checkpoint(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or data.get("version") != SCHEMA_VERSION:
        raise SystemExit(f"claude_checkpoint: {path} is not a version {SCHEMA_VERSION} checkpoint")
    return migrate_launchers(data)


def resolve_checkpoint(arg: str | None) -> Path:
    if arg:
        # Resolved once, through any symlink (latest.json), so every later step reads the same file.
        return Path(arg).expanduser().resolve()
    latest = checkpoint_dir() / host_key() / "latest.json"
    if not latest.exists():
        raise SystemExit(f"claude_checkpoint: no checkpoint for this host yet ({latest} is missing)")
    return latest.resolve()


def pane_sessions(checkpoint: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """(tty -> the session that gets that pane, the sessions that get none). Two live sessions can share a tty (one
    suspended, a second started in the same pane); the first keeps the pane and the others are restored in a window of
    their own, so none is silently left out."""
    chosen: dict[str, dict[str, Any]] = {}
    rest: list[dict[str, Any]] = []
    for sess in checkpoint.get("claude_sessions", []):
        tty = f"/dev/{sess['tty']}" if sess.get("tty") else ""
        if tty and tty not in chosen:
            chosen[tty] = sess
        else:
            rest.append(sess)
    return chosen, rest


def pane_plan(checkpoint: dict[str, Any]) -> dict[str, str]:
    """tty -> the command to type into the restored pane. Claude panes resume the session; every other pane just
    returns to its directory."""
    return {tty: sess["restart"]["shell_command"] for tty, sess in pane_sessions(checkpoint)[0].items()}


def layout_ttys(layout: dict[str, Any] | None) -> set[str]:
    found: set[str] = set()

    def walk(node: dict[str, Any]) -> None:
        if node.get("type") == "pane":
            found.add(node.get("tty") or "")
        for child in node.get("children", []):
            walk(child)

    for window in (layout or {}).get("windows", []):
        for tab in window.get("tabs", []):
            walk(tab["root"])
    return found


def orphan_sessions(checkpoint: dict[str, Any]) -> list[dict[str, Any]]:
    """Sessions with no pane in the recorded layout: another terminal app, a window iTerm does not report, no tty at
    all, or a tty another session already took."""
    chosen, rest = pane_sessions(checkpoint)
    known = layout_ttys(checkpoint.get("iterm"))
    found = rest + [sess for tty, sess in chosen.items() if tty not in known]
    return sorted(found, key=lambda sess: (sess.get("tty") or "", sess["session_id"]))


def orphan_commands(checkpoint: dict[str, Any], commands: dict[str, str] | None = None) -> list[str]:
    """Resume commands of the orphan sessions, so restore opens them in a tab of their own instead of dropping them."""
    return [sess["restart"]["shell_command"] for sess in orphan_sessions(checkpoint)]


def render_layout(checkpoint: dict[str, Any], fd: int = 1) -> list[str]:
    """The recorded iTerm layout as an indented tree, each pane labeled with the Claude session in it (id, launcher,
    name) or else the program it ran, so a dry run shows what restore would rebuild and which command goes where."""
    by_tty = pane_sessions(checkpoint)[0]
    lines: list[str] = []

    def walk(node: dict[str, Any], indent: str) -> None:
        if node.get("type") == "pane":
            sess = by_tty.get(node.get("tty") or "")
            if sess:
                label = (f"claude {paint(fd, '36', sess['session_id'][:8])} [{sess['launcher']['command']}] "
                         f"{sess.get('name') or ''}").rstrip()
            else:
                label = dim(fd, f"shell ({node.get('job') or '?'}) in {node.get('cwd') or '?'}")
            lines.append(f"{indent}- {dim(fd, str(node.get('cols', 0)) + 'x' + str(node.get('rows', 0)))}  {label}")
            return
        lines.append(f"{indent}{heading(fd, 'side by side' if node.get('vertical') else 'stacked')}:")
        for child in node.get("children", []):
            walk(child, indent + "  ")

    layout = checkpoint.get("iterm")
    for w_index, window in enumerate((layout or {}).get("windows", []), start=1):
        frame = window.get("frame", {})
        lines.append(
            f"{heading(fd, f'window {w_index}')}  at {frame.get('x')},{frame.get('y')}"
            f"  size {frame.get('w')}x{frame.get('h')}"
        )
        for tab in window.get("tabs", []):
            walk(tab["root"], "    ")
    for sess in orphan_sessions(checkpoint):
        lines.append(paint(fd, "33", "no pane in the layout (restored in a window of its own): claude "
                                     f"{sess['session_id'][:8]}"))
    return lines


def format_summary(checkpoint: dict[str, Any], fd: int = 1) -> str:
    lines = [
        f"{heading(fd, 'checkpoint')} {checkpoint.get('created_at')} on {paint(fd, '36', str(checkpoint.get('host')))}"
        f" ({len(checkpoint.get('claude_sessions', []))} Claude session(s))"
    ]
    for sess in checkpoint.get("claude_sessions", []):
        launcher = sess["launcher"]
        status = str(sess.get("status") or "?")
        # Pad first, then color: the escape codes would otherwise count towards the column width.
        status_cell = paint(fd, STATUS_COLOR.get(status, "2"), f"{status:<5}")
        lines.append(
            f"  {paint(fd, '36', sess['session_id'][:8])}  {status_cell} {sess.get('tty') or '-':<8}"
            f" {launcher['command']} {dim(fd, '(' + launcher['source'] + ')')}  {sess.get('name') or ''}"
        )
        lines.append(f"      {dim(fd, sess['restart']['shell_command'])}")
        if sess.get("omitted_args"):
            lines.append(
                "      " + paint(fd, "33", f"{sess['omitted_args']} argument(s) were left out because they looked like "
                                           "credentials or could not be read exactly: add them back by hand")
            )
        reply = sess.get("agent_reply")
        if reply:
            text = reply if isinstance(reply, str) else json.dumps(reply)
            lines.append(f"      agent: {text[:200]}")
    layout = checkpoint.get("iterm")
    if layout:
        windows = layout.get("windows", [])
        tabs = sum(len(w.get("tabs", [])) for w in windows)
        lines.append(f"  iTerm layout: {len(windows)} window(s), {tabs} tab(s)")
    else:
        lines.append("  iTerm layout: not recorded")
    return "\n".join(lines)


def cmd_collect(args: argparse.Namespace) -> int:
    layout = None
    if args.layout_file:
        layout = json.loads(Path(args.layout_file).read_text())
    responses = json.loads(Path(args.responses).read_text()) if args.responses else None
    checkpoint = collect(layout, responses, prune_records=not args.dry_run)
    # Microseconds in the name, so two saves in the same second are two files, not one replaced by the other.
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = Path(args.output).expanduser() if args.output else default_checkpoint_path(checkpoint["host"], stamp)
    keep = keep_count(args.keep)
    if args.dry_run:
        print(f"{heading(1, 'dry run')}: nothing written; a real save would write {path}")
        if not args.output:
            doomed = stale_checkpoints(path.parent, keep, incoming=1)
            print(f"keeps the newest {keep} checkpoints per host; a real save would remove {len(doomed)}"
                  + (": " + ", ".join(p.name for p in doomed) if doomed else ""))
        print(format_summary(checkpoint))
        if checkpoint.get("iterm"):
            print(f"\n{heading(1, 'iTerm layout that restore would rebuild')}:")
            print("\n".join(render_layout(checkpoint)))
        if args.json:
            print("\nfull checkpoint JSON:")
            print(json.dumps(checkpoint, indent=2, sort_keys=True))
        return 0
    if args.output:
        write_json_atomic(path, checkpoint)
    else:
        with host_lock(path.parent):
            write_json_atomic(path, checkpoint)
            latest = path.parent / "latest.json"
            tmp_link = path.parent / f".latest.{os.getpid()}"
            tmp_link.unlink(missing_ok=True)  # a leftover from a save that crashed with this pid
            tmp_link.symlink_to(path.name)
            os.replace(tmp_link, latest)
            removed = prune_checkpoints(path.parent, keep, protect=path)
        if removed:
            print(f"removed {len(removed)} older checkpoint(s), keeping the newest {keep}", file=sys.stderr)
    print(path)
    print(format_summary(checkpoint, fd=2), file=sys.stderr)
    return 0


def cmd_prune(args: argparse.Namespace) -> int:
    host_dir = checkpoint_dir() / host_key()
    # The file latest.json names is never removed, so show/commands/restore with no argument keep working.
    keep = keep_count(args.keep)
    if args.dry_run or not host_dir.is_dir():
        latest = host_dir / "latest.json"
        protect = Path(os.readlink(latest)) if latest.is_symlink() else None
        removed = prune_checkpoints(host_dir, keep, dry_run=True, protect=protect)
    else:
        with host_lock(host_dir):
            latest = host_dir / "latest.json"
            protect = Path(os.readlink(latest)) if latest.is_symlink() else None
            removed = prune_checkpoints(host_dir, keep, protect=protect)
    verb = "would remove" if args.dry_run else "removed"
    print(f"{heading(1, verb)} {len(removed)} checkpoint(s) in {host_dir}"
          + "".join(f"\n  {dim(1, p.name)}" for p in removed))
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    checkpoint = load_checkpoint(resolve_checkpoint(args.file))
    print(format_summary(checkpoint))
    if args.layout:
        print(f"\n{heading(1, 'iTerm layout that restore would rebuild')}:")
        print("\n".join(render_layout(checkpoint)) if checkpoint.get("iterm") else "  (none recorded)")
    return 0


def cmd_resolve(args: argparse.Namespace) -> int:
    """The path restore should read, resolved once, so every later step uses the same file."""
    path = resolve_checkpoint(args.file)
    if not path.is_file():
        raise SystemExit(f"claude_checkpoint: {path} does not exist")
    print(path)
    return 0


def cmd_snapshot(args: argparse.Namespace) -> int:
    """Copy the latest checkpoint to --to and print the file it was, resolving and copying under the writer's lock, so a
    save that publishes a newer latest.json and prunes the old one cannot slip in between."""
    host_dir = checkpoint_dir() / host_key()
    if not host_dir.is_dir():
        raise SystemExit(f"claude_checkpoint: no checkpoint for this host yet ({host_dir / 'latest.json'} is missing)")
    with host_lock(host_dir):
        src = resolve_checkpoint(None)
        # Owner-only whatever the umask and whatever mode an existing destination had: the file holds private paths and
        # launch arguments. The destination is opened without truncating, compared with the source by identity (a
        # symlink or a hard link to the checkpoint is the same file), and only then truncated, so `--to latest.json`
        # cannot empty the checkpoint it is copying.
        with open(src, "rb") as src_file:
            fd = os.open(args.to, os.O_WRONLY | os.O_CREAT, 0o600)
            with os.fdopen(fd, "wb") as dst:
                a, b = os.fstat(dst.fileno()), os.fstat(src_file.fileno())
                if (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino):
                    raise SystemExit(f"claude_checkpoint: --to {args.to} is the checkpoint being copied ({src})")
                os.fchmod(dst.fileno(), 0o600)
                dst.truncate(0)
                shutil.copyfileobj(src_file, dst)
    print(src)
    return 0


def cmd_commands(args: argparse.Namespace) -> int:
    for sess in load_checkpoint(resolve_checkpoint(args.file)).get("claude_sessions", []):
        print(sess["restart"]["shell_command"])
    return 0


def session_names(checkpoint: dict[str, Any]) -> dict[str, str]:
    """tty device -> the session's name, which restore uses as that pane's title."""
    return {tty: s["name"] for tty, s in pane_sessions(checkpoint)[0].items() if s.get("name")}


def cmd_plan(args: argparse.Namespace) -> int:
    """The pane plan as JSON, for iterm_layout.py build."""
    checkpoint = load_checkpoint(resolve_checkpoint(args.file))
    commands = pane_plan(checkpoint)
    ids = {s["restart"]["shell_command"]: s["session_id"] for s in checkpoint.get("claude_sessions", [])}
    json.dump({"layout": checkpoint.get("iterm"), "commands": commands, "names": session_names(checkpoint),
               "orphans": orphan_commands(checkpoint, commands), "session_ids": ids},
              sys.stdout)
    sys.stdout.write("\n")
    return 0


NOTICE_TEMPLATE = (
    "Heads-up from claude_checkpoint on {host}: a checkpoint of every Claude session on this host is being taken "
    "and this host's terminals will be shut down shortly, then restored with `--resume`. Please conclude your "
    "state now: stop starting new long-running work, finish or park what is in flight, and reply in at most 4 "
    "lines with (1) what you are doing, (2) what you would do next, (3) anything a restart would lose "
    "(background tasks, monitors, scheduled wakeups, uncommitted or unpushed work), (4) whether you are safe to "
    "stop now. Your conversation itself is kept and resumed."
)


def cmd_notice(args: argparse.Namespace) -> int:
    """The notice text and the live sessions to deliver it to, as JSON.

    Delivery is not done here: Claude Code documents no way for a script to post into another session (the inbox
    socket's message format is not public), only the agent-side SendMessage tool. So the agent that runs this command
    sends the message to each recipient, collects the replies into a JSON file keyed by session id, and passes it to
    `claude_checkpoint save --responses FILE`."""
    own_socket = os.environ.get("CLAUDE_CODE_MESSAGING_SOCKET", "")
    recipients = []
    for sess in collect_sessions():
        recipients.append(
            {
                "session_id": sess["session_id"],
                "name": sess.get("name"),
                "pid": sess["pid"],
                "status": sess.get("status"),
                "messaging_socket": sess.get("messaging_socket"),
                "self": bool(own_socket) and sess.get("messaging_socket") == own_socket,
            }
        )
    message = args.message or NOTICE_TEMPLATE.format(host=host_key())
    json.dump({"message": message, "recipients": recipients}, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


# Its own exit status, so a caller can tell a clash from the SystemExit(1) of an unreadable or missing checkpoint.
CONFLICT_EXIT = 10


def cmd_conflicts(args: argparse.Namespace) -> int:
    """Session ids in a checkpoint that are live right now. Resuming one a second time would run the same conversation
    in two terminals at once, so restore refuses while any are live."""
    live = {s["session_id"] for s in collect_sessions()}
    clash = [s["session_id"] for s in load_checkpoint(resolve_checkpoint(args.file)).get("claude_sessions", [])
             if s["session_id"] in live]
    print("\n".join(clash))
    return CONFLICT_EXIT if clash else 0


def cmd_omitted(args: argparse.Namespace) -> int:
    """Session ids (short) of a checkpoint whose arguments were left out, so restore does not type them unattended."""
    for sess in load_checkpoint(resolve_checkpoint(args.file)).get("claude_sessions", []):
        if sess.get("omitted_args"):
            print(sess["session_id"][:8])
    return 0


def cmd_offer(args: argparse.Namespace) -> int:
    """Whether a checkpoint is worth offering now (used at the end of a session): exit 0, with a one-line reason on
    stdout, when other sessions are still running and the newest checkpoint is older than --min-age seconds (or none
    exists); exit 1 otherwise. The session that is ending has already exited, so every live session is an other."""
    live = len(collect_sessions())
    if not live:
        return 1
    host_dir = checkpoint_dir() / host_key()
    latest = host_dir / "latest.json"
    age_note = "no checkpoint yet"
    age = None
    if host_dir.is_dir():
        # Under the writer's lock: a save that swaps latest.json and prunes the old target cannot interleave with the
        # resolve and the stat. A link that dangles anyway (a file removed by hand) counts as no checkpoint.
        with host_lock(host_dir):
            try:
                age = time.time() - latest.resolve(strict=True).stat().st_mtime
            except FileNotFoundError:
                age = None
    if age is not None:
        if age < args.min_age:
            return 1
        age_note = f"the last checkpoint is {int(age // 60)} min old"
    print(f"{live} Claude session{'s' if live != 1 else ''} still running, {age_note}")
    return 0


def cmd_is_live(args: argparse.Namespace) -> int:
    """Exit CONFLICT_EXIT when the given session id is running now, else 0 (used by restore just before it types)."""
    return CONFLICT_EXIT if args.session_id in {s["session_id"] for s in collect_sessions()} else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="checkpoint.py")
    sub = parser.add_subparsers(dest="command", required=True)
    p_collect = sub.add_parser("collect", help="write a checkpoint of the live sessions")
    p_collect.add_argument("--output", help="write here instead of the per-host directory")
    p_collect.add_argument("--layout-file", help="iTerm layout JSON from iterm_layout.py dump")
    p_collect.add_argument("--responses", help="JSON {session id: reply} gathered from the agents after the notice")
    p_collect.add_argument("--keep", help=f"checkpoints to keep per host (default {DEFAULT_KEEP})")
    p_collect.add_argument("--dry-run", action="store_true", help="show what would be saved, write nothing")
    p_collect.add_argument("--json", action="store_true", help="with --dry-run, also print the full JSON")
    p_collect.set_defaults(func=cmd_collect)
    p_prune = sub.add_parser("prune", help="remove this host's oldest checkpoints beyond the newest N")
    p_prune.add_argument("--keep", help=f"checkpoints to keep (default {DEFAULT_KEEP})")
    p_prune.add_argument("--dry-run", action="store_true")
    p_prune.set_defaults(func=cmd_prune)
    p_live = sub.add_parser("is-live", help="exit 10 when a session id is running now")
    p_live.add_argument("session_id")
    p_live.set_defaults(func=cmd_is_live)
    p_snap = sub.add_parser("snapshot", help="copy the latest checkpoint to --to under the writer's lock; print its path")
    p_snap.add_argument("--to", required=True)
    p_snap.set_defaults(func=cmd_snapshot)
    p_offer = sub.add_parser("offer", help="exit 0 when a checkpoint is worth offering now (end of a session)")
    p_offer.add_argument("--min-age", type=int, default=1800, help="seconds since the last checkpoint (default 1800)")
    p_offer.set_defaults(func=cmd_offer)
    p_notice = sub.add_parser("notice", help="print the shutdown notice and its recipients as JSON")
    p_notice.add_argument("--message", help="replace the default notice text")
    p_notice.set_defaults(func=cmd_notice)
    for name, func, text in (
        ("show", cmd_show, "summarize a checkpoint"),
        ("resolve", cmd_resolve, "print the checkpoint file restore would read"),
        ("commands", cmd_commands, "print the resume command of each session"),
        ("plan", cmd_plan, "print the restore plan as JSON"),
        ("omitted", cmd_omitted, "list sessions whose arguments were left out"),
        ("conflicts", cmd_conflicts, "list checkpointed sessions that are live now (exit 10 when any)"),
    ):
        p = sub.add_parser(name, help=text)
        p.add_argument("file", nargs="?")
        if name == "show":
            p.add_argument("--layout", action="store_true", help="also print the iTerm layout tree")
        p.set_defaults(func=func)
    return parser


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
