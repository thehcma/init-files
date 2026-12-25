# claude/ — Claude Code CLI settings

Canonical `~/.claude/settings.json` (model, theme, editor mode, attribution — no secrets, no session/runtime state) and `~/.claude/CLAUDE.md` (personal guidelines that apply to every project, e.g. how to report times). The rest of `~/.claude/` (history, sessions, cache, projects, stats, plugins) is local runtime state and is **not** tracked here — only these two files are configs worth sharing across hosts. `settings.json` lives in this repo; `CLAUDE.md` is personal, so its canonical copy lives in the private config overlay (`claude/CLAUDE.md` there).

| Path | Role |
| --- | --- |
| `claude/settings.json` | Canonical config, deployed via symlink. |
| `~/.claude/settings.json` | Symlink → this file (created by `./provision_init_files` or `refresh_claude_settings`). |
| `claude/CLAUDE.md` in the private config overlay (`~/.local/share/config`) | Canonical personal guidelines, so they travel with the rest of the personal config. Optional: linked only when the overlay has this file; a copy in this clone is used as a fallback. |
| `~/.claude/CLAUDE.md` | Symlink → the overlay file (same provisioning and repair path as `settings.json`). |

## Deploy

```bash
./provision_init_files          # symlinks ~/.claude/settings.json -> this dir, CLAUDE.md -> the private config overlay (this dir as a fallback)
# later, to repair drift:
refresh_claude_settings
```

`provision_init_files` **backs up** any existing regular-file `~/.claude/settings.json` or `~/.claude/CLAUDE.md` (to `~/.claude/<name>.bak.<timestamp>`, plus a copy under `~/.local/state/init-files/claude-backup/`) before replacing it with the symlink. It does not touch any other file under `~/.claude/`.

## Drift detection

Daily `refresh_init_files -q` detects a missing/wrong `~/.claude/settings.json` or `~/.claude/CLAUDE.md` symlink (same pattern as the `~/.vimrc` check) and offers to repair it via `refresh_claude_settings` (or `refresh_init_files` when other deployables also drifted). `init_files_doctor` reports the symlink status read-only.

## iTerm2 status-bar integration (`hooks`)

`hooks.*` wires every Claude Code hook event to `$HOME/.config/iterm2/cc-status` — iTerm2's own built-in Claude Code status-bar helper (a symlink iTerm2 manages itself, normally pointing at `/Applications/iTerm.app/Contents/Resources/utilities/cc-status`). The command uses `$HOME` rather than a literal `/Users/<name>` path so it stays portable across accounts/hosts, consistent with the tool-path-consistency rule. The command must stay unwrapped (no `uname` guard): iTerm2's health check rejects commands that run more than cc-status and keeps prompting to reinstall. On non-Darwin hosts `provision_init_files` creates a no-op `~/.config/iterm2/cc-status` stub instead.

iTerm2 sometimes rewrites `~/.claude/settings.json` in place when (re)installing this integration, which can replace the symlink with a plain file (breaking the deploy model). `refresh_init_files` / `init_files_doctor` detect that drift the same way as any other symlink drift and offer to repair it via `refresh_claude_settings` — repairing restores this same `hooks` block from the tracked file, so nothing is lost.

## Launchers: `claude`, `claude_bhe`, `claude_brk_commons`, `claude_brk_tech`

The launchers were hyphenated (`claude-bhe`, …) before the underscore naming rule (`.cursor/rules/shell-naming.mdc`); the old names remain as legacy aliases so saved checkpoints and habits still work.

Four shell functions in `bashrc` start Claude Code against different backends. All four forward their arguments and run inside the iTerm2 session wrapper.

| Function | Backend | Environment |
| --- | --- | --- |
| `claude` | Whatever the shell already has | Inherited unchanged. |
| `claude_bhe` | The default (BHE Anthropic tenant) login | Gateway, API-key and model overrides are dropped for the call. |
| `claude_brk_commons` | The BRK Commons LiteLLM gateway | Read from `~/.config/brk-commons/llm-gateway.env` (override the path with `BRK_COMMONS_LLM_GATEWAY_ENV`). |
| `claude_brk_tech` | The same gateway, for operating in the BRK Tech Entra tenant | Gateway as above, plus `AZURE_CONFIG_DIR` pointed at the BRK Tech az login; starts in the BRK Tech ops clone. See below. |

The gateway env file is local and never tracked. It must be owned by you, not group/other-writable and use LF line endings. It sets `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` and the models the gateway serves, for example `ANTHROPIC_DEFAULT_SONNET_MODEL=claude-sonnet-5.5` and `ANTHROPIC_DEFAULT_HAIKU_MODEL=claude-haiku-5.5`. The values are set in a subshell, so nothing leaks into the interactive shell.

