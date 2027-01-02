# AGENTS.md — init-files

Guidance for agents maintaining this repo. Generic shell tooling here is prepared for a **public** repo; user-specific material (shared SSH, pubkeys, primary-user allowlist) lives in a **private config overlay** (`~/.local/share/config`, URL prompted / `INIT_FILES_CONFIG_REPO`).

Human-oriented install/refresh steps live in [README.md](README.md). Platform isolation details also live in [.cursor/rules/platform-isolation.mdc](.cursor/rules/platform-isolation.mdc) (`alwaysApply`). Tool-path contract: [.cursor/rules/tool-path-consistency.mdc](.cursor/rules/tool-path-consistency.mdc) (`alwaysApply`) + shared [`lib/tool_path`](lib/tool_path) / [`lib/host_paths`](lib/host_paths). Local-install-over-Homebrew policy: [.cursor/rules/local-install-preference.mdc](.cursor/rules/local-install-preference.mdc) (`alwaysApply`) + shared [`lib/release_install`](lib/release_install). Error handling: [.cursor/rules/error-handling.mdc](.cursor/rules/error-handling.mdc) (`alwaysApply`) + [`lib/error`](lib/error) for standalone scripts. Interactive input: [.cursor/rules/interactive-input.mdc](.cursor/rules/interactive-input.mdc) (`alwaysApply`) + [`lib/interactive_input`](lib/interactive_input) for `bt` / `cache_ssh`. That tool-path rule also covers **admin vs non-admin** modern-macOS installs (MDM handoff via `print_brew_admin_copy_paste`). Prefer updating **both** this file and those rules when isolation or tool-path policy changes. Bash scripts in this repo do **not** use a `.sh` suffix — see [.cursor/rules/no-sh-extension.mdc](.cursor/rules/no-sh-extension.mdc). Output style (status words, American spelling, color rules, instructions queued for the end) — see [.cursor/rules/output-style.mdc](.cursor/rules/output-style.mdc) (`alwaysApply`) + [`lib/installer_ui`](lib/installer_ui). Shell function and alias names use **underscores, never hyphens** — see [.cursor/rules/shell-naming.mdc](.cursor/rules/shell-naming.mdc) (enforced by `tests/shell-naming.test`).

## Session startup

At the **start of every agent session**, before acting from assumed conventions:

1. Read this `AGENTS.md` in full.
2. Read every rule under `.cursor/rules/*.mdc` whose front matter has `alwaysApply: true`, plus any rule whose `globs` match files you will touch. `AGENTS.md` and the `.cursor/rules/` files together are the contract — neither alone is complete.

`CLAUDE.md` (a `@AGENTS.md` import) and `.github/copilot-instructions.md` exist so Claude Code and Copilot reach this same guidance; do not put rules in them.

---

## What this repo is

Canonical interactive **bash** init for multiple hosts:

| Host (examples) | OS tier |
| --- | --- |
| modern macOS host | Darwin 25+ / macOS 26+ — Homebrew OK |
| older macOS host | Darwin 21.6+ and &lt; 25 — **no brew recommendations** |
| Linux host | Ubuntu / Rocky through 8.10 |

Tracked content is shared. Host-specific absolute tool paths are **generated on each machine** and are not committed.

---

## Repo map

