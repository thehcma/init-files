#!/usr/bin/env python3
"""Read and rebuild the iTerm2 window / tab / split layout through iTerm's Python API.

Needs the `iterm2` package (a pinned install in the private venv `claude_checkpoint setup` creates) and iTerm's
Python API enabled (Settings > General > Magic > Enable Python API). macOS only.

  iterm_layout.py dump                 print the layout as JSON on stdout
  iterm_layout.py build [--no-run]     read the restore plan (checkpoint.py plan) on stdin and recreate the layout

A layout is {"windows": [{"frame": {x, y, w, h}, "tabs": [{"title", "root": NODE}]}]} where NODE is
{"type": "split", "vertical": bool, "children": [NODE, ...]} or
{"type": "pane", "tty": "/dev/ttysNNN", "cwd": str, "job": str, "title": str, "cols": int, "rows": int}.
`vertical` means the children sit side by side, as in iTerm's own splitter.

The tree walk and the operation order (plan_build) are plain functions with no iTerm dependency, so they are tested
without iTerm; only dump_layout / build_layout touch the API.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shlex
import subprocess
import sys
from typing import Any

SPLIT = "split"
PANE = "pane"


def plan_build(node: dict[str, Any], path: tuple[int, ...] = ()) -> list[dict[str, Any]]:
    """The ordered operations that rebuild a tree from one starting pane.

    Panes are named by the path of the tree node they end up holding. A splitter first aliases its own pane to its
    first child, then creates its other children (each split off the previous sibling, in the splitter's direction, so
    they land in order), and only then does each child recurse, so a nested split in the other direction never changes
    where a later sibling goes. A lone pane needs no operation.
    """
    if node["type"] == PANE:
        return []
    ops: list[dict[str, Any]] = [{"op": "alias", "from": list(path), "to": list(path + (0,))}]
    children = node["children"]
    for index in range(1, len(children)):
        ops.append(
            {
                "op": "split",
                "from": list(path + (index - 1,)),
                "vertical": bool(node["vertical"]),
                "to": list(path + (index,)),
            }
        )
    for index, child in enumerate(children):
        ops.extend(plan_build(child, path + (index,)))
    return ops


def plan_shape(node: dict[str, Any]) -> Any:
    """The checkpoint tree reduced to its shape: a pane is None, a split is (vertical, [children])."""
    if node["type"] == PANE:
        return None
    return (bool(node["vertical"]), [plan_shape(child) for child in node["children"]])


def tree_shape(node: Any) -> Any:
    """The same reduction of a live iTerm Splitter tree (its children are Splitters or Sessions)."""
    if not hasattr(node, "children"):
        return None
    return (bool(node.vertical), [tree_shape(child) for child in node.children])


def leaf_paths(node: dict[str, Any], path: tuple[int, ...] = ()) -> list[tuple[tuple[int, ...], dict[str, Any]]]:
    if node["type"] == PANE:
        return [(path, node)]
    found: list[tuple[tuple[int, ...], dict[str, Any]]] = []
    for index, child in enumerate(node["children"]):
        found.extend(leaf_paths(child, path + (index,)))
    return found


def pane_command(pane: dict[str, Any], commands: dict[str, str]) -> str:
    """What to type into a restored pane: the resume command for a Claude pane, else a plain `cd`."""
    command = commands.get(pane.get("tty") or "")
    if command:
        return command
    cwd = pane.get("cwd")
    return f"cd {shlex.quote(cwd)}" if cwd else ""


async def _variable(obj: Any, name: str) -> str:
    try:
        value = await obj.async_get_variable(name)
    except Exception:  # noqa: BLE001 - a missing variable must not abort the dump
        return ""
    return "" if value is None else str(value)


async def _node(item: Any) -> dict[str, Any]:
    # A Splitter has `children`; a Session does not. Imported lazily so the pure functions above need no iTerm.
    if hasattr(item, "children"):
        return {
            "type": SPLIT,
            "vertical": bool(item.vertical),
            "children": [await _node(child) for child in item.children],
        }
    size = getattr(item, "grid_size", None)
    return {
        "type": PANE,
        "tty": await _variable(item, "tty"),
        "cwd": await _variable(item, "path"),
        "job": await _variable(item, "jobName"),
        "title": await _variable(item, "name"),
        "cols": int(size.width) if size else 0,
        "rows": int(size.height) if size else 0,
    }


async def dump_layout(connection: Any) -> dict[str, Any]:
    import iterm2  # noqa: PLC0415

    app = await iterm2.async_get_app(connection)
    windows: list[dict[str, Any]] = []
    for window in app.terminal_windows:
        frame = await window.async_get_frame()
        tabs = []
        for tab in window.tabs:
            tabs.append({"title": await _variable(tab, "title"), "root": await _node(tab.root)})
        windows.append(
            {
                "frame": {
                    "x": frame.origin.x,
                    "y": frame.origin.y,
                    "w": frame.size.width,
                    "h": frame.size.height,
                },
                "tabs": tabs,
            }
        )
    return {"windows": windows}


def shell_command(command: str) -> str:
    """The text typed into a pane. The saved commands are functions from init-files' bashrc (claude_bhe, claude_brk_*),
    so they run in a bash that has loaded it; a default profile that starts zsh would not know them. `bash -ic` loads the
    interactive bashrc, runs the command, and then `exec bash -i` leaves a normal shell in the pane afterwards."""
    return "exec bash -ic " + shlex.quote(f"{command}; exec bash -i")


def is_live(check: list[str], session_id: str | None) -> str | None:
    """Ask checkpoint.py whether a checkpointed session is running right now, just before its command is sent: one that
    was started by hand while the layout was being built must not be resumed a second time. Exit 0 means not running
    (None is returned and the command may go), 10 means running; a probe that fails, times out or exits any other way
    proves nothing, so that is a reason to skip the pane, never permission to send."""
    if not session_id:
        return None
    try:
        code = subprocess.run([*check, session_id], capture_output=True, timeout=20, check=False).returncode
    except (OSError, subprocess.SubprocessError) as exc:
        return f"the live check failed ({type(exc).__name__})"
    if code == 0:
        return None
    return "is running now" if code == 10 else f"the live check exited {code}"


async def wait_for_prompt(session: Any, deadline_s: float = 20.0, quiet_s: float = 1.5) -> bool:
    """Wait until a new pane's shell has finished its startup output: the screen has text and has not changed for
    `quiet_s` seconds. Typing before that can answer a startup prompt (an update or auth offer) with the resume command
    instead of running it. False when the pane is still changing, or empty, after the deadline."""
    loop = asyncio.get_running_loop()
    end = loop.time() + deadline_s
    last = None
    stable_since = loop.time()
    while loop.time() < end:
        try:
            screen = await session.async_get_screen_contents()
            text = "\n".join(screen.line(i).string for i in range(screen.number_of_lines))
        except Exception:  # noqa: BLE001 - treat an unreadable screen as not ready
            text = ""
        if text.strip() and text == last:
            if loop.time() - stable_since >= quiet_s:
                return True
        else:
            last, stable_since = text, loop.time()
        await asyncio.sleep(0.25)
    return False


def not_sent_message(sent: int, total: int, running: list[str], no_prompt: list[str]) -> str:
    """The closing line when some commands were not typed. Sessions that are running now must not be resumed a second
    time, so the type-it-by-hand hint names only the panes that had no prompt to type into."""
    parts = list(running) + [f"{sid} has no shell prompt yet" for sid in no_prompt]
    message = f"iterm_layout: sent {sent} of {total} commands; not sent: " + "; ".join(parts)
    if no_prompt:
        message += (f" (type the resume command of {', '.join(no_prompt)} by hand, `claude_checkpoint commands` lists "
                    "them; the running ones are left as they are)" if running else
                    " (type those resume commands by hand, `claude_checkpoint commands` lists them)")
    return message


IDLE_SHELLS = frozenset({"bash", "-bash", "zsh", "-zsh", "sh", "-sh", "fish", "-fish"})


async def drop_extra_panes(app: Any, tab: Any, built: set[str]) -> Any:
    """Reload iTerm's hierarchy and close the panes in `tab` that this build did not create, but only an idle shell and
    without force (iTerm still asks if something is running in it). Anything else, a pane someone is using or a job
    that is running, is kept and reported: the sizes are then not applied, because the tree no longer matches.
    Returns the reloaded tab."""
    await app.async_refresh()
    tab = app.get_tab_by_id(tab.tab_id) or tab
    extras = [session for session in tab.all_sessions if session.session_id not in built]
    closed = 0
    for session in extras:
        job = await session.async_get_variable("jobName")
        if job in IDLE_SHELLS:
            await session.async_close(force=False)
            closed += 1
        else:
            print(f"iterm_layout: a pane the checkpoint does not have is running {job or 'something'}; left open", file=sys.stderr)
    if closed:
        print(f"iterm_layout: iTerm added {closed} idle shell pane(s) to a restored tab that the checkpoint does not have; closed them", file=sys.stderr)
        await app.async_refresh()
        tab = app.get_tab_by_id(tab.tab_id) or tab
    return tab


async def build_layout(
    connection: Any,
    layout: dict[str, Any],
    commands: dict[str, str],
    run: bool,
    orphans: list[str] | None = None,
    names: dict[str, str] | None = None,
    live_check: list[str] | None = None,
    session_ids: dict[str, str] | None = None,
) -> int:
    import iterm2  # noqa: PLC0415

    # The API objects need the app model loaded first (it wires up the session delegate); without it a new window's
    # session cannot be split.
    app = await iterm2.async_get_app(connection)
    created = 0
    # Commands are sent only after every window, tab and split exists, so a failed split cannot leave some sessions
    # already resumed (and a retry refused because they are live). suppress_broadcast keeps iTerm's "send input to all
    # panes" from typing one resume command into every pane.
    pending: list[tuple[Any, str]] = []
    for win in layout.get("windows", []):
        window = await iterm2.Window.async_create(connection)
        if window is None:
            print("iterm_layout: iTerm refused to open a window", file=sys.stderr)
            return 1
        frame = win.get("frame")
        if frame:
            await window.async_set_frame(
                iterm2.Frame(iterm2.Point(frame["x"], frame["y"]), iterm2.Size(frame["w"], frame["h"]))
            )
        for tab_index, tab_spec in enumerate(win.get("tabs", [])):
            tab = window.current_tab if tab_index == 0 else await window.async_create_tab()
            root_session = tab.current_session if tab is not None else None
            if root_session is None:
                print(f"iterm_layout: iTerm gave no tab or session for tab {tab_index + 1} of a window", file=sys.stderr)
                return 1
            sessions: dict[tuple[int, ...], Any] = {(): root_session}
            for op in plan_build(tab_spec["root"]):
                if op["op"] == "alias":
                    sessions[tuple(op["to"])] = sessions[tuple(op["from"])]
                elif op["op"] == "split":
                    source = sessions[tuple(op["from"])]
                    sessions[tuple(op["to"])] = await source.async_split_pane(
                        vertical=op["vertical"], before=False
                    )
            for path, pane in leaf_paths(tab_spec["root"]):
                session = sessions.get(path)
                if session is None:
                    continue
                command = pane_command(pane, commands)
                name = (names or {}).get(pane.get("tty") or "")
                if name:
                    # The title belongs to the pane: name it, and stop programs from renaming it so the window
                    # title (iTerm shows the active pane's) cannot drift to another session's name.
                    await session.async_set_name(name)
                    profile = iterm2.LocalWriteOnlyProfile()
                    profile.set_allow_title_setting(False)
                    profile.set_title_components([iterm2.profile.TitleComponents.SESSION_NAME])
                    await session.async_set_profile_properties(profile)
                if run and command:
                    pending.append((session, command))
                created += 1
                if pane.get("cols") and pane.get("rows"):
                    # Splitting halves a pane; the recorded sizes put each divider back where it was.
                    session.preferred_size = iterm2.Size(pane["cols"], pane["rows"])
            # The size update below sends the tab's cached pane tree back to iTerm, which rearranges the panes to
            # match it. That cache is filled by notifications, so right after the splits it can still be missing
            # panes. Reload the hierarchy first, close any pane iTerm added that this build did not create (a
            # restored tab holds exactly the recorded panes), and send sizes only when the tree matches what was
            # built. The same cleanup runs again after the update, so the tab ends with the recorded shape.
            built = {session.session_id for session in sessions.values()}
            tab = await drop_extra_panes(app, tab, built)
            if tree_shape(tab.root) == plan_shape(tab_spec["root"]):
                await tab.async_update_layout()
                tab = await drop_extra_panes(app, tab, built)
            else:
                print("iterm_layout: the pane tree of a restored tab differs from the checkpoint; sizes not applied", file=sys.stderr)
    if orphans:
        # Sessions that were not in any iTerm window get a window of their own, one tab each.
        window = await iterm2.Window.async_create(connection)
        if window is None:
            print("iterm_layout: iTerm refused to open the window for the remaining sessions", file=sys.stderr)
            return 1
        for index, command in enumerate(orphans):
            tab = window.current_tab if index == 0 else await window.async_create_tab()
            session = tab.current_session if tab is not None else None
            if session is None:
                print(f"iterm_layout: iTerm gave no tab or session for the extra session {index + 1}", file=sys.stderr)
                return 1
            if run:
                pending.append((session, command))
            created += 1
    sent = 0
    running: list[str] = []
    no_prompt: list[str] = []
    for session, command in pending:
        why = is_live(live_check, session_ids.get(command)) if live_check and session_ids else None
        if why:
            running.append(f"{command.rsplit(' ', 1)[-1][:8]}: {why}")
            continue
        if not await wait_for_prompt(session):
            no_prompt.append(command.rsplit(" ", 1)[-1][:8])
            continue
        try:
            await session.async_send_text(shell_command(command) + "\n", suppress_broadcast=True)
        except Exception as exc:  # noqa: BLE001
            print(f"iterm_layout: sent {sent} of {len(pending)} commands, then: {exc}", file=sys.stderr)
            return 1
        sent += 1
    if running or no_prompt:
        print(not_sent_message(sent, len(pending), running, no_prompt), file=sys.stderr)
        return 1
    print(f"iterm_layout: restored {created} pane(s)", file=sys.stderr)
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="iterm_layout.py")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("dump")
    build = sub.add_parser("build")
    build.add_argument("--no-run", action="store_true", help="recreate the panes but type nothing into them")
    build.add_argument("--no-orphans", action="store_true", help="skip the window for sessions that were in no iTerm window")
    build.add_argument("--live-check", nargs="+", metavar="CMD", help="command that exits 10 when the session id given as its last argument is running")
    args = parser.parse_args(argv)

    try:
        import iterm2  # noqa: PLC0415
    except ImportError:
        print("iterm_layout: the iterm2 package is missing; run `claude_checkpoint setup`", file=sys.stderr)
        return 3

    result: dict[str, int] = {"code": 0}
    payload: dict[str, Any] = {}
    if args.command == "build":
        payload = json.loads(sys.stdin.read())

    async def main_coroutine(connection: Any) -> None:
        if args.command == "dump":
            json.dump(await dump_layout(connection), sys.stdout)
            sys.stdout.write("\n")
        else:
            layout = payload.get("layout") or {"windows": []}
            result["code"] = await build_layout(
                connection, layout, payload.get("commands", {}), not args.no_run,
                [] if args.no_orphans else payload.get("orphans", []), payload.get("names", {}),
                args.live_check, payload.get("session_ids", {})
            )

    try:
        iterm2.run_until_complete(main_coroutine, retry=False)
    except Exception as exc:  # noqa: BLE001 - connection refused / API off is the common case
        print(f"iterm_layout: cannot talk to iTerm ({exc}); is the Python API enabled?", file=sys.stderr)
        return 4
    return result["code"]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