### `claude_brk_tech` and `az_brk_tech`: operating in a second tenant

BRK Tech is a separate Entra tenant from BRK Commons, so its `az` login lives in its own config dir and never mixes with the default `~/.azure`.

- `az_brk_tech <args>` runs `az` with `AZURE_CONFIG_DIR` set for that one call (by default `~/.azure-brktech`; the isolation from the default `~/.azure` holds only while `BRK_TECH_AZURE_CONFIG_DIR` points at a separate directory, and setting it to `~/.azure` makes `az_brk_tech login` use the default Azure directory). Create the session with `az_brk_tech login --tenant <BRK Tech tenant id> --allow-no-subscriptions --use-device-code`. `login`, `logout`, `version`, `help` and `account set|list|show|clear` (so a wrong default subscription can be repaired) run unguarded. Every other subcommand, including the `account` commands that change things (`lock`, `management-group`, `alias`), refuses unless the signed-in tenant is the BRK Tech one, and also refuses when a subscription it names belongs to another tenant: an explicit `--subscription <id>` (or `--subscription=<id>`) or a `/subscriptions/<guid>` inside any argument, which covers `--ids` and `az rest --url`. The short `-s` is not read, because other az command groups use it for `--slot` and `--server`. An `az rest` URL that names no subscription id is not checked.
- `claude_brk_tech` starts Claude Code through the gateway, with the same `AZURE_CONFIG_DIR` and the same guard, in the BRK Tech ops clone. The shell function changes into the ops clone before the iTerm session wrapper starts (the wrapper finds the session file under the caller's directory), in a subshell. It prints the tenant and the signed-in user to stderr before Claude starts, and refuses when az is signed in to another tenant, is not signed in, or the clone is missing. That check happens once, before Claude starts: inside the session the `AZURE_CONFIG_DIR` is set, but a bare `az` command Claude runs does not go through `az_brk_tech`, so it gets the tenant check at launch only and not the subscription check; use `az_brk_tech` for the guarded form.
- Both read a local, user-only env file, never tracked (the repo is public): `~/.config/brk-tech/azure.env` (override with `BRK_TECH_AZURE_ENV`). It must be owned by you, not group/other-writable, with LF line endings, and every path involved (this file, the gateway env file, `BRK_TECH_AZURE_CONFIG_DIR`, `BRK_TECH_OPS_DIR`) must be absolute, because the launcher changes directory and reads them again; a relative path is refused. It sets `BRK_TECH_TENANT_ID` (required, and only accepted from this file: an inherited value is dropped first) and, optionally, `BRK_TECH_AZURE_CONFIG_DIR` (default `~/.azure-brktech`) and `BRK_TECH_OPS_DIR` (default `~/work/brk-tech/repos/brk-tech-ops`).
- Everything is set in a subshell, and `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` and the client id and secret variables are dropped, so nothing leaks into the interactive shell or points az at another tenant.
- The guard checks the tenant when a command starts, not the user, and not again while it runs: it does not stop a write inside the right tenant, and a login to another tenant from a second terminal in the same config dir between the check and the call is not prevented. The ops repo's own `AGENTS.md` carries the write rule.

### Why the launcher defaults `ANTHROPIC_DEFAULT_OPUS_MODEL`

The gateway serves dotted ids (`claude-opus-5.5`), while Claude Code's built-in `opus` alias resolves to `claude-opus-5-5`, which the gateway refuses with a `400 Invalid model name`. `claude_brk_commons` therefore exports `ANTHROPIC_DEFAULT_OPUS_MODEL=claude-opus-5.5` when the env file does not set one (a value in the env file always wins). Without it, anything that asks for `--model opus` through the gateway fails, including `repository-helpers/scripts/dev/model-review`, which needs a reviewer other than the Sonnet author.

### `availableModels` and silent model fallback

`claude/settings.json` restricts `availableModels` to `sonnet` and `haiku` (enforced). `claude --model opus` is then outside the policy and Claude Code silently answers from its default model instead of failing: on a native login the "opus" call really runs on Sonnet, and behind the gateway the built-in default id is refused. A caller that needs a different model must pin it for that one call, for example `claude -p --model opus --settings '{"availableModels":["opus"]}'`, which is what `model-review` does by default. The restriction in `settings.json` stays as it is for interactive sessions.

## Checkpoint and restore: `claude_checkpoint`

Writes one JSON file for every Claude session running on this host, and later reopens iTerm with the same windows, tabs and splits and resumes each session with the launcher it was started with. Files live under `~/scratch/agent-checkpoints/<host>/` (mode 0600 in a 0700 directory, named `<date>-<time>-<microseconds>.json`, plus a `latest.json` link). Only the newest 5 per host are kept (`--keep N` or `INIT_FILES_CLAUDE_CHECKPOINT_KEEP`): every save removes the older ones, `claude_checkpoint prune [--keep N] [--dry-run]` does it on demand, and a file the tool did not name is never touched. `--output FILE` writes elsewhere and prunes nothing.

```bash
claude_checkpoint setup            # once, macOS: private venv with the pinned iTerm Python API client
claude_checkpoint notice           # the shutdown notice and the live sessions to deliver it to (JSON)
claude_checkpoint save             # checkpoint now (--responses FILE adds what the agents answered)
claude_checkpoint show             # summarize the latest checkpoint
claude_checkpoint commands         # one resume command per session, for a host with no iTerm
claude_checkpoint restore --dry-run
claude_checkpoint restore          # offer the latest checkpoint (on a terminal), then reopen iTerm and resume (refuses while a checkpointed session is still running)
claude_checkpoint restore --layout-only   # only the geometry: a new window, a bare shell in every pane, nothing resumed
```

**Setup is a precondition.** On macOS every command except `setup` and `help` first checks that `setup` was run (the per-host venv exists and holds the pinned iTerm client) and stops with the command to run if not; bumping the pin therefore asks for another `setup`. Linux and Termux have no venv and are not checked. `restore` with no FILE shows the latest checkpoint and asks `Restore this checkpoint? [Y/n]` when stdin, stdout and stderr are terminals; naming a FILE, `--dry-run` or a pipe never asks.

**Offer at the end of a session.** When a Claude session started through the bashrc wrapper ends and other sessions are still running, the wrapper asks `Take a checkpoint now? [Y/n]` (via `claude_checkpoint offer`, which succeeds only when other sessions run and there is no checkpoint yet or the newest is over 30 minutes old, `--min-age SECONDS`). Declining silences the offer for 30 minutes (a stamp under `~/.local/state/init-files/`), and `-p`, `--version`, `--help` and subcommands such as `claude mcp` never ask; stdin, stdout and stderr must all be terminals. It is done in the wrapper, not in a `SessionEnd` hook, because a hook has no terminal to ask on. `INIT_FILES_CLAUDE_CHECKPOINT_OFFER=0` silences it; it never changes the session's exit status.

### What is recorded

- **Identity and state** of each live interactive session, from the file Claude keeps for it (`~/.claude/sessions/<pid>.json`): session id, name, working directory, idle/busy status, version. The process is checked too (it must be alive and be `claude`), so a stale file or a reused pid is never listed.
- **How it was started.** The bashrc session wrapper writes a launch record (`~/.local/state/init-files/claude-launch/<host>/<shell pid>.rec`) with the runner function and the exact arguments, and removes it when the session ends. A record is tied to a session through the shell being an ancestor of the `claude` process, so a reused tty cannot mislead it. The runner names the launcher: `claude`, `claude_bhe`, `claude_brk_commons` or `claude_brk_tech`. A session started before the record existed is inferred from its environment (`BRK_TECH_OPS_DIR` means `claude_brk_tech` (`AZURE_CONFIG_DIR` alone does not, because a plain `claude` can inherit it), a gateway URL means `claude_brk_commons`, otherwise `claude`) and marked `inferred`: `claude_bhe` and `claude` leave no trace in the environment, so an inferred `claude` may have been `claude_bhe`.
- **The resume command**: `cd <directory> && <launcher> <original arguments> --resume <session id>`. The flags that pick a conversation (`--session-id`, `--resume`, `--continue`, `--from-pr`, `--teleport`) are replaced by one `--resume`; every other option is kept, because `--resume` restores history, model and permission mode but not `--mcp-config`, `--plugin-dir`, `--add-dir`, `--settings` or the tool allow/deny lists. An initial prompt (a word that is not an option or an option's value, wherever it sits among the options, or anything after `--`) is dropped: with `--resume` it would be sent again as a new message. Directories added with `/add-dir` during the session are not known and are not restored.
- **The iTerm layout** (through iTerm's Python API, which must be enabled in Settings > General > Magic): every window's frame, every tab's split tree (direction and order), and each pane's tty and directory. Restore rebuilds the tree, applies each pane's recorded size in cells (so the dividers land where they were, not at an even split), and types the resume command into each Claude pane (`cd <directory>` into the others). The window's pixel frame can differ by a few pixels, because iTerm snaps the window to whole cells when the sizes are applied. A Claude session that is not in any iTerm window gets a window of its own. `restore --dry-run` prints the same tree. Restored panes are named after their session (`blumkin improvements`, not the id) and are told not to accept title changes from programs, so the window title, which iTerm takes from the active pane, cannot drift to another session's name. The dry-run tree shows no window or tab title for the same reason.
- **Never recorded**: the gateway token or any other secret in the environment (only its presence is kept, plus the two non-secret directories `claude_brk_tech` depends on), and any command-line argument that looks like it carries a credential (an inline `--settings` JSON with a token, an `--mcp-config` header, anything naming a token, secret, password, key or bearer value). Such an argument is left out of the launch record and the checkpoint, the summary says how many were left out, and you add them back by hand when you resume; on macOS a session with no launch record is read from `ps`, which has already lost the quoting, so when any word on that line looks like a credential all of that session's arguments are left out rather than filtered one by one (the match is by name and shape, so it is a safety net, not a guarantee, and a secret hidden in an argument that looks harmless would still be stored). The files are mode 0600 in a 0700 directory regardless.

### Telling the agents (`notice`)

Claude Code documents no way for a script to post into another session: the inbox socket's message format is not public, and a per-session token guards it. Delivery is therefore done by the agent that runs the checkpoint, with its `SendMessage` tool:

1. `claude_checkpoint notice` prints the notice text and every live session (id, name, status, socket; the caller's own session is marked `self`).
2. The agent sends the notice to each other session (`notify_when_idle` for the busy ones, so the answer arrives when the turn ends). A message is read between tool calls and never interrupts a running tool.
3. Each session answers in a few lines: what it is doing, what is next, what a restart would lose (background tasks, monitors, scheduled wakeups, unpushed work), and whether it is safe to stop.
4. The agent writes the answers to a JSON file `{"<session id or 8-character prefix>": "<reply>"}` and runs `claude_checkpoint save --responses FILE`. The replies are stored with their sessions and shown by `show`.

The checkpoint directory is named after the same per-host key the rest of init-files uses (`init_files_host`: ComputerName on macOS, `termux-<model>` on Termux, sanitized), which the `claude_checkpoint` function passes in. A launch record is trusted only while the shell that wrote it is still the same process; records of shells that were killed (a closed iTerm window never runs the shell's trap) are removed by the next real `save`, and a dry run leaves them alone.

### Restore safety

- A session whose credential-looking arguments were left out is **not** typed automatically (it would restart without them, possibly with a weaker configuration, for example an inline `--settings` that also held permission rules). `restore` refuses unless `--force` is given, and `claude_checkpoint commands` lists the commands for a manual restart; `--layout-only` and `--no-run` are not affected.
- Each restored pane runs its command as `exec bash -ic '<command>; exec bash -i'`, so it runs in a bash that has loaded the init-files wrappers (`claude_bhe`, `claude_brk_*` are bash functions) even when the iTerm profile starts zsh, and leaves a normal bash behind when the session ends.
- Sessions are found in this shell's `CLAUDE_CONFIG_DIR` (else `~/.claude`) and in any directory listed in `INIT_FILES_CLAUDE_EXTRA_CONFIG_DIRS` (colon-separated): Claude Code gives no way to ask a running process which one it uses. A session's own `CLAUDE_CONFIG_DIR` is kept in its resume command.
- The iTerm client's virtual environment is per host (`~/.local/opt/init-files/claude-checkpoint-venv-<host>`), because a shared home directory would otherwise hold one Mac's interpreter path for all of them. A venv from before this change at the old path is not used; run `claude_checkpoint setup` once.

### Tab completion and colour

Tab completion is registered with the other init-files completers: the subcommands, each subcommand's options (one that is already on the line is not offered again), and for `show`, `restore` and `commands` this host's checkpoint files, newest first, with `latest.json`. `--output` and `--responses` complete paths, and `--keep` and `--message` offer nothing.

The summary, the layout tree and `prune` use the same colours as `browser_profile`: bold headings, cyan session ids and host, green `idle` and yellow `busy`, dim for detail, yellow for a warning. Colour is decoration only, so every word is the same without it. It follows `NO_COLOR` (never), `CLICOLOR_FORCE` (always) and otherwise a terminal whose `TERM` is not `dumb`, decided per stream, so piped output and `--json` stay plain.

### Limits

- Remote sessions (an iTerm pane running `ssh`, `cesh` or `cmsh` into another host) are not Claude sessions of this host; run `claude_checkpoint` on that host. The pane is restored as a shell in its directory.
- Background tasks and monitors do not survive a resume; the notice asks each agent to say what would be lost.
- A session that was never started through the wrappers still resumes, with its launcher inferred (see above).

## Editing

Edit `claude/settings.json` in the clone and `claude/CLAUDE.md` in the private config overlay (`~/.local/share/config/claude/CLAUDE.md`, committed in that repo; edit the clone's copy only on a host without the overlay). Not the `~/.claude/` paths directly — they are symlinks, so editing either path edits the same file. Commit/push when asked, per [AGENTS.md](../AGENTS.md).
