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

## Launchers: `claude`, `claude-bhe`, `claude-brk-commons`, `claude-brk-tech`

Four shell functions in `bashrc` start Claude Code against different backends. All four forward their arguments and run inside the iTerm2 session wrapper.

| Function | Backend | Environment |
| --- | --- | --- |
| `claude` | Whatever the shell already has | Inherited unchanged. |
| `claude-bhe` | The default (BHE Anthropic tenant) login | Gateway, API-key and model overrides are dropped for the call. |
| `claude-brk-commons` | The BRK Commons LiteLLM gateway | Read from `~/.config/brk-commons/llm-gateway.env` (override the path with `BRK_COMMONS_LLM_GATEWAY_ENV`). |
| `claude-brk-tech` | The same gateway, for operating in the BRK Tech Entra tenant | Gateway as above, plus `AZURE_CONFIG_DIR` pointed at the BRK Tech az login; starts in the BRK Tech ops clone. See below. |

The gateway env file is local and never tracked. It must be owned by you, not group/other-writable and use LF line endings. It sets `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` and the models the gateway serves, for example `ANTHROPIC_DEFAULT_SONNET_MODEL=claude-sonnet-5.5` and `ANTHROPIC_DEFAULT_HAIKU_MODEL=claude-haiku-5.5`. The values are set in a subshell, so nothing leaks into the interactive shell.

### `claude-brk-tech` and `az-brk-tech`: operating in a second tenant

BRK Tech is a separate Entra tenant from BRK Commons, so its `az` login lives in its own config dir and never mixes with the default `~/.azure`.

- `az-brk-tech <args>` runs `az` with `AZURE_CONFIG_DIR` set for that one call (by default `~/.azure-brktech`; the isolation from the default `~/.azure` holds only while `BRK_TECH_AZURE_CONFIG_DIR` points at a separate directory, and setting it to `~/.azure` makes `az-brk-tech login` use the default Azure directory). Create the session with `az-brk-tech login --tenant <BRK Tech tenant id> --allow-no-subscriptions --use-device-code`. `login`, `logout`, `version`, `help` and `account set|list|show|clear` (so a wrong default subscription can be repaired) run unguarded. Every other subcommand, including the `account` commands that change things (`lock`, `management-group`, `alias`), refuses unless the signed-in tenant is the BRK Tech one, and also refuses when a subscription it names belongs to another tenant: an explicit `--subscription <id>` (or `--subscription=<id>`) or a `/subscriptions/<guid>` inside any argument, which covers `--ids` and `az rest --url`. The short `-s` is not read, because other az command groups use it for `--slot` and `--server`. An `az rest` URL that names no subscription id is not checked.
- `claude-brk-tech` starts Claude Code through the gateway, with the same `AZURE_CONFIG_DIR` and the same guard, in the BRK Tech ops clone. The shell function changes into the ops clone before the iTerm session wrapper starts (the wrapper finds the session file under the caller's directory), in a subshell. It prints the tenant and the signed-in user to stderr before Claude starts, and refuses when az is signed in to another tenant, is not signed in, or the clone is missing. That check happens once, before Claude starts: inside the session the `AZURE_CONFIG_DIR` is set, but a bare `az` command Claude runs does not go through `az-brk-tech`, so it gets the tenant check at launch only and not the subscription check; use `az-brk-tech` for the guarded form.
- Both read a local, user-only env file, never tracked (the repo is public): `~/.config/brk-tech/azure.env` (override with `BRK_TECH_AZURE_ENV`). It must be owned by you, not group/other-writable, with LF line endings, and every path involved (this file, the gateway env file, `BRK_TECH_AZURE_CONFIG_DIR`, `BRK_TECH_OPS_DIR`) must be absolute, because the launcher changes directory and reads them again; a relative path is refused. It sets `BRK_TECH_TENANT_ID` (required, and only accepted from this file: an inherited value is dropped first) and, optionally, `BRK_TECH_AZURE_CONFIG_DIR` (default `~/.azure-brktech`) and `BRK_TECH_OPS_DIR` (default `~/work/brk-tech/repos/brk-tech-ops`).
- Everything is set in a subshell, and `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` and the client id and secret variables are dropped, so nothing leaks into the interactive shell or points az at another tenant.
- The guard checks the tenant when a command starts, not the user, and not again while it runs: it does not stop a write inside the right tenant, and a login to another tenant from a second terminal in the same config dir between the check and the call is not prevented. The ops repo's own `AGENTS.md` carries the write rule.

### Why the launcher defaults `ANTHROPIC_DEFAULT_OPUS_MODEL`

The gateway serves dotted ids (`claude-opus-5.5`), while Claude Code's built-in `opus` alias resolves to `claude-opus-5-5`, which the gateway refuses with a `400 Invalid model name`. `claude-brk-commons` therefore exports `ANTHROPIC_DEFAULT_OPUS_MODEL=claude-opus-5.5` when the env file does not set one (a value in the env file always wins). Without it, anything that asks for `--model opus` through the gateway fails, including `repository-helpers/scripts/dev/model-review`, which needs a reviewer other than the Sonnet author.

### `availableModels` and silent model fallback

`claude/settings.json` restricts `availableModels` to `sonnet` and `haiku` (enforced). `claude --model opus` is then outside the policy and Claude Code silently answers from its default model instead of failing: on a native login the "opus" call really runs on Sonnet, and behind the gateway the built-in default id is refused. A caller that needs a different model must pin it for that one call, for example `claude -p --model opus --settings '{"availableModels":["opus"]}'`, which is what `model-review` does by default. The restriction in `settings.json` stays as it is for interactive sessions.

## Editing

Edit `claude/settings.json` in the clone and `claude/CLAUDE.md` in the private config overlay (`~/.local/share/config/claude/CLAUDE.md`, committed in that repo; edit the clone's copy only on a host without the overlay). Not the `~/.claude/` paths directly — they are symlinks, so editing either path edits the same file. Commit/push when asked, per [AGENTS.md](../AGENTS.md).