| Path | Role |
| --- | --- |
| `bashrc` | Canonical interactive bashrc (functions, env, aliases, init). Deployed via symlink. |
| `provision_init_files` | Discovers tools for this host, writes `tools`, symlinks `~/.bashrc` / `~/.vimrc`, merges ssh. `install_git_ssh_snippet` installs an optional ssh host snippet read from another git clone's `origin/main` (`INIT_FILES_SSH_SNIPPET_SRC` or `~/.config/init-files/ssh-snippet-src.<hostname>`, as `<clone-dir>:<path>`) into `~/.ssh/config.d/init-files-lan-hosts.<hostname>.conf` (per host, so an NFS-shared home never has one host remove another's); only an allowlist of plain connection directives is accepted (anything else refuses the whole file), `Host` first with plain-name patterns only, and `ssh -G` of every ssh that will read it must accept it (none found = refused); a previously installed copy is removed when no snippet is installed on a run (git missing leaves it alone); no source set installs nothing. Tests: `tests/ssh-git-snippet.test`. See README "Host snippet from another git clone". |
| `bootstrap_host` | Standalone new-host helper (pre-clone SSH/HTTPS → clone → `provision_init_files`); `--public-only` is the anonymous path (checks `git` / `curl` / `tar` first, then what the path needs, before changing anything). scp-able alone. |
| `install_node_toolchain` | User-local nvm + Node LTS + corepack (no sudo; preferred over Homebrew npm). |
| `arm64_chroot` | Linux-only: login shell / `claude` / one-off command inside an arm64 chroot on a 64-bit-kernel, 32-bit-userland host (private mount+UTS namespaces, hostname `<host>-arm64`, read-only `/host` view); bashrc wrappers `arm64_shell` / `arm64_claude`; test `tests/arm64-chroot.test` runs `--print` only (no sudo). See README "64-bit chroot on a 32-bit host". |
| `browser_profile` | macOS-only: open Chrome / Edge on a profile picked by its signed-in **account email** (`open` is the default action: `chrome EMAIL [URL…]`), `list`, `new ACCOUNT` (the profile folder is named after the sanitized account — lower case, `[a-z0-9@._+-]`, `-2` on a clash — and printed in full; opens the browser sign-in page with the email prefilled, waits for the sign-in, then names the profile — a browser cannot be signed in by a script), `rename` (quits the browser after asking: AppleScript, then SIGTERM on the main `Contents/MacOS` process (SIGTERM straight away while another instance of the same app runs on a different `--user-data-dir`, since the AppleScript quit would reach both) — never `pgrep -x`, the `Contents/Frameworks` helpers outlive the app; edits `Local State` + the profile `Preferences`; reopens it; if it will not close, opens the browser's own profile settings and prints the steps, exit 6), `add-search` (a non-default search engine row in every profile's `Web Data`, or `--opensearch URL`; same quit; never the default engine, which the browser's MAC guards), `delete` (same quit, removes the profile from `Local State`, moves its folder to the Trash, never `Default`; the confirmed account is checked again after the quit, the saved list decides what an interrupted edit meant, and the list and the directories are flushed before the recovery note is removed), `recover` (takes the browser's lock, which finishes or undoes an interrupted delete; `list`/`help` and a run for the other browser only name a pending one), `list` shows account / name / absolute folder path (`(missing)` when the folder is gone; the path also works as PROFILE). Existing `Profile N` folders are not renamed. Reads the browser's own `Local State`; nothing about accounts is stored in this repo. bashrc wrappers `browser_profile` / `chrome` / `edge` and the completer `_init_files_browser_profile_complete` (first word: actions only; `open` / `rename` / `delete` complete profiles by email; `new` offers the other browser's accounts). Fails closed off macOS (the Linux `chrome` alias still launches the binary). Tests: `tests/browser-profile.test`. See README "Browser profiles". |
| `network_restart` | macOS-only: unstick a stuck (hotel / captive-portal) network in six numbered, colored phases (commands indented under each): 1 read-only diagnosis (address, gateway, Apple's captive-portal check) that **bails** when the internet answers (exit 0) or a portal answers (exit 3) unless `--force`; then flush DNS + restart `mDNSResponder`, flush ARP + routes, restart `configd`, power-cycle Wi-Fi + renew DHCP, verify (exit 4 = still no answer). `--print` runs nothing and skips the diagnosis; sudo asked once, after the diagnosis; fails closed off macOS. bashrc wrapper + completer `_init_files_network_restart_complete`. Tests: `tests/network-restart.test`. See README "Network restart". |
| `ssh_master` | Generic SSH control master (a persistent multiplexed connection, OpenSSH `ControlMaster`) to **any** host: `start` / `stop [--all]` / `status` / `list` / `run` (fail-closed attach, exit 3 when down) / `connect` (an interactive shell on the live master; same fail-closed rule) / `socket`. HOST is anything ssh accepts (config alias, DNS name, IPv4, `USER@HOST`); sockets default to `~/.ssh/cm-<scope key>@<HOST>.sock` (`@` cannot occur in a scope key, so machine/host pairs never collide); `run` / `status` / `stop` refuse a socket whose `.target` record names another destination; `list` / `stop --all` read the per-host registry `~/.config/init-files/ssh-master.<scope key>`; interactive auth unless `--batch`. Every command naming a host also removes the other recorded masters found down (record + dead socket, a line on stderr; not the host asked about, not a locked start, not `--print`, not `socket`; only this machine's own `cm-<scope key>@HOST` sockets, probed with `-F /dev/null` and a deadline, and only when nothing listens on them; `list` reports then removes; `list --no-clean` only reports). Built on `lib/ssh_master`; bashrc wrapper of the same name, plus `cssh_master` (cssh : ssh as cssh_master : ssh_master: `start` first runs `cache_ssh` for the destination's key, everything else is plain `ssh_master`). Tab completion `_init_files_ssh_master_complete` (actions, then masters-first ssh-config hosts, options). Tests: `tests/ssh-master.test`. See README "SSH control masters". |
| `phone_tunnel` | Public-key-only SSH master connection to a Termux phone (the phone's sshd refuses passwords): key via `--identity` / `--like HOST` (never hardcoded — the repo is public), must already be in ssh-agent (never prompts; `BatchMode`); LAN scan for sshd on 8022 with IP/MAC/host-key confirmation; remembered host/user/key/socket; `start`/`stop`/`status`/`scan`; bashrc wrapper `phone_tunnel`. |
| `ssh_phone_via_tunnel` | Counterpart: runs a command / opens a shell over the master `phone_tunnel` opened; fails closed (exit 3) when the tunnel is down, never falls back to a direct connection; bashrc wrapper of the same name. Tests: `tests/phone-tunnel.test` (stubs + loopback listener) covers both, `tests/termux.test` the Termux gates. See README "Termux (Android phone)". |
| `lib/ssh_master` | The one control-master mechanism, shared by `ssh_master`, `phone_tunnel` and `ssh_phone_via_tunnel`: per-host scope key, validators, socket probe / stop, per-socket target record (`<socket>.target`), the master `ssh` command line, locked start, fail-closed attach, identity checks. Put anything a second tool would need here, not in a script. Host key is the fourth copy of `_init_files_raw_host_label` (ComputerName on macOS). |
| `lib/phone_tunnel` | Phone-only state on top of `lib/ssh_master`: default port / socket, the remembered-phone file (`phone-tunnel.<host>`) and its migration (a Bonjour-scoped state file is renamed on first use). |
| `README.md` | Install / refresh process for humans. |
| `docs/shell-ux.md` | Interactive shell UX: history, completion, shopt, fzf, bash version. |
| `iterm2/` | Curated iTerm2 prefs (font/colors/keys/mouse); macOS-only export/install — see [iterm2/README.md](iterm2/README.md). Applied by default on Darwin provision / `refresh_init_files` (`--no-iterm` to skip). |
| `terminal/` | Curated Terminal.app profile font (Meslo Nerd Font); macOS-only install — see [terminal/README.md](terminal/README.md). Applied by default on Darwin provision / `refresh_init_files` (`--no-iterm` skips iTerm and Terminal). |
| `mos/` | Curated [Mos](https://mos.caldis.me/) per-app scroll overrides — turns Mos smooth-scroll off for terminal emulators (iTerm) so their own scroll accumulator handles line motion; macOS-only install — see [mos/README.md](mos/README.md). Applied by default on Darwin provision / `refresh_init_files` (`--no-iterm` skips it too). |
| `vim/` | Canonical Vim 9 + vim-plug config; `~/.vimrc` symlink; `refresh_vimrc` — see [vim/README.md](vim/README.md). |
| `cursor/` | Agent CLI statusline + session-id recorder; `agent_sessions` / `resume_agent_session` — see [cursor/README.md](cursor/README.md). |
| `grok/statusline` | Grok Build status-line hook. Writes the short session id into the iTerm pane (`user.agentsession`) while `grok` runs. The bashrc `grok` wrapper points `~/.grok/config.toml` at it when no status line is set, and clears the pane when `grok` exits. When the private overlay has `grok/config.toml`, `provision_init_files` / `refresh_grok_config` symlink `~/.grok/config.toml` there (the wrapper follows that link and does not edit the overlay file, so a launch cannot dirty that checkout. A host-local config.toml still receives a status line when none is set). A dangling link with no overlay file is reported for a manual restore or removal. The link lock is `~/.grok/.config.toml.link.lock`, so two callers still serialize when their state directories differ. A leftover link lock from another host is reclaimed once that directory is 30 seconds old; a younger foreign lock is left in place and the failure names that host and the lock path. |
| `claude/claude_checkpoint` | Checkpoint / restore the Claude Code sessions on a host and their iTerm layout (`claude/checkpoint.py` collects identity, state, launcher and resume command; `claude/iterm_layout.py` reads and rebuilds windows, tabs and splits through the iTerm Python API in a private venv from `claude_checkpoint setup`). The bashrc session wrapper writes a launch record per session (`_init_files_claude_launch_record`) so the launcher and arguments are exact; sessions without one are inferred and marked. Environment secrets are never recorded, and command-line arguments that look like credentials are omitted (counted, to be added back by hand). Delivery of the shutdown notice is the invoking agent's job (`notice` / `save --responses`) because Claude documents no script-side send; see [claude/README.md](claude/README.md#checkpoint-and-restore-claude_checkpoint). |
| `claude/` | Canonical Claude Code CLI `settings.json` (model/theme/editor mode; no secrets/runtime state) and optional personal `CLAUDE.md` guidelines (canonical copy lives in the private config overlay, `claude/CLAUDE.md` there, with this clone as a fallback); `~/.claude/settings.json` + `~/.claude/CLAUDE.md` symlinks; `refresh_claude_settings` — see [claude/README.md](claude/README.md). |
| `copilot/` | Tracked Copilot CLI user-level `copilot-instructions.md` (personal guidelines loaded each session); `~/.copilot/copilot-instructions.md` symlink; `refresh_copilot_instructions` — see [copilot/README.md](copilot/README.md). Nothing else under `~/.copilot/` is touched. |
| `lib/tool_path` | Sole `init_files_verify_tool_path` (provision + bashrc). Clean break — no legacy dual validators. |
| `lib/host_paths` | Shared Homebrew prefix / brew-bin / MacVim discovery probes (provision + bashrc). No env overrides. |
| `lib/release_install` | Shared "install a GitHub-release binary under `~/.local`" mechanism (provision + bashrc), plus the vendor-installer path for the CodeRabbit CLI (`init_files_coderabbit_install`, `init_files_local_install`) — see [.cursor/rules/local-install-preference.mdc](.cursor/rules/local-install-preference.mdc). |
| `lib/coderabbit_skills` | Preview-only helper for the CodeRabbit CLI agent skills (provision + bashrc `update_coderabbit`): when the CLI is installed and no CodeRabbit skill or plugin is, prints the plan of `coderabbit skills --agent` and the confirm command it names, and applies nothing (installing is a per-machine decision the operator approves; `INIT_FILES_CODERABBIT_SKILLS_PREVIEW=0` silences it). Bash 3.2-portable; a failing preview only warns. |
| `lib/cli_auth_check` | Periodic (~6h, interactive, dev hosts only — skipped on `--no-dev` hosts, including `--force`) probe for lapsed `gh` / CodeRabbit CLI logins (`init_files_cli_auth_check`; also surfaced by `init_files_doctor`). CodeRabbit is omitted even when `gh` is still probed. Prints the exact `gh auth login` / `coderabbit auth login` command and, on a TTY, offers `[Y/n]` to run it; never logs in unprompted. Provision also skips the CodeRabbit install offer and skills preview on `--no-dev` hosts. `INIT_FILES_SKIP_CLI_AUTH_CHECK=1` silences; `INIT_FILES_CLI_AUTH_CHECK_INTERVAL` sets seconds. Bash 3.2-portable. |
| `lib/shell_completions` | Link personal CLIs' own completion output into the bash-completion v2 user dir (provision + bashrc `link_shell_completions`). Registry: builtin list + `~/.config/init-files/shell-completions`. Nothing vendored. |
| `lib/error` | Script-only `init_files_die` / `warn` / `log`. Not sourced from bashrc. Colors the `ERROR:` / `WARNING:` prefix (and `init_files_paint` / `init_files_use_color` for scripts that decorate their own output) only on a terminal; `NO_COLOR=1` off, `CLICOLOR_FORCE=1` on. |
| `lib/installer_ui` | Output style of the curated-prefs installers (`iterm2/install`, `terminal/install`, `mos/install`): `ui_status KIND TEXT` (`OK` green / `NOTE` cyan / `WARN` + `SKIP` yellow / `FAIL` red, padded, indented under the step) and `ui_next TEXT` (an instruction for the operator; queued in `INIT_FILES_NEXT_STEPS_FILE` when `provision_init_files` runs the installer, so it prints once under "Next steps" at the end; standalone it prints as a `NOTE next:` line). Color is decided in the calling shell, never inside `$(...)`. Tests: `tests/installer-ui.test`. |
| `lib/anonymous_git` | `init_files_run_anonymous CMD…`: run CMD (vim, for the plugin clones of a public-only host; `provision_init_files` and `refresh_vimrc`) so every `git` it starts is anonymous: a `git` wrapper first on PATH gives git an empty HOME / XDG_CONFIG_HOME and `-c credential.helper= -c protocol.ssh.allow=never`, clears `GIT_CONFIG_PARAMETERS` / `GIT_SSH*`. Works on git 2.18 (Rocky 8), which has neither `GIT_CONFIG_GLOBAL` nor `GIT_CONFIG_COUNT`; CMD keeps its own HOME. Tests: `tests/install-scope.test`. |
| `lib/github_known_hosts` | `init_files_seed_github_known_hosts FILE LOGFN`: put GitHub's SSH host keys into a known_hosts file before the first SSH clone, from `https://api.github.com/meta` (`ssh_keys`) over HTTPS with each key's fingerprint logged, `ssh-keyscan` only as a labeled first-contact fallback; returns 1 when neither works. Used by `provision_init_files` (never on a public-only host) and carried as an identical copy in `bootstrap_host` (`SYNC: lib/github_known_hosts`, asserted by `tests/github-known-hosts.test`), which stops with the manual command on failure. |
| `lib/interactive_input` | `bt` / `cache_ssh` path and timeout checks (sourced by bashrc). |
| `lib/local_network` | macOS Local Network grant probe (TCP connect to the private default gateway: refused = granted, "No route to host" = missing/stale). `cesh` / `cmsh` warn (never block) before launching et/mosh; `init_files_doctor` reports it plus stale-grant log events. Grants have no query API and are not in TCC.db. |
| `lib/iterm_host_label` | Local vs ssh/et/mosh label for the iTerm pane status bar (`user.hostlabel`). |
| `lib/orphan_cleanup` | MAC-gated leftover prefs / pipx detection for `init_files_cleanup_orphans`. |
| `lib/history_rotate` | Soft/hard history archive bounds + session prune (issue #9); corruption filter + `init_files_history_merge_sources` behind `rebuild_bash_history`. |
| `lib/github_bootstrap` | Guided GitHub bootstrap for `bootstrap_host` (gh HTTPS + SSH confirm/retry; issue #18 UX). |
| `lib/tool_version_cache` | Atomic write + mkdir lock helpers for tool-version `latest` / `last-report` / `last-check`. |
| `tests/*.test` | Bash unit tests (repository-helpers layout). Run via `bash tests/<name>.test` or CI. |
| `tests/lib/test-assert` | Shared `[PASS]`/`[FAIL]` helpers for tests. |
| `.github/ci/list-shell-files` | All git-tracked files minus an exclusion list (docs/data/ssh/vim/python/…); shared by bash-n / shellcheck. |
| `.github/ci/bash-n` / `.github/ci/shellcheck` | Local + CI entrypoints (`shellcheck -S info`); same file set. `shellcheck` installs the pinned, checksum-verified binary via `.github/ci/ci-shellcheck` (verbatim copy of the repository-helpers canonical file; CI no longer uses the distro package), so CI, `scripts/check` and `pre-pr-checks` run one version. |
| `scripts/check` | Local pre-PR runner: bash-n + shellcheck + `tests/*.test` (repository-helpers consumer pattern). |
| `.github/workflows/ci.yml` | Guard + `.github/ci/bash-n` / `.github/ci/shellcheck` / `tests/*.test`. |
| `.cursor/rules/no-sh-extension.mdc` | Always-on: no `.sh` suffix on tracked bash scripts. |
| `.cursor/rules/output-style.mdc` | Always-on: one output style (status words, color only on a terminal and never decided inside `$(...)`, American spelling, operator instructions queued for the end). |
| `.cursor/rules/shell-naming.mdc` | Always-on: shell function / alias names use `_`, never `-`; no exceptions (`tests/shell-naming.test` has no allowlist). |
| `AGENTS.md` | This file — long-term agent management. |
| `.cursor/rules/platform-isolation.mdc` | Always-on isolation rules for Cursor. |
| `.cursor/rules/tool-path-consistency.mdc` | Always-on tool-path contract (absolute paths, shared verifier). |
| `.cursor/rules/error-handling.mdc` | Always-on: sourced → return; scripts → `init_files_die` / warn / log. |
| `.cursor/rules/interactive-input.mdc` | Always-on: `bt` / `cache_ssh` validation; no global argv sanitizer. |
| `.gitignore` | Ignores `__pycache__` / `*.pyc` and editor junk. |
| `lib/config_paths` | Private config overlay paths + interactive clone (`INIT_FILES_CONFIG_REPO` / remembered URL → `.ssh/`, `init-files/default-users.env`, optional `init-files/bashrc.local`, optional `grok/config.toml` link). |

| `.github/CODEOWNERS` | Ownership (`@thehcma`). |

Do **not** commit user-specific material in this repo — use a **private config overlay**:

- `config/.ssh/` (shared host aliases, authorized_keys, GitHub IdentityFile template)
- `config/init-files/default-users.env` (`INIT_FILES_DEFAULT_USERS`)
- `config/init-files/bashrc.local` (optional personal aliases / helpers)
- Never hardcode a private overlay git URL in init-files (prompt / env / remembered pref)

Do **not** commit:

- `~/.config/init-files/tools` (or any host tools file)
- Backups like `~/.bashrc.bak.*`
- Machine-local state under `~/.local/state/init-files/`
- Python bytecode (`__pycache__/`, `*.pyc`) — covered by `.gitignore`

---

## Deployment model (every host)

```
~/.local/share/init-files     ← git clone of this repo (target: public)
~/.local/share/config         ← git clone of private config overlay (URL prompted)
~/.bashrc                     ← symlink → ~/.local/share/init-files/bashrc
~/.config/init-files/tools.<hostname>  ← generated by ./provision_init_files (per host; NFS-safe)
~/.config/init-files/config-repo       ← remembered private overlay git URL
```

- Editing `~/.bashrc` edits `bashrc` in the clone.
- `refresh_init_files` pulls `main`, repairs the bashrc symlink, and runs `provision_init_files` when HEAD is new for this host (or deploy drifted / `-f` / mode-transport-iterm flags). Skips provision when `last-provisioned.<hostname>` already matches HEAD. Merges curated iTerm2 prefs on macOS when provisioning (`--no-iterm` to skip; `-q` never applies prefs), then reloads `~/.bashrc` in the current shell when needed.
- Daily quiet check (`refresh_init_files -q`): when `origin/main` has moved, **offer** to update (`Update now? [Y/n]` on a TTY); otherwise print a hint. Also checks the **private config overlay** (remembered URL vs clone origin; `main` moved → offer `git pull --ff-only` then provision). A plain (non-`-q`) `refresh_init_files` run performs this same private-config-overlay check/offer too, so every run or daily check of init-files also checks and offers to update the overlay — not just the quiet path. Also detects **local deploy drift** (bashrc/vimrc/claude settings.json + CLAUDE.md symlinks, grok config.toml when the overlay has one, login bashrc hook, broken tools paths, macOS curated iTerm prefs) and offers a repair (`refresh_init_files` / `refresh_vimrc` / `refresh_claude_settings` / `refresh_grok_config` / `refresh_copilot_instructions` / `refresh_iterm_settings`) without auto-applying. A dangling grok config.toml with no overlay file is not offered as `refresh_grok_config`. Does not auto-pull without confirmation. Failed `ls-remote` (offline/auth) is **flagged** with a hint; interactive shells offer retry (may run `cache_ssh` on SSH hosts) and still continue to overlay + deploy-drift checks. The once/day throttle (`~/.local/state/init-files/last-check` + `last-check.head`, via `_init_files_daily_check_due`) is bypassed immediately whenever the clone's checked-out HEAD has moved since the stamp was last recorded — so a commit landed directly in this clone (which doubles as the live deploy source, e.g. by an agent session editing `iterm2/`/`vim/`/tool-recording code) gets its drift/provision check on the very next interactive shell, not deferred until tomorrow's stamp.
- `check_tool_versions` reprints a cached diagnostic every interactive shell; rebuilds at most once/day (no blocking network), or sooner when the `pending-updates` sidecar detects an out-of-band install drift. Outdated tools are listed in `[tool updates]` with a batch `update_tools` footer (admin handoffs separate); the first TTY that prints that report offers a Y/n upgrade once per `last-check` (cached reprints included). Concurrent shells share a rebuild lock so only one runs the check. Use `update_tools` to apply all currently outdated upgrades this account can. Skipped on `--no-dev` hosts.
- Clone belongs under **`~/.local/share/init-files`** (XDG data), not under `~/.config/`.
- Non-dev preference: `~/.config/init-files/no-dev.<hostname>` (NFS-safe). Set by `provision_init_files --no-dev` / `refresh_init_files --no-dev`; cleared by `--dev` on that host only. Plain later `provision_init_files` / `refresh_init_files` on that host stay non-dev.
- GitHub HTTPS preference: `~/.config/init-files/github-https.<hostname>` (NFS-safe flag). Set by `provision_init_files --github-https` / `refresh_init_files --github-https`, or auto when `gh` is authenticated. Cleared by `--github-ssh`. Clears https→ssh `insteadOf` on that host. Uses `gh auth git-credential` (not osxkeychain). **Canonical docs:** [README — Where the flags are available](README.md#where-the-flags-are-available).
- Public-only install: `~/.config/init-files/public-only.<hostname>` (NFS-safe flag; migrated with the other per-host prefs). Set by `bootstrap_host --public-only` / `provision_init_files --public-only` (or the first interactive question of `bootstrap_host`); cleared by an explicit `--github-https` / `--github-ssh`. Refused together with those flags and with `--key-from`. While set, plain `bootstrap_host` / `provision_init_files` / `refresh_init_files` stay public-only: anonymous HTTPS, no `github-https` / `github-ssh` marker, no `gh` probe or token, no overlay consumer or probe. One switch decides it for every consumer: `init_files_public_only_active` in `lib/config_paths` (shell: `$init_files_public_only_flag`); add new overlay consumers behind it. `init_files_doctor` reports the missing overlay / key / transport as `NOTE`. The alt-user allowlist comes from the host-local `~/.config/init-files/default-users.env` there (the overlay's is ignored). Canonical docs: [README — Credential-free install](README.md#credential-free-install---public-only).
- GitHub SSH opt-out: `~/.config/init-files/github-ssh.<hostname>`. Set by `provision_init_files --github-ssh` / `refresh_init_files --github-ssh` so gh auth does not flip the host back to HTTPS. Default without gh remains SSH via `insteadOf`.
- Tool paths: `~/.config/init-files/tools.<hostname>` (same NFS reason; legacy unscoped `tools` still loaded if present).
- **Host scope key** matches PS1 **and** `~/.local/opt/pipx/<hostname>/`: macOS `ComputerName` via `scutil` (not Bonjour `LocalHostName`); Linux short hostname. `provision_init_files` migrates `*.<LocalHostName>` / hostname-f/s prefs and pipx trees onto the canonical key when they differ.
- `host_tag()` / pipx layout use the same key (override only via `tool_host_tag` if needed).
- `init_files_doctor` — read-only deploy sanity (bashrc/vimrc/claude settings.json + CLAUDE.md + grok config.toml when the overlay has one + copilot copilot-instructions.md symlinks, login hook, iTerm curated prefs on Darwin, HEAD, tools, pipx wrapper, GitHub transport, a gh token that only works anonymously, OS tier).
- `init_files_cleanup_orphans [--apply] [--include-unregistered]` — list/remove leftover prefs and pipx trees. Keep set = current host + `~/.config/init-files/host-mac/<mac>` registry (auto on interactive start) + optional `nfs-hosts` / `--keep`. Default list is MAC-retired rename leftovers + legacy unscoped `tools` only (NFS peers are not treated as stale). Interactive shells offer `--apply` about weekly when retired leftovers are detected (`last-orphan-cleanup-offer`; skip with `INIT_FILES_SKIP_ORPHAN_CLEANUP_OFFER=1`).
- Stale pipx wrappers (`$init_tool_python3` unbound) are rebaked by `provision_init_files`, `update_pipx`, and interactive bashrc load.

### Dev vs non-dev (per host)

Some hosts are full development boxes; others should not require `git` / `python3` / `make` / `patch` / `gdb` / `colordiff`. Mode is **per host** and persists across refreshes.

| Goal | Command |
| --- | --- |
| Minimal first install | `./provision_init_files --no-dev` |
| Full install → non-dev | `refresh_init_files --no-dev` (pulls, then `provision_init_files --no-dev`, saves preference) |
| Non-dev → full | `refresh_init_files --dev` or `provision_init_files --dev` |
| Stay non-dev on later pulls | plain `refresh_init_files` / `provision_init_files` (remembered `no-dev.<hostname>`) |

Plain `provision_init_files` / `refresh_init_files` with no mode flag **keep** whatever preference is already saved. Do not assume every host is a full toolchain box.

### First-time setup on a host

**Preferred:** public bootstrap (download → run → verify → source). See [README.md](README.md). Interactive `bootstrap_host` prefers **`gh auth login` (HTTPS)**; `--key-from HOST` fetches the preferred SSH key for host hops without forcing GitHub SSH (HTTPS still wins when `gh` is logged in). GitHub SSH is for when HTTPS is unavailable; if it fails, bootstrap falls back to HTTPS when `gh` can authenticate.

```bash
curl -fsSL https://raw.githubusercontent.com/thehcma/init-files/main/bootstrap_host \
 -o /tmp/bootstrap_host
chmod +x /tmp/bootstrap_host
/tmp/bootstrap_host
# Preferred SSH key (GitHub stays HTTPS if gh logged in):
# /tmp/bootstrap_host --key-from HOST   # e.g. user@other-host
# Wait for "bootstrap_host verify" with bashrc OK, then:
source ~/.bashrc
```

Manual fallback: `gh auth login` + clone + `provision_init_files --github-https`, or SSH key + `insteadOf` + `cache_ssh` + `ssh -T` + clone + `./provision_init_files`. Private keys are never in the repo.

### Migrate an existing host (copy-based → symlink model)

Use this on any host that still has a regular-file `~/.bashrc` from the old install, or an outdated clone.

**Prerequisite:** the symlink/deploy work must already be on GitHub `main` (push from the machine that authored it). Until then, other hosts cannot pick this up via `refresh_init_files`.

Agent checklist (read this file + [README.md](README.md); then execute on the **current** host only):

1. **Identify the host**
   ```bash
   hostname; uname -a
   ls -l ~/.bashrc
   git -C ~/.local/share/init-files rev-parse --short HEAD 2>/dev/null
   git -C ~/.local/share/init-files status -sb 2>/dev/null
   ```
2. **Update or create the clone**
   - If `~/.local/share/init-files/.git` exists:  
     `git -C ~/.local/share/init-files fetch origin main && git -C ~/.local/share/init-files reset --hard origin/main`  
     (or `refresh_init_files` once a new enough bashrc is already sourced — if the running shell is still the *old* copy-based bashrc, prefer the explicit `git` commands above, then run `provision_init_files`).
   - If missing: clone as in first-time setup.
3. **Run install** (tools + symlink + shared SSH materials):
   ```bash
   ~/.local/share/init-files/provision_init_files
   # minimal host without a dev toolchain:
   # ~/.local/share/init-files/provision_init_files --no-dev
   source ~/.bashrc
   ```
   `--no-dev` makes `git` / `python3` / `make` / `patch` / `gdb` / `colordiff` optional (still recorded when present). Core tools stay required. See README.
4. **Verify**
   ```bash
   ls -l ~/.bashrc
   # expect: ~/.bashrc -> .../init-files/bashrc
   readlink ~/.bashrc
   echo "git=$init_tool_git modern=$(_init_is_modern_macos && echo yes || echo no)"
   type refresh_init_files
   check_tool_versions   # interactive shell; hints must match this OS tier
   ```
5. **Shared + GitHub SSH**
   - Private config overlay at `~/.local/share/config` (or skipped for generic install)
   - `~/.ssh/config.d/init-files-hosts.conf` and `init-files-github.conf` when overlay materials exist
   - Preferred / GitHub keys present as listed in overlay `config.github`
   - `cache_ssh` then `ssh -T git@github.com` succeeds when using SSH transport
   - Shared `authorized_keys` merge uses passphrase pubkeys only (no nopassphrase keys)
6. **Report back** to the user: hostname, `HEAD` sha, symlink OK/fail, GitHub SSH OK/fail, tool-hint sanity for this tier, any blockers.

Do **not** invent a second clone path. Do **not** copy `bashrc` over `~/.bashrc`. Do **not** push unless asked.

### Refresh bashrc from `main`

```bash
refresh_init_files
# current interactive shell is reloaded automatically when main/provision_init_files changed
```

### Refresh tool paths (after OS/tool moves)

```bash
~/.local/share/init-files/provision_init_files
source ~/.bashrc
```

| Need | Command |
| --- | --- |
| New git commits on `main` | `refresh_init_files` (provisions when HEAD is new) |
| New/moved binaries only | `provision_init_files` (or `refresh_init_files`) |
| Broken / non-symlink `~/.bashrc` | `provision_init_files` or `refresh_init_files` |
| Full install → non-dev host | `refresh_init_files --no-dev` (persists) |
| Non-dev → full install | `refresh_init_files --dev` or `provision_init_files --dev` |

**Agents:** after OS upgrades or Homebrew/tool moves on the current host, run `./provision_init_files` or `refresh_init_files` and confirm `init_files_doctor` / `check_tool_versions`. Plain `refresh_init_files` always rewrites `tools.<hostname>`.

Interactive shells also run `refresh_init_files -q` about daily.

---

## Platform isolation (non-negotiable)

Treat macOS and Linux as separate runtimes. Never let one platform’s install path, tool resolution, or hints leak into the other.

### macOS

| Tier | Gate | Policy |
| --- | --- | --- |
| Modern | `_init_is_modern_macos` (Darwin **≥ 25**) | Homebrew supported for most tools. Prefer brew absolute paths from `provision_init_files`. **Node/npm/pnpm** via nvm/fnm (user-local), not brew. |
| Older | Darwin 21.6+ and **&lt; 25** | System/Xcode (and non-brew `/usr/local` like MacGPG2) only. **Never** suggest `brew install` / `brew upgrade` even if `brew` is on PATH. Many formulae are unsupported or force multi-hour from-source builds. Prefer Xcode CLT, app bundles, MacGPG2, or GitHub releases under `~/.local`. Node via nvm/fnm. |

- **nvm/fnm first** for Node: if `~/.nvm` or fnm is present, load it and prefer it over any Homebrew `node`/`npm` on PATH (all macOS tiers). Bootstrap missing Node with [`install_node_toolchain`](install_node_toolchain) / nvm — never `brew install node` and never `npm -g` into Homebrew (EACCES when brew is owned by another account). Brew node is fallback only when nvm/fnm are absent and read-only.
- `provision_init_files` must reject Homebrew-resolved paths on older macOS (including `/usr/local/bin/*` shims into Cellar).

### Linux

- Support **Ubuntu** and **Rocky** (through 8.10).
- **Rocky 8.1** (`_init_is_rocky_8_1`): skip tool-version checks; omit git commit id in the prompt.
- Distro package currency ≠ upstream: if apt/dnf/yum already current, report **manual / upstream-only** — do **not** suggest a no-op `update_git`.
- Prefer nvm/fnm (or `~/.local`) for Node/npm; same nvm-first policy as macOS.

### Termux (Android)

- Gate: `_init_is_termux` (bashrc) / `is_termux` (`provision_init_files`) = `OSTYPE == linux-android*`. Check it **before** generic Linux logic: `uname -s` says `Linux` there, but there is no root/`sudo`, no `/etc/os-release`, and a bionic libc.
- Package manager: `pkg` (apt-based; same dpkg/`apt-cache` probes work, so the `apt` update strategy is reused) — never `sudo`, never an "ask an admin" handoff. Use `_init_apt_cmd` for hint text.
- glibc release binaries (`lib/release_install`, vendor installers) and nvm/fnm Node do not run: Termux uses `pkg install` (still no-admin, so [local-install-preference](.cursor/rules/local-install-preference.mdc) holds) and `pkg install nodejs`.
- The per-host scope key is `termux-<getprop ro.product.model>` (hostname is always `localhost`) — it is derived in **four** copies (`bashrc`, `provision_init_files`, `bootstrap_host`, which must stay standalone, and `lib/ssh_master`) that `tests/termux.test` asserts agree, so change all four together; `claude/checkpoint.py` (`host_key`) has a fifth fallback, used only outside the `claude_checkpoint` wrapper, which passes `init_files_host` itself (`CLAUDE_CHECKPOINT_HOST`), and `tests/claude-checkpoint.test` covers its sanitizing.
- Fonts: Termux draws with the single file `~/.termux/font.ttf`; `iterm2/install_meslo_nerd_font` installs the Meslo Mono Regular face there and marks it (`font.ttf.init-files`) so provision never mistakes a user-chosen font for ours.
- mosh: `cmsh` adds `--no-init` on Termux the same as elsewhere (keeps scrolling working); do not special-case it.
- LAN hops from the phone: the phone does not clone the private overlay (no credentials there). Seed only its `.ssh/` (README "Reaching your LAN machines from the phone") and the shared private key by hand over `ssh_phone_via_tunnel`; never copy the rest of the overlay and never put key paths, hostnames or usernames in this public repo. Without the seed, and with no other usable key on the phone (`~/.ssh/id_ed25519` and the other generic candidates still count), `cmsh HOST` fails in `cache_ssh` with "no usable SSH key found".

### Gates to use in code

- `_init_is_darwin`, `_init_is_modern_macos`, `_init_is_rocky_8_1`, `_init_is_termux`
- Or explicit `OSTYPE` / `/etc/os-release` checks

Never “detect brew and assume modern macOS” or “detect apt and assume all Linux is the same.”

Mac-only helpers (`osascript`, MacVim, `open`, …) must fail closed on Linux; Linux-only helpers fail closed on macOS.

---

## Error handling

- **Sourced** (`bashrc`, most of `lib/*`): fail with `return` (never `exit` — that ends the interactive shell). See [.cursor/rules/error-handling.mdc](.cursor/rules/error-handling.mdc).
- **Standalone scripts**: use [`lib/error`](lib/error) (`init_files_die` / `init_files_warn` / `init_files_log`). Do not source `lib/error` from bashrc.
- **`bootstrap_host`**: inline `die` with `SYNC: lib/error` so the script stays curl/scp-able before the clone exists.

---

## How bashrc is organized

Inside `bashrc`, keep sections lexicographically sorted where noted in the file:

1. Load `~/.config/init-files/tools` (`init_tool_*`)
2. Functions (sorted)
3. Environment / exports
4. Aliases (OS-gated blocks)
5. Shell options
6. Initialization (prompt, daily `refresh_init_files -q`, `check_tool_versions`, nvm/fnm load, …)

Interactive history / completion / `shopt` / fzf behavior for operators: [docs/shell-ux.md](docs/shell-ux.md).

Conventions:

- **Network calls in the automatic / refresh paths** (daily check, `refresh_*`, clone) go through `_init_files_net_check` / `_init_files_net_fetch` / `_init_files_net_clone` (the `_init_files_net_deadline` family: time limit, progress bar, outage message, 60 s outage memory), never a bare `git fetch` / `ls-remote` / `clone`; do not make a credential-recovery offer when `_init_files_net_outage_recent` is true. User-typed git is not wrapped. README "Network deadlines", `tests/net-deadline.test`.
- **Names**: functions and aliases use `_` as the word separator (`refresh_init_files`, never `refresh-init-files`); see [.cursor/rules/shell-naming.mdc](.cursor/rules/shell-naming.mdc).
- Call tools via `"$init_tool_…"` when an absolute path was recorded — not bare `git`/`gpg` when the tools file defines them.
- Path acceptance is shared via `lib/tool_path` (`init_files_verify_tool_path`); never use bare `[[ -x ]]` as the only gate for recorded tools.
- Prefer short **why** comments on non-obvious control flow (locks, OS-tier forks, PATH bookkeeping); operator UX belongs in [docs/shell-ux.md](docs/shell-ux.md), not a narrated bashrc.
- Quiet-prompt usernames: allowlist via `INIT_FILES_DEFAULT_USERS` from private config `init-files/default-users.env` (or env); legacy `INIT_FILES_DEFAULT_USER` merges in. Empty allowlist → no alt-user badge. Non-members get `INIT_FILES_ALT_USER` + yellow-on-red badge. Details: [docs/shell-ux.md](docs/shell-ux.md).
- Personal aliases belong in private overlay `init-files/bashrc.local` (sourced after the public alias block), not in this repo’s `bashrc`.
- New `update_*` / `detect_*_strategy` brew branches must be gated with `_init_is_modern_macos`.
- Node/npm/pnpm: nvm/fnm first on all tiers — never add a modern-macOS `brew install node` branch.
- Older macOS `update_gh` (and similar) should use GitHub release → `~/.local`, not brew.
- Do not strip Homebrew from the user’s PATH on older macOS; just do not **record** or **recommend** it.

---

## How `provision_init_files` works

1. Detect OS tier.
2. Resolve candidates → verify executable on this host.
3. On older macOS, reject paths that resolve into Homebrew (`Cellar` / `opt` / `homebrew`).
4. On **modern macOS** (TTY, not `-q`/`--force`): if missing tools have brew hints, offer Homebrew bootstrap (when needed), then **required** packages, then **optional** packages (two Y/n prompts); rediscover after installs.
5. Write `~/.config/init-files/tools.<hostname>` (includes `init_files_tools_revision` + `init_files_tools_names`).
6. Symlink `~/.bashrc` → clone `bashrc` (backup regular files once).
7. Merge shared SSH materials from private config overlay (`~/.local/share/config/.ssh/`) when present.
8. Ensure `~/.profile` or `~/.bash_profile` sources `~/.bashrc` (needed for Debian/Ubuntu SSH login shells).
9. On Darwin (not `-q`): merge curated iTerm2 / Terminal.app / Mos prefs (`iterm2/install`, `terminal/install`, `mos/install`) when present (warn-only on failure).
10. Not `-q`: link each personal CLI's own shell completion into the bash-completion user dir (`lib/shell_completions` → `maybe_link_shell_completions`).
11. On modern macOS (not `-q`): if preferred Homebrew bash is present and UserShell is not that Cellar binary, print `/etc/shells` + `chsh` setup steps.

`refresh_init_files` detects tools revision mismatch / broken paths at shell startup (doctor / warn tip). Full `refresh_init_files` provisions after pull when HEAD is not yet recorded in `last-provisioned.<hostname>`, deploy has drifted, or you pass `-f` / mode / transport / iterm flags. Bump `INIT_FILES_TOOLS_REVISION` in both `provision_init_files` and `bashrc` when the `record_tool` set changes.

Flags: `-f` / `--force`, `-q` / `--quiet`, `--no-dev` / `--dev`, `--github-https` / `--github-ssh` (per-host GitHub transport; also on `refresh_init_files`). See [README — Where the flags are available](README.md#where-the-flags-are-available).

When adding a tool bashrc needs:

1. Check whether the tool has a local/no-admin install mechanism (static GitHub-release binary, official no-sudo installer script) before defaulting to brew — see [.cursor/rules/local-install-preference.mdc](.cursor/rules/local-install-preference.mdc). If so, extend `lib/release_install` rather than brew-only `record_tool` hints.
2. Add `init_tool_*` default / usage in `bashrc`.
3. Add `record_tool` candidates + hints in `provision_init_files` (local path before brew on modern macOS; older/system vs Linux).
4. Keep path acceptance in `lib/tool_path` (do not fork a second verifier in either caller).
5. Bump `INIT_FILES_TOOLS_REVISION` in `provision_init_files` and `bashrc`.
6. Re-run `provision_init_files` on the current host and confirm `tools` + hints.

---

## Validation checklist (before claiming done)

On the **current** host after changing `bashrc` or `provision_init_files`:

1. `./provision_init_files` (if tool resolution or symlink logic changed) or rely on symlink + `source ~/.bashrc`.
2. Confirm `ls -l ~/.bashrc` is a symlink into the clone.
3. Interactive: `check_tool_versions` — hints must match this OS tier (no brew on older macOS; no fake `update_git` when distro-capped on Linux).
4. Spot-check gates: `_init_is_modern_macos` / `_init_is_darwin` as expected for this machine.
5. If shell sources changed: `scripts/check` (or `bash .github/ci/shellcheck`) — `shellcheck -S info` must be clean on the full inventory.
6. Call out remaining risk on **other** tiers (e.g. “validated on older macOS; still need modern macOS + Linux”).

Known validation matrix:

| Change type | Prefer validating on |
| --- | --- |
| Homebrew / modern macOS paths | Darwin 25+ host |
| Older macOS / no-brew | Darwin 21.x host |
| Linux / nvm / distro git | Ubuntu and Rocky 8.1 if touching that gate |

Do not push unvalidated isolation changes that only worked on one tier without saying so.

---

## Git / release workflow

- Default branch: `main`.
- Commit and push **only when the user asks**.
- After push, other hosts pick up via `refresh_init_files` (or the daily quiet check).
- Local uncommitted work in `~/.local/share/init-files` is the live bashrc (symlink). `refresh_init_files` that resets to `origin/main` **will discard** unpushed commits/edits — commit/push (or stash) before forcing refresh if you care about them.
- Prefer small, reviewable commits: isolation fixes, symlink/deploy mechanics, and feature aliases are easier to validate separately across OSes.

---

## Session handoff across machines

Cursor chats do not sync across hosts. To continue work elsewhere:

1. **Push `main`** when asked (required before other hosts can migrate to new deploy mechanics).
2. On the other host, open a new agent chat and point it at **`AGENTS.md`** (and optionally paste the handoff below).
3. The agent should follow **Migrate an existing host** above (or first-time setup if the clone is missing).

### Pasteable handoff prompt

```text
Read and follow AGENTS.md (and README.md).
This host needs the symlink deploy model: ~/.bashrc → ~/.local/share/init-files/bashrc.

Prereq: prefer gh auth login (HTTPS). For SSH-only hosts: passphrase SSH key on disk.

If ~/.local/share/init-files is missing:
  curl -fsSL https://raw.githubusercontent.com/thehcma/init-files/main/bootstrap_host -o /tmp/bootstrap_host
  chmod +x /tmp/bootstrap_host
  /tmp/bootstrap_host
  # Preferred SSH key only (GitHub HTTPS if gh logged in):
  # /tmp/bootstrap_host --key-from HOST   # e.g. user@other-host
  # Force GitHub SSH: --github-ssh
  # Wait for verify (bashrc OK), then:
  source ~/.bashrc

If the clone already exists:
1. Fetch/reset the clone at ~/.local/share/init-files to origin/main (or refresh_init_files).
2. Run ~/.local/share/init-files/provision_init_files && source ~/.bashrc
   (or ~/.local/share/init-files/bootstrap_host for a full re-check)
3. Verify symlink, init_tool_*, refresh_init_files, insteadOf, github.com SSH config, and check_tool_versions for THIS OS tier.
4. Optional: private config overlay (prompted URL) for shared SSH; passphrase keys only.
5. Report hostname, HEAD, verify results, and any blockers.

Do not push unless I ask. Do not copy bashrc over ~/.bashrc. Prefer gh auth / HTTPS; use SSH when required.
```

Copying transcript UUID dirs is optional secondary context, not a substitute for a pushed `main` and this handoff.

---

## Anti-patterns

- Copying `bashrc` into `~/.bashrc` instead of symlinking (old model — migrate away).
- Suggesting `brew install` / `brew upgrade` on older macOS because brew exists on PATH.
- Recording `/usr/local/bin/git` (Cellar shim) into `tools` on older macOS.
- Suggesting `brew install node` for npm/pnpm (use nvm/fnm instead).
- Skipping nvm/fnm load just because a Homebrew `npm` is already on PATH.
- Suggesting `update_git` when the package manager cannot actually upgrade (Linux distro-capped).
- Changing Linux and macOS behavior with a single ungated PATH heuristic.
- Forking tool-path validation in `bashrc` / `provision_init_files` instead of `lib/tool_path`.
- Defaulting a new brew-installable tool to brew without checking for a local (no-admin) install mechanism first (see `.cursor/rules/local-install-preference.mdc`).
- Hand-rolling another "download a GitHub release, extract, symlink into `~/.local`" implementation instead of extending `lib/release_install`.
- Adding tracked bash scripts with a `.sh` suffix (see `.cursor/rules/no-sh-extension.mdc`).
- A bare `git fetch` / `ls-remote` / `clone` in a refresh or startup path (a dead network hangs the shell; use the `_init_files_net_*` wrappers).
- Defining a shell function or alias with a hyphen in its name (see `.cursor/rules/shell-naming.mdc`).
- Calling `exit` from sourced bashrc functions (use `return`; scripts use `init_files_die`).
- Building a repo-wide argv sanitizer for interactive helpers (validate `bt` / `cache_ssh` entry points only).
- Committing host `tools` files or secrets.
- Committing `__pycache__` / `*.pyc` (use `.gitignore`).
- Putting private key material or shared pubkeys in init-files (use a private config overlay `.ssh/`).
- Hardcoding a private overlay git URL in init-files (prompt / `INIT_FILES_CONFIG_REPO` / remembered pref only).

---

## Shared + GitHub SSH

Canonical materials under a **private config overlay** → `~/.local/share/config/.ssh/`:

| File | Role |
| --- | --- |
| `authorized_keys.shared` | Passphrase pubkeys every host should accept (merged into `~/.ssh/authorized_keys`) |
| `config.hosts` | Host aliases / IdentityFiles for your machines |
| `config.github` | `Host github.com` IdentityFile order (existing keys only) |

Legacy: `authorized_keys.house` / `config.house` still accepted; installed snippet is `init-files-hosts.conf` (stale `init-files-house.conf` removed after install).

`provision_init_files` / `bootstrap_host` prompt for the overlay git URL when interactive (remembered in `~/.config/init-files/config-repo`), clone it, and verify the three files exist. See [README — Private config overlay (SSH)](README.md#private-config-overlay-ssh).

**Policy:** prefer passphrase-protected keys. Private keys live only under `~/.ssh/` on each host. GitHub SSH IdentityFiles come from overlay `config.github` (typically personal ed25519 then other keys; OpenSSH 8 / FIPS hosts may decline RSA). Never nopassphrase keys for shared access. Use `cache_ssh` before BatchMode / `refresh_init_files` fetches on SSH hosts.

**New hosts:** prefer `gh auth login` (HTTPS). Interactive `bootstrap_host` offers that first. `--key-from HOST` copies the preferred SSH key for host hops and does **not** force GitHub SSH. GitHub SSH (`--github-ssh` / chooser) when HTTPS is unavailable; if SSH verify fails, bootstrap falls back to HTTPS when `gh` can authenticate. When `gh auth status` succeeds, prefer HTTPS automatically (remembered; `gh auth git-credential`). Opt out with `provision_init_files --github-ssh` / `refresh_init_files --github-ssh` (`github-ssh.<hostname>`). Force HTTPS with `--github-https`. Details: [README — Where the flags are available](README.md#where-the-flags-are-available).

**Multiple `gh auth login` accounts:** only one account is active per host for HTTPS git ops. `_init_files_record_gh_account` remembers, per remote label (`init-files` / `private-config`), which logged-in account last succeeded (`~/.local/state/init-files/gh-account.<label>.<hostname>`). On a later auth failure, `_init_files_maybe_offer_gh_account_switch` (wired into `_init_files_offer_remote_check_retry`) offers `gh auth switch --hostname github.com --user <that account>` when it differs from the currently-active one and is still logged in — an identity switch, never a `GH_TOKEN`/token-based workaround. See [README — Multiple gh auth login accounts](README.md#multiple-gh-auth-login-accounts).

## Quick commands for agents

```bash
# Where am I?
hostname; uname -r; [[ -f /etc/os-release ]] && . /etc/os-release && echo "$ID $VERSION_ID"

# Deploy state
ls -l ~/.bashrc
git -C ~/.local/share/init-files status -sb
git -C ~/.local/share/init-files log -1 --oneline

# Reinstall tools + symlink
~/.local/share/init-files/provision_init_files

# Local CI parity (bash -n + shellcheck -S info + tests/*.test)
~/.local/share/init-files/scripts/check

# Pull main (destructive to unpushed clone state if reset)
# refresh_init_files
```
