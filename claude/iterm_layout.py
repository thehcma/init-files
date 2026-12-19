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
import json
import shlex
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


async def build_layout(
    connection: Any,
    layout: dict[str, Any],
    commands: dict[str, str],
    run: bool,
    orphans: list[str] | None = None,
    names: dict[str, str] | None = None,
) -> int:
    import iterm2  # noqa: PLC0415

    # The API objects need the app model loaded first (it wires up the session delegate); without it a new window's
    # session cannot be split.
    await iterm2.async_get_app(connection)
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
            root_session = tab.current_session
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
            await tab.async_update_layout()
    if orphans:
        # Sessions that were not in any iTerm window get a window of their own, one tab each.
        window = await iterm2.Window.async_create(connection)
        if window is None:
            print("iterm_layout: iTerm refused to open the window for the remaining sessions", file=sys.stderr)
            return 1
        for index, command in enumerate(orphans):
            tab = window.current_tab if index == 0 else await window.async_create_tab()
            if run:
                pending.append((tab.current_session, command))
            created += 1
    for sent, (session, command) in enumerate(pending):
        try:
            await session.async_send_text(command + "\n", suppress_broadcast=True)
        except Exception as exc:  # noqa: BLE001
            print(f"iterm_layout: sent {sent} of {len(pending)} commands, then: {exc}", file=sys.stderr)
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
                [] if args.no_orphans else payload.get("orphans", []), payload.get("names", {})
            )

    try:
        iterm2.run_until_complete(main_coroutine, retry=False)
    except Exception as exc:  # noqa: BLE001 - connection refused / API off is the common case
        print(f"iterm_layout: cannot talk to iTerm ({exc}); is the Python API enabled?", file=sys.stderr)
        return 4
    return result["code"]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
