# init-files

Canonical interactive **bash** init for macOS (Darwin 21.6+) and Linux (Ubuntu, CentOS, Rocky through 8.10). Shared via symlink; per-host tool paths are generated locally.

| Read this when… | Go to |
| --- | --- |
| First setup / refresh / install flags | sections below |
| History, Tab completion, `**` globs, fzf, bash upgrades | **[docs/shell-ux.md](docs/shell-ux.md)** |
| iTerm2 font / colors / keys (macOS) | **[iterm2/README.md](iterm2/README.md)** (`export_iterm_settings` / `upload_iterm_settings` / `test_iterm_settings` / `refresh_iterm_settings`) |
| Vim 9 + plugins (cross-platform) | **[vim/README.md](vim/README.md)** (`refresh_vimrc`) |
| Copilot CLI personal guidelines (`~/.copilot/copilot-instructions.md`) | **[copilot/README.md](copilot/README.md)** (`refresh_copilot_instructions`) |
| Agent / platform-isolation rules | [AGENTS.md](AGENTS.md) |
| Private config overlay (SSH + user policy) | [Private config overlay (SSH)](#private-config-overlay-ssh) |

## Contents

- [On-disk layout](#on-disk-layout)
- [Interactive shell (quick taste)](#interactive-shell-quick-taste)
- [Process: first-time installation](#process-first-time-installation)
- [Process: refreshing from GitHub](#process-refreshing-from-github)
- [When to re-run `provision_init_files` vs `refresh_init_files`](#when-to-re-run-provision_init_files-vs-refresh_init_files)
- [Process: migrate an existing host](#process-migrate-an-existing-host-old-copy--symlink)
- [SSH control masters](#ssh-control-masters-ssh_master)
- [Browser profiles](#browser-profiles-chrome-edge-browser_profile)
- [Network restart](#network-restart-network_restart)
- [Termux (Android phone)](#termux-android-phone)
- [Platform notes](#platform-notes)
- [Private config overlay (SSH)](#private-config-overlay-ssh)

---

## On-disk layout

| Path | Role |
| --- | --- |
| `~/.local/share/init-files` | Git clone of this repo (XDG data). Source of truth for `bashrc` / `provision_init_files` / `bootstrap_host`. |
| `~/.bashrc` | **Symlink** → `~/.local/share/init-files/bashrc` |
| `~/.config/init-files/tools.<hostname>` | Absolute tool paths from `provision_init_files` (NFS-safe; legacy `tools` still read) |
| `~/.config/init-files/no-dev.<hostname>` | Presence = **this host** is non-dev (NFS-safe; plain install/refresh keep it) |
| `~/.config/init-files/github-https.<hostname>` | Presence = **this host** uses GitHub HTTPS (no https→ssh `insteadOf`) |
| `~/.config/init-files/github-ssh.<hostname>` | Presence = **this host** prefers SSH even when `gh` is logged in |
| `~/.config/init-files/public-only.<hostname>` | Presence = **this host** was installed with `--public-only` (no GitHub login, SSH key steps or private overlay); see [Credential-free install](#credential-free-install---public-only) |
| `~/.local/state/init-files/` | Refresh stamp / state (XDG state) |
| `~/.local/state/bash/` | Per-session history + `history.all` archive — see [shell UX](docs/shell-ux.md) |
| `docs/shell-ux.md` (in the clone) | Operator guide: history, completion, globs, fzf, `check_tool_versions` |

Do not put the clone under `~/.config/` — that tree is for host-local config (`tools` only). Shared content lives in `~/.local/share/init-files`.

**`<hostname>` scope key:** same label as the shell prompt **and** pipx layout (`~/.local/opt/pipx/<hostname>/`). On macOS that is **`scutil --get ComputerName`** (not Bonjour `LocalHostName` / `hostname -s`, which can pick up conflict suffixes). On Linux it is the short hostname. `provision_init_files` migrates preference files and pipx trees from legacy names (`LocalHostName`, `hostname -f`/`-s`) onto this key when they differ.

```
~/.bashrc  ──symlink──►  ~/.local/share/init-files/bashrc   (tracked)
                         ~/.local/share/init-files/provision_init_files  (tracked)
                         ~/.local/share/init-files/docs/shell-ux.md
~/.config/init-files/tools.<hostname>                       (generated per host; NFS-safe)
~/.config/init-files/no-dev.<hostname>                      (optional; remembered per host)
~/.config/init-files/github-https.<hostname>                (optional; HTTPS GitHub on this host)
~/.config/init-files/github-ssh.<hostname>                  (optional; force SSH despite gh auth)
~/.config/init-files/nfs-hosts                              (optional; extra keep names for cleanup)
~/.config/init-files/host-mac/<mac>                         (auto; MAC→hostname live registry)
~/.config/init-files/host-mac-retired                       (auto; names this MAC used to claim)
~/.local/opt/pipx/<hostname>/                               (per-host pipx; same scope key)
~/.local/state/bash/history.all                             (shared command history archive)
```

Editing `~/.bashrc` edits the file in the clone. A successful `refresh_init_files` updates that clone from GitHub; the symlink does not need to be rewritten unless it was replaced by a regular file.

Homebrew-resolved paths are used only on **macOS 26+ (Darwin 25+)**. Older macOS installs use system/Xcode paths only (Homebrew shims are rejected). On those older releases `brew install` is often impractical: many formulae are no longer supported, and dependency builds can take forever — so init-files never recommends brew there even if Homebrew happens to be installed. On modern macOS, interactive `./provision_init_files` can offer to install Homebrew and missing brew packages (required, then optional).

---

## Interactive shell (quick taste)

Full examples and behavior: **[docs/shell-ux.md](docs/shell-ux.md)**.

| Feature | What it feels like |
| --- | --- |
| `globstar` | `rm -rf **/__pycache__` — recursive `**` globs |
| `autocd` | Type a directory name (no `cd`) to enter it |
| Better Tab | Case-insensitive; lists ambiguous matches on first Tab; optional bash-completion |
| fzf (if installed) | `Ctrl-R` fuzzy history, `Ctrl-T` files, `Alt-C` directories; modern macOS: bat/lsd previews + `fif` |
| Shared history | New tabs already know commands from other sessions via `history.all` |
| `check_tool_versions` | Daily status for bash/git/gh/… plus install hints for missing **fzf** / **bash-completion** |
| `init_files_doctor` | One-shot deploy sanity (symlink, tools, pipx, GitHub transport) |

```bash
check_tool_versions          # includes bash on a current report
init_files_doctor            # OK/WARN/FAIL summary
shopt -p globstar autocd     # expect -s on bash ≥ 4
```

Optional shell UX: **modern macOS** Homebrew **bash** + **bash-completion@2** are required (offered by `./provision_init_files`); `fzf`/`bat`/`lsd`/`ripgrep` are offered as a local (no-admin) install on every tier, falling back to `brew install fzf bat lsd ripgrep` (macOS) or `sudo apt install fzf bat lsd ripgrep` (Linux, or dnf) only if declined/failed. The CodeRabbit CLI (`coderabbit`/`cr`) is offered the same way on dev hosts (not on `--no-dev`) but through the vendor installer (needs `curl`, `unzip` and `git`; there is no brew/apt fallback; set `INIT_FILES_CODERABBIT_VERSION` to pin a version; sign in with `cr auth login` yourself; the script is trusted on first use, over https only). With the CLI present and no CodeRabbit agent skill installed, provision (interactive runs on dev hosts) and `update_coderabbit` also print the install plan of `coderabbit skills --agent` and the confirm command it names, without applying it: installing the skills is a per-machine choice you approve yourself, and `INIT_FILES_CODERABBIT_SKILLS_PREVIEW=0` silences the preview. Then `./provision_init_files` + new shell. Enables fzf previews (`bat`/`lsd`) and `fif` (rg→fzf). `prompt_fancy` installs starship locally (`~/.local/bin`) when missing, falling back to this OS's package manager only if that fails.

---

## Process: first-time installation

Do this once per host (or after wiping the clone / tools file). Prefer **`gh auth login` (HTTPS)**; use `--key-from` to copy a preferred SSH key for host hops without forcing GitHub SSH; use `--github-ssh` only when HTTPS is unavailable.

### Preferred: public `bootstrap_host` (download, then run)

Shared SSH materials + user policy stay in a **private config overlay** (`~/.local/share/config`; git URL prompted / `INIT_FILES_CONFIG_REPO`, remembered in `~/.config/init-files/config-repo`). Generic init-files is prepared for a **public** repo so bootstrap works via curl without auth for the dotfiles themselves.

**Exact steps on the new host:**

```bash
# 1) Download (preferred over curl|bash — clearer errors)
curl -fsSL https://raw.githubusercontent.com/thehcma/init-files/main/bootstrap_host \
  -o /tmp/bootstrap_host
chmod +x /tmp/bootstrap_host

# 2) Run — interactive chooser defaults to gh auth (HTTPS)
/tmp/bootstrap_host
# minimal:  /tmp/bootstrap_host --no-dev
# preferred SSH key only (GitHub stays HTTPS if gh logged in):  /tmp/bootstrap_host --key-from HOST
# force GitHub SSH:  /tmp/bootstrap_host --github-ssh
# no GitHub credentials at all (public repo only):  /tmp/bootstrap_host --public-only --no-dev
```

Interactive prompts (when no transport flag / remembered preference):

0. **`Install without GitHub credentials (public repository only)? [y/N]`** — asked first, also when `gh` is already logged in (not asked with `--key-from`, an explicit transport flag, or a remembered choice). `y` is the same as `--public-only`; see [Credential-free install](#credential-free-install---public-only).
1. **gh auth login (HTTPS)** — recommended; may offer `brew install gh` on modern macOS, then runs `gh auth login`
2. **SSH — copy preferred key** from a donor host (prompts for `HOST`, e.g. `user@other-host`) — also selects GitHub SSH; if GitHub rejects RSA and a personal ed25519 GitHub key is missing, bootstrap falls back to HTTPS when `gh` can authenticate
3. **SSH — key already on this machine**

`--key-from HOST` alone only fetches the preferred SSH key; GitHub transport still follows `gh` auth / flags / remembered prefs (HTTPS preferred).

**Before an SSH clone, bootstrap checks the pieces and names the one that is missing** instead of ending in a git error:

- **Key file.** A key fetched with `--key-from` (and one already on the host) must be a private key: an empty file, a public key or an error page stops the run and names the file.
- **Host key.** `github.com` must be in `~/.ssh/known_hosts` (a non-interactive `git clone` cannot ask to trust it). The keys come from GitHub's published list, `https://api.github.com/meta` (`ssh_keys`), over HTTPS, and each added key's fingerprint is printed so it can be compared by eye; `ssh-keyscan` is used only when that list is unreachable, and the log line says it is unverified first contact. When neither works the run stops with the command to add the keys by hand (or to avoid SSH: `--github-https`, `--public-only`). `provision_init_files` uses the same library (`lib/github_known_hosts`); a `--public-only` install adds no host key at all.
- **Authentication.** `ssh -T git@github.com` runs before the clone; when it fails, the report shows the key candidates, the ssh version and what the agent looks like from this shell (not running, running with no key, N keys loaded).
- **Agent in a shell that has no `SSH_AUTH_SOCK`** (an agent's tool shell): `eval "$(ssh_agent_find [KEY_FILE])"` finds the ssh-agent under `~/.ssh/agent/` that lists the key (any key when none is named) and sets `SSH_AUTH_SOCK`; it only reads, never starts an agent or adds a key.

The `=== bootstrap_host verify ===` block ends with what was done and what was skipped (`did:` / `skipped:`), says when the host's stock `~/.bashrc` was replaced by the symlink and where the backup is, and notes a missing alternate-user allowlist.

When shared SSH materials are desired, bootstrap/provision may also prompt for your **private config overlay** git URL (remembered; never hardcoded in this repo). Example: `https://github.com/OWNER/private-config.git`. For GitHub HTTPS overlays, the clone path checks `gh auth status`, offers `gh auth login` when needed (2FA/SSO), wires `gh auth git-credential`, and surfaces clone errors — it does not fall back to username/password prompts.

**3) Only after** the `=== bootstrap_host verify ===` block shows `bashrc: … OK`:

```bash
source ~/.bashrc
```

`source ~/.bashrc` before a successful verify does nothing useful (no symlink yet).

Confirm:

```bash
ls -l ~/.bashrc          # -> …/init-files/bashrc
git -C ~/.local/share/init-files rev-parse --short HEAD
type refresh_init_files
```

If a previous attempt already left an SSH key on this host and you want GitHub SSH:

```bash
/tmp/bootstrap_host --github-ssh      # or choose option 3
# after verify OK:
source ~/.bashrc
```

When you change `bootstrap_host` here, update the public raw URL host so curl bootstrap stays current.

### Credential-free install (`--public-only`)

For a host that only needs the shell setup (a server, a service account): no GitHub login, no SSH key copied onto it, no private config overlay.

```bash
# on the host, or over ssh as one non-interactive command:
curl -fsSL https://raw.githubusercontent.com/thehcma/init-files/main/bootstrap_host -o /tmp/bootstrap_host
chmod +x /tmp/bootstrap_host
/tmp/bootstrap_host --public-only --no-dev     # add --no-dev unless this is a development box
```

Pass `--public-only` explicitly when unattended: without a flag and without a terminal, `bootstrap_host` falls back to the SSH path (or HTTPS when `gh` is already logged in).

**What it does:** clones `https://github.com/thehcma/init-files.git` anonymously (global and system git config are ignored for that clone, so a configured https→ssh rewrite, credential helper, auth header or askpass cannot turn it into an authenticated or SSH clone), then runs `provision_init_files --public-only`.

**What it skips** (and says so in its output): GitHub login (`gh`), SSH key steps, `--key-from`, the private config overlay, and everything read from the overlay: shared `authorized_keys`, host / GitHub / agent ssh snippets, the LAN host snippet, the overlay's `CLAUDE.md` (the repository's own is used; an existing `~/.claude/CLAUDE.md` link into the overlay is removed), grok config, `bashrc.local`, the overlay's `default-users.env` (a host-local one is read instead, see below), Blumkin links, and private-config probes and update offers. It adds no `github.com` host key to `~/.ssh/known_hosts` (nothing uses SSH). **What it keeps** because it needs neither a credential nor SSH: the vim-plug install (`PlugInstall` clones public plugin repositories over anonymous HTTPS, also from `refresh_vimrc`: a `git` wrapper (`lib/anonymous_git`) hides your git configuration, credential helper and any https-to-ssh rewrite from those clones, and works on git 2.18; it warns and continues when the network is down) and the Claude Code and Copilot config links (local symlinks, whether or not those tools are installed yet).

**What it still needs.** `git`, `curl` and `tar` are checked before any question is asked. On Linux and Termux the rest of what `provision_init_files` requires is checked next (`gpg`, `vim`, `ssh`, `ssh-add`, `ssh-agent`, `ssh-keygen`, `cmp`; macOS gets them from Xcode CLT or the Homebrew offer). Each check reports all of its own missing commands in one message, with the install command for the detected package manager, before anything on the host changes. If `git`, `curl` or `tar` is missing, that is reported first; the second check (the rest) runs on the next try. `--force` skips the checks that only `provision_init_files` cares about. Making those tools optional for public-only was considered and left as is (see [#78](https://github.com/thehcma/init-files/issues/78)): the goal is one command, no login and no key, on a host with `git`, `curl`, `tar` and the ordinary base tools, not a host with only `git` and `curl`.

**Optional-tool hints skip desktop tools on a headless host.** A Linux host with no `DISPLAY` / `WAYLAND_DISPLAY` and no installed desktop session (nothing under `/usr/share/xsessions` or `/usr/share/wayland-sessions`) is not told about `gvim`, VNC, `terminator`, Chrome or KDE (`kwin`); a VNC desktop server, which installs session files, still is.

**It is remembered per host** in `~/.config/init-files/public-only.<hostname>` (moved with the other per-host preferences when the host label changes). Plain `bootstrap_host`, `provision_init_files` and `refresh_init_files` runs stay public-only: they keep anonymous HTTPS, write no `github-https` / `github-ssh` marker, never ask `gh` for a token and never probe or offer an overlay update. `init_files_doctor` reports the missing overlay, SSH key and transport as `NOTE`, not `WARN`.

**The alt-user badge.** The yellow-on-red badge for a login that is not one of your usual users needs an allowlist, normally from the overlay's `default-users.env`. A public-only host has no overlay, so it reads the host-local `~/.config/init-files/default-users.env` instead (same format); without it there is no badge. For example, to highlight any login but `hcma`:

```bash
printf 'INIT_FILES_DEFAULT_USERS=hcma\n' > ~/.config/init-files/default-users.env
```

(`INIT_FILES_DEFAULT_USERS` set in the environment still wins.)

**Combining options.** `--public-only` with `--github-https`, `--github-ssh` or `--key-from` is refused.

**Adding credentials later** (no re-clone). Provision does not log in for you, so have the credential ready first: install and log in `gh` (`gh auth login`) for HTTPS, or copy a GitHub-registered SSH key onto the host and load it (`cache_ssh`) for SSH. Without one, `provision_init_files --github-https` warns and continues, and the host is no longer public-only but cannot reach the overlay either.

```bash
gh auth login                                                    # HTTPS; or put an SSH key in place for --github-ssh
~/.local/share/init-files/provision_init_files --github-https    # or --github-ssh; clears the public-only state
```

Then the overlay and SSH setup run as in a normal install.

### scp fallback (no curl)

```bash
scp ~/.local/share/init-files/bootstrap_host newhost:/tmp/
# on newhost:
chmod +x /tmp/bootstrap_host
/tmp/bootstrap_host                 # chooser: prefer gh auth
# or: /tmp/bootstrap_host --key-from HOST
# after verify OK:
source ~/.bashrc
```

### Manual fallback (without `bootstrap_host`)

#### 0a. Prefer HTTPS with gh (recommended)

```bash
# modern macOS: brew install gh   # if needed
gh auth login
git clone https://github.com/thehcma/init-files.git ~/.local/share/init-files
~/.local/share/init-files/provision_init_files --github-https
source ~/.bashrc
```

#### 0b. Provision GitHub SSH access (when HTTPS / gh is not an option)

```bash
# On an already-working host (example):
# scp ~/.ssh/<preferred-or-github-key>{,.pub} newhost:~/.ssh/
# On the new host:
chmod 700 ~/.ssh
chmod 600 ~/.ssh/<private-key>
chmod 644 ~/.ssh/<private-key>.pub
```

Bootstrap git to rewrite HTTPS GitHub URLs to SSH:

```bash
git config --global url."git@github.com:".insteadOf "https://github.com/"
```

Add GitHub’s host key and a `Host github.com` block (`User git`, IdentityFiles for keys that exist). After the clone exists, `./provision_init_files` does this from the private config overlay when present; for the **first** clone you can either:

- run the two commands above, trust github.com on first connect, and ensure `~/.ssh/config` has:

```sshconfig
Host github.com
    HostName github.com
    User git
    IdentityFile ~/.ssh/id_ed25519_github
    IdentityFile ~/.ssh/<preferred-key>
    IdentitiesOnly yes
```

- or copy overlay `config.github` from another host’s `~/.local/share/config/.ssh/` into `~/.ssh/config.d/` with `Include ~/.ssh/config.d/*.conf` enabled.

Unlock the key and verify:

```bash
# Prefer the IdentityFile that works on this host (ed25519 often needed on OpenSSH 8 / FIPS):
ssh-add -t 4h ~/.ssh/id_ed25519_github 2>/dev/null \
  || ssh-add -t 4h ~/.ssh/<preferred-key>
ssh -T git@github.com
# success looks like: Hi <user>! You've successfully authenticated...
```

#### 1. Clone the repo

```bash
git clone https://github.com/thehcma/init-files.git ~/.local/share/init-files
# equivalent over SSH once insteadOf is set:
# git clone git@github.com:thehcma/init-files.git ~/.local/share/init-files
```

Requires `git` and network access. For SSH mode, also the GitHub SSH key from step 0b. Prefer HTTPS + `gh auth` when available (step 0a / `bootstrap_host` chooser).

#### 2. Run `provision_init_files`

```bash
~/.local/share/init-files/provision_init_files
```

Flags (also accepted by `bootstrap_host` and forwarded to `provision_init_files`):

| Flag | Meaning |
| --- | --- |
| `-f` / `--force` | Install even if required tools are missing |
| `-q` / `--quiet` | Less status output |
| `--no-dev` | Do not require development tools (`git`, `python3`, `make`, `patch`, `gdb`, `colordiff`); still record them when present. Core tools (`ssh*`, `curl`, `vim`, `gpg`, `cmp`) stay required. **Persists** this host as non-dev. |
| `--dev` | Require development tools again; **clears** the saved non-dev preference. |
| `--github-https` | Use HTTPS for GitHub git (clear https→ssh `insteadOf`). **Persists** for this host (`github-https.<hostname>`). Also auto-selected when `gh` is authenticated and SSH was not remembered. Same flag on `refresh_init_files`. See [Where the flags are available](#where-the-flags-are-available). |
| `--github-ssh` | Use SSH via `insteadOf`. **Persists** as `github-ssh.<hostname>` so gh auth does not flip the host back to HTTPS. Same flag on `refresh_init_files`. |
| `--public-only` | Install from the public repository only: no GitHub login, SSH key steps or private overlay. **Persists** as `public-only.<hostname>`. Refused together with `--github-https` / `--github-ssh`; a later `--github-https` / `--github-ssh` clears it. See [Credential-free install](#credential-free-install---public-only). |
| `--no-iterm` | On macOS, skip merging curated iTerm2 prefs (default: merge when not `-q`). Same flag on `refresh_init_files`. |
| `--iterm` | Merge curated iTerm2 prefs on macOS (default when not `-q`; kept for compatibility). |
| `-h` / `--help` | Usage |

If neither `--no-dev` nor `--dev` is passed, `provision_init_files` honors a previously saved non-dev preference (so re-running plain `provision_init_files` on a minimal host stays non-dev). Same for `--github-https` / `--github-ssh` and the saved GitHub transport preference. When no transport flag is remembered, **`gh auth status` succeeding prefers HTTPS**.

What `provision_init_files` does, in order:

1. Detects the OS tier (modern macOS / older macOS / Linux).
2. Resolves absolute paths for tools bashrc calls (`gpg`, `vim`, `git`, OpenSSH, `curl`, `python3`, …).
3. Prints OK / missing lines (with install hints). On **modern macOS** with a TTY (not `-q`/`--force`), offers Homebrew bootstrap if needed, then required brew packages, then optional brew packages (two Y/n prompts); rediscovers after installs.
4. Required gaps still abort unless `--force` (or the tool is optional under `--no-dev`).
5. Writes `~/.config/init-files/tools.<hostname>` (shell assignments, not exported; includes `init_files_tools_revision`).
6. Symlinks `~/.bashrc` → `~/.local/share/init-files/bashrc`.
   - If `~/.bashrc` was a regular file, it is backed up once as `~/.bashrc.bak.<timestamp>`.
   - If it already points at the clone, install is a no-op for the link.
7. Merges shared SSH materials from private config (`~/.local/share/config/.ssh/`).
8. Installs GitHub SSH snippet from config `.ssh/config.github`, ensures `github.com` known_hosts (GitHub's published host keys over HTTPS, fingerprints printed), and applies this host’s GitHub transport: SSH hosts get  
   `git config --global url."git@github.com:".insteadOf "https://github.com/"`; HTTPS hosts clear that rewrite (warns if the private key is missing only in SSH mode).
9. Persists or clears `no-dev.<hostname>`, `github-https.<hostname>`, and `github-ssh.<hostname>` according to flags / saved preference / gh auth.
10. Ensures `~/.profile` / `~/.bash_profile` sources `~/.bashrc` (login shells).
11. On macOS (not `-q`, not `--no-iterm`): merges curated terminal prefs — iTerm2 (`iterm2/install`), Terminal.app font (`terminal/install`), and Mos per-app scroll overrides (`mos/install`).
12. Not `-q`: links each personal CLI's own shell completion (`blumkin`, …) into `~/.local/share/bash-completion/completions/` so bash-completion lazy-loads it. Nothing vendored — run `link_shell_completions` to refresh on demand; a daily drift check nudges when a tool is newer than its linked script.
13. On modern macOS (not `-q`): if login shell is not the preferred Homebrew Cellar bash, prints `/etc/shells` + `chsh` steps.

### Dev vs non-dev mode

**Full (default):** development tools are required. Missing `git` / `python3` / `make` / … aborts install (unless `-f`).

**Non-dev (`--no-dev`):** those development tools are **optional** — missing ones do not abort, but are still recorded when present. Core tools (`ssh*`, `curl`, `vim`, `gpg`, `cmp`) stay required.

Preference is **per hostname**, stored as `~/.config/init-files/no-dev.<hostname>` (so NFS-shared homes can mix modes — e.g. one host `--no-dev`, another full). Plain `provision_init_files` / `refresh_init_files` with no mode flag **keep** that host’s mode. Use `--dev` on that host to clear it.

Legacy unscoped `~/.config/init-files/no-dev` or `~/.local/state/init-files/no-dev` is migrated onto the current hostname on first use, then removed so it does not affect other NFS clients.

| Goal | Command |
| --- | --- |
| First setup on a minimal host | `./provision_init_files --no-dev` then `source ~/.bashrc` |
| Switch full install → non-dev | `refresh_init_files --no-dev` then `source ~/.bashrc` |
| Switch non-dev → full install | `refresh_init_files --dev` (or `provision_init_files --dev`) then `source ~/.bashrc` |
| Stay non-dev while pulling updates | plain `refresh_init_files` / `provision_init_files` (remembered mode) |

```bash
# Minimal host (first time, after clone):
~/.local/share/init-files/provision_init_files --no-dev
source ~/.bashrc

# Existing full install → non-dev box:
refresh_init_files --no-dev
source ~/.bashrc

# Non-dev → require the full toolchain again:
refresh_init_files --dev
source ~/.bashrc
```

Confirm mode:

```bash
# macOS: ComputerName (same as PS1). Linux: short hostname.
ls -l ~/.config/init-files/no-dev."${init_files_host:-$(scutil --get ComputerName 2>/dev/null || hostname -s)}"
# exists ⇒ this host is non-dev
# or after provision_init_files: look for "Mode: --no-dev" / "Mode: full install" in the output
```

Without `git`, `refresh_init_files` cannot pull updates until git is available; re-run `provision_init_files` (with `--no-dev` if that is still the intent) once git exists.

### 3. Load the new shell config

```bash
source ~/.bashrc
```

That one `source` is only for the **current** session (install cannot change an already-running shell). New terminals / SSH logins should load automatically.

On Debian/Ubuntu (and other Linux login shells), bash reads `~/.profile` (or `~/.bash_profile` if present), **not** `~/.bashrc`, unless those files source it. `./provision_init_files` appends an init-files hook so login shells load `~/.bashrc` (bashrc is idempotent if sourced twice). If a custom `~/.bash_profile` omitted that, re-run `provision_init_files` after this fix.

`refresh_init_files` reloads `~/.bashrc` in the **current** interactive shell when it updates the clone or re-runs install — you should not need a manual `source` after refresh. A one-time `source ~/.bashrc` is still needed after a bare `./provision_init_files` in an already-running shell.

```bash
ls -l ~/.bashrc
# … -> …/init-files/bashrc

echo "$init_tool_git"
type refresh_init_files
```

Optional: `check_tool_versions` (runs automatically in interactive shells on **full** installs) should match this host’s OS tier — no `brew install` / `brew upgrade` hints on older macOS. Skipped entirely when `~/.config/init-files/no-dev.<hostname>` is present.

---

## Process: refreshing from GitHub

Use this whenever you want the latest `main` (bashrc / provision / rules). Full refresh provisions when the clone HEAD is new for this host (or deploy drifted); use `-f` to always re-run `provision_init_files`.

### Manual refresh

```bash
refresh_init_config             # preview private overlay changes, confirm, pull + provision
refresh_init_files              # pull; provision if needed; reload this shell
refresh_init_files -f           # pull + always provision + reload
refresh_init_files -q           # daily: offer pull if main / private config moved; repair deploy drift
refresh_init_files --no-dev     # pull, then provision --no-dev (persist non-dev mode)
refresh_init_files --dev        # pull, then full provision (clear non-dev mode)
refresh_init_files --github-https  # pull, remember HTTPS GitHub for this host
refresh_init_files --github-ssh    # pull, remember SSH (insteadOf) for this host
refresh_init_files --no-iterm      # skip curated iTerm2 prefs merge (macOS default: apply when provisioning)
```

What `refresh_init_files` does (default):

1. Clones `init_files_repo` into `init_files_dir` if the clone is missing.
2. Otherwise `git fetch origin main`, then ff-only merge (falls back to `reset --hard origin/main`).
3. Ensures `~/.bashrc` is still a symlink to `$init_files_dir/bashrc` (migrates leftover copies from the old copy-based install).
4. Updates the daily-check stamp under `~/.local/state/init-files/`.
5. Prints `updated … <old> → <new>` (short SHAs) when the clone moved, or `already current` with the HEAD short SHA.
6. Runs `./provision_init_files` unless this host’s `last-provisioned.<hostname>` already matches HEAD and deploy has not drifted (`-f` / `--dev` / `--no-dev` / `--github-*` / `--iterm` / `--no-iterm` always provision). On success, records that HEAD in the stamp.
7. On macOS when provisioning (not `-q`): runs `refresh_iterm_settings` by default (`--no-iterm` to skip).
8. Reloads `~/.bashrc` in the current interactive shell when HEAD or the sourced revision changed.
9. Applies remembered GitHub transport (clears or sets `insteadOf`) before fetch.

On **modern macOS**, interactive `./provision_init_files` (including when started from refresh) may ask:

1. Install Homebrew? (only if `brew` is missing)
2. Install N required Homebrew packages? `[Y/n]` — formulae and casks installed separately, one package at a time; rediscovers before optional
3. Install N optional Homebrew packages? `[Y/n]` — same; a single failure does not abort the rest. (Meslo Nerd Font is **not** a brew cask here — see below.)
4. Missing Meslo for this user? Offer `iterm2/install_meslo_nerd_font` (Meslo.zip → ~/Library/Fonts, no sudo)

If this account is **not** a macOS admin (common on MDM-managed Macs), provision **auto-detects** that and does **not** run brew installs or print `install: brew …` lines. It emits **one** forwardable admin handoff block (host + user identity, Homebrew installer if needed, exact `brew install …` lines). Send that block to IT / an admin; after they finish on **this** Mac, re-run `./provision_init_files` as yourself. Admin accounts only see the interactive brew prompts / direct install hints. Meslo fonts and nvm Node still install without an admin (user-local).

Skipped under `-q` / `--force` / non-TTY / older macOS / Linux for brew offers (non-admin copy-paste still prints on a TTY when brew packages are missing). Default `refresh_init_files` / `refresh_iterm_settings` / `iterm2/install` offer `install_meslo_nerd_font` when the curated profile font is missing.

### Automatic daily checks

Interactive shells, about once per day (`init_files_max_age_seconds` / `tool_version_max_age_seconds`, default 86400):

| Check | Behavior |
| --- | --- |
| Tool versions | Reprint cached diagnostic every shell (with color); rebuild at most once/day, or sooner when the background latest-* cache updates. No `[N]+ Done` job noise. Skipped on `--no-dev` hosts. |
| init-files `main` | `git ls-remote` vs local HEAD; if behind, prompt `Update now? [Y/n]` (TTY) or print `Run: refresh_init_files`. |
| Private config overlay | Same for `~/.local/share/config` `origin/main` (plus remembered-URL drift); if behind, use `refresh_init_config` to preview changes, confirm, pull, and provision. |
| Local deploy drift | Compare this host’s deployables to the clone: `~/.bashrc` / `~/.vimrc` symlinks, retired `~/.gvimrc`, login-profile bashrc hook, broken `tools.<hostname>` paths, and (macOS) curated iTerm prefs vs `iterm2/com.googlecode.iterm2.plist`. If anything differs, prompt `Repair now with …? [Y/n]` (TTY) or print `Run: …`. Narrow fixes use `refresh_vimrc` / `refresh_iterm_settings`; otherwise `refresh_init_files`. Never auto-applies under `-q`. **The once/day throttle is bypassed** (this check runs immediately, even mid-day) whenever the clone's checked-out HEAD has moved since the stamp was last written — e.g. a commit landed directly in this clone (it doubles as the live deploy source) — so a same-day local change to iTerm/vim/tools-affecting files is not silently deferred to tomorrow's stamp. |
| Remote check failure | Print the full (credential-redacted) origin URL and diagnose likely network, SSH, or HTTPS auth failure before offering `Retry … remote check now? [Y/n]`. For HTTPS auth errors, probe the active `gh` token: expired/revoked tokens get a direct `gh auth refresh -h github.com -u <account>` command; valid tokens are reported as a remote-access/identity issue instead of prompting reauth; rate limits are identified separately. Still runs private-config and deploy-drift checks when the init-files probe fails. On HTTPS auth failures, if a different `gh auth login` account previously succeeded for the remote, offer `gh auth switch --hostname github.com --user <that account>` before retrying — see below. |

#### Multiple `gh auth login` accounts

If you're logged into more than one GitHub account with `gh` (`gh auth status` lists several), only one is "active" per host and used for all HTTPS git operations (via the `gh auth git-credential` helper). A remote check can fail with "could not reach … origin/main (offline, auth, or network)" simply because the *wrong* account is active for that particular repo (e.g. a personal account active while the private config overlay needs a work/org account).

To fix this without ever touching tokens directly:

- Whenever a remote check or fetch **succeeds** over HTTPS, the currently-active `gh` account is recorded per remote label at `~/.local/state/init-files/gh-account.<label>.<hostname>` (`init-files` or `private-config`).
- On a later **auth failure**, if the recorded account differs from the currently-active one and is still logged in (`gh auth status`), you're offered `Switch gh to '<account>' for this host? [Y/n]` — accepting runs `gh auth switch --hostname github.com --user <account>` (switches the whole host's active gh identity, same one-active-account model `_init_files_ensure_github_https_creds` already relies on) and then retries.
- Non-interactively (no TTY), the exact command is printed instead of run automatically.

**Rejected gh token on a public remote.** `gh auth token` keeps printing a stored token after `gh auth status` has marked it invalid, and sending it makes GitHub answer 401 even for a public repo. When a gh-token **read** (`fetch`, `ls-remote`, `clone`, `pull`) fails with 401/403 or git's follow-on messages (`terminal prompts disabled`, `could not read Username`, `unable to get password`), the same command is retried once with no credentials (no Authorization header, `http.extraHeader` reset, askpass programs disabled; not when the URL itself carries credentials, `https://user:token@…`, since that is not anonymous). A push or any other write is never retried that way, and the diagnostic probe `_init_files_gh_auth_recover` runs sets `INIT_FILES_GIT_NO_ANON=1` so it sees the authentication failure itself. If the retry works, `refresh_init_files` and the daily check carry on, the active gh account is **not** recorded as the one that reached the remote (each call reports `anon` / `auth` through its own `INIT_FILES_GIT_RESULT_FILE`, so command substitutions and concurrent refreshes cannot change another call's answer), and one warning says the token did not work (expired, revoked, not authorised for the org, or an exported `GH_TOKEN` / `GITHUB_TOKEN` to unset) and that private remotes such as the config overlay need a working login. Callers often discard stderr of a call that succeeded, so the warning goes to the terminal when there is one and counts toward the six-hour interval (`gh-token-unusable-warned.<host>` under the state dir) only when it got there; with no terminal it goes to stderr and is repeated next time. `gh-anon-fallback.<host>` (written on an anonymous success, removed by an authenticated one) lets `init_files_doctor` report `gh token: the last GitHub HTTPS fetch needed the anonymous fallback`, so the headless case is visible there. Git shows no progress meter for a gh-token fetch, since its stderr is buffered. Other failures (network, DNS) are not retried. Test: `tests/git-https-public-fallback.test`.

This targets "right repo, wrong active gh identity" — it does not attempt every logged-in account blindly, and it never generates, stores, or exports a token (`GH_TOKEN`/`GITHUB_TOKEN`); `gh auth switch` only changes which already-authenticated identity is active.

#### `copilot` shortcut for multi-account hosts

The `copilot` bash function is a thin wrapper around `gh copilot` (the installed Copilot CLI). On a host where `gh` knows about more than one github.com account — including one `gh auth status` flags as invalid — running `copilot` from an interactive shell lists every known account (flagging `(active)` / `(gh flags this account)`) and asks which one this session should use, separately from the `gh auth switch` flow above. Picking a non-active, valid account scopes just that one `copilot` invocation via `GH_TOKEN="$(gh auth token --user <account>)"`; it never runs `gh auth switch` and never changes the host's active gh identity.

`gh auth status`'s "invalid" verdict conflates a genuinely revoked/expired token with one that is merely rate-limited (both print the same "Failed to log in ... invalid keyring token" text). Picking a flagged account first probes its real token directly against `/rate_limit` (free — this endpoint never itself costs API quota): if the token actually works, it's used as-is with a note that gh's warning was a false alarm; if it's rate-limited, you're told so (with the reset time) and the active account is used instead — no reauth offered, since nothing is broken; only a genuine `401` gets the `gh auth refresh -h github.com -u <account>` offer. Non-interactive shells, and hosts with 0–1 known accounts, skip the prompt and use the active account as-is.

### Network deadlines (a dead network never hangs the shell)

The automatic and refresh paths talk to GitHub: the daily update check, `refresh_init_files`, `refresh_init_config`, `refresh_vimrc`, `refresh_iterm_settings`. On a dead or stuck network (hotel Wi-Fi) a plain `git fetch` would sit there, so each of those git operations runs under a time limit (`_init_files_net_deadline`; macOS ships no `timeout`, so it is a small polling watchdog):

| Operation | Limit | Override |
| --- | --- | --- |
| reachability check (`ls-remote`, the daily check and the failure diagnosis) | 20 s | `INIT_FILES_NET_TIMEOUT_CHECK` |
| fetch (`refresh_*`) | 60 s | `INIT_FILES_NET_TIMEOUT_FETCH` |
| clone (first install) | 120 s | `INIT_FILES_NET_TIMEOUT_CLONE` |

- **Progress bar.** After a 2 s grace (quick operations never flicker) a one-line bar shows what is being waited for and for how long, `  fetching init-files  ████░░░░░░░░░░░░░░░░  9s / 60s`, and clears itself when the operation ends. It draws only on a terminal (stderr, or `/dev/tty` in an interactive shell); `INIT_FILES_NET_PROGRESS=0` hides it.
- **Outage message.** On expiry it says `<operation>: no answer after Ns: network outage?` and, on macOS, points at `network_restart`. The operation's exit status is 124.
- **Outage memory.** A timeout is remembered for 60 s (`INIT_FILES_NET_OUTAGE_MEMORY`, per host, `~/.local/state/init-files/net-outage.<host>`): the next operations, and any new terminal tab, are skipped at once instead of each waiting out its own limit, and the credential-recovery offers that would only hit the network again are not made. A success clears it.
- **Not covered, on purpose.** The git commands you type yourself are not wrapped (a large clone can legitimately take minutes). `curl` calls already carry `--max-time`; `apt` / `dnf` probes already use `timeout 5`.

Tests: `tests/net-deadline.test`.

### Overrides (optional)

| Variable | Default / role |
| --- | --- |
| `init_files_repo` | Override clone URL (default points at this repo’s GitHub remote) |
| `init_files_dir` | `~/.local/share/init-files` |
| `init_files_max_age_seconds` | `86400` (1 day) |
| `init_files_no_dev_flag` | `~/.config/init-files/no-dev.<hostname>` (presence = this host is non-dev) |
| `init_files_github_https_flag` | `~/.config/init-files/github-https.<hostname>` (presence = GitHub HTTPS on this host) |
| `init_files_github_ssh_flag` | `~/.config/init-files/github-ssh.<hostname>` (presence = force SSH despite gh auth) |
| `INIT_FILES_DEFAULT_USERS` | Space-separated quiet-prompt allowlist. **Default:** from `~/.local/share/config/init-files/default-users.env` when config clone present (a public-only host reads `~/.config/init-files/default-users.env` instead); otherwise unset (no alt-user badge). |
| Private `bashrc.local` | Optional personal aliases/helpers from `~/.local/share/config/init-files/bashrc.local` (sourced after public aliases). |
| `INIT_FILES_DEFAULT_USER` | Legacy singular: **merged** into the allowlist (does not replace). Prefer `INIT_FILES_DEFAULT_USERS` for a full override. |
| `INIT_FILES_ALT_USER` | Set by bashrc when `$USER` is not allowlisted (starship reads this; do not set by hand) |
| `INIT_FILES_SKIP_TOOL_CHECK=1` | Emergency: skip `check_tool_versions` on interactive load (e.g. hung package-manager probe) |
| `INIT_FILES_SKIP_DAILY_REFRESH=1` | Emergency: skip daily `refresh_init_files -q` on interactive load |
| `INIT_FILES_SKIP_ORPHAN_CLEANUP_OFFER=1` | Emergency: skip weekly leftover prefs/pipx cleanup offer |
| `INIT_FILES_SKIP_FANCY_PROMPT_OFFER=1` | Emergency: skip weekly `prompt_fancy` offer when starship is present but fancy is off |

---

## When to re-run `provision_init_files` vs `refresh_init_files`

**`refresh_init_files` provisions after pull when needed** (new HEAD for this host, deploy drift, or `-f` / mode / transport / iterm flags). Use bare `./provision_init_files` when you only need to rewrite tool paths / ssh / vim without a git pull (e.g. right after a Homebrew move on an already-current clone).

| Situation | Command |
| --- | --- |
| First setup on a host | clone + `provision_init_files` (+ optional `--no-dev` / `--github-https`) + `source ~/.bashrc` |
| Minimal host (no git/python/make/…) | `provision_init_files --no-dev` or `refresh_init_files --no-dev` |
| Switch full install → non-dev | `refresh_init_files --no-dev` (persists) |
| Switch non-dev → full install | `refresh_init_files --dev` or `provision_init_files --dev` |
| No GitHub credentials on this host (server / service account) | `bootstrap_host --public-only --no-dev` (first time) or `provision_init_files --public-only` |
| Add GitHub credentials to a public-only host | log in first (`gh auth login`, or an SSH key + `cache_ssh`), then `provision_init_files --github-https` (or `--github-ssh`) |
| Prefer GitHub HTTPS on this host | `provision_init_files --github-https` or `refresh_init_files --github-https` |
| Prefer GitHub SSH on this host | `provision_init_files --github-ssh` or `refresh_init_files --github-ssh` |
| New commits on `main` (bashrc / docs / rules) | `refresh_init_files` (provisions + reloads current shell) |
| Moved / upgraded tools (new git, gpg, python, brew Cellar bump, …) | `provision_init_files` or `refresh_init_files` |
| OS upgrade that changes the macOS tier (e.g. into Darwin 25+) | `provision_init_files` or `refresh_init_files`, then validate hints |
| `~/.bashrc` accidentally replaced by a regular file | `provision_init_files` or `refresh_init_files` (both repair the symlink) |
| Merge curated iTerm2 prefs (macOS) | default `refresh_init_files` / `provision_init_files`; skip with `--no-iterm`; or `refresh_iterm_settings` |

Sanity checks: `init_files_doctor` and `check_tool_versions` warn when recorded `init_tool_*` paths are missing.

---

## Process: migrate an existing host (old copy → symlink)

Hosts that still have a **regular-file** `~/.bashrc` (pre-symlink install) should:

1. Ensure GitHub `main` has the symlink-era `provision_init_files` / `bashrc` (push from the authoring machine first).
2. Update the clone: `git -C ~/.local/share/init-files fetch origin main && git -C ~/.local/share/init-files reset --hard origin/main` (or clone if missing).
3. Run `~/.local/share/init-files/provision_init_files` then `source ~/.bashrc`.
4. Confirm `ls -l ~/.bashrc` shows a symlink into the clone.

Agents: follow the fuller checklist in [AGENTS.md](AGENTS.md) (“Migrate an existing host”).

---

## 64-bit chroot on a 32-bit host (`arm64_chroot`)

Some Raspberry Pi hosts run a **64-bit kernel with a 32-bit (armhf) userland** and keep a debootstrap'd arm64 root (default `/opt/arm64`, with the account's home bind-mounted into it via `/etc/fstab`). `arm64_chroot` enters it as the calling user — it needs `sudo` (you are prompted) and is Linux-only.

| Command | What it does |
| --- | --- |
| `arm64_shell` | Interactive **login** shell in the chroot, so `~/.profile` → `~/.bashrc` → init-files load. |
| `arm64_claude [args]` | 64-bit Claude Code, with the 32-bit root visible **read-only** at `/host` and a system prompt that explains the layout so it can diagnose the 32-bit side. |
| `arm64_chroot [--no-host-view] [--hostname NAME] [--root DIR] run CMD…` | One-off command, no shell startup files. `-n/--print` shows the sudo command line without running it. |

How it works: a private mount + UTS namespace (`unshare`) mounts `/proc`, `/sys`, `/dev` (with devpts), the host DNS config and `/host` (the host root plus its `/var`, `/boot`, `/etc` and `/usr` mounts of any filesystem type, e.g. a tmpfs `/var/log`, all read-only), then `chroot`s and drops to your uid/gid. Everything unmounts when the last process exits and `/etc/fstab` is untouched. The chroot gets its own hostname (`<host>-arm64`), so init-files' per-host state (`tools.<host>`, `no-dev.<host>`, …) stays separate from the 32-bit side and the prompt shows the mode. `INIT_FILES_CHROOT=arm64` is set inside; the commands refuse to nest. Only non-secret environment (locale, terminal, ssh-session hints, an agent socket under `$HOME`) is forwarded.

First use: run `arm64_shell`, then `./provision_init_files --github-https --no-dev` **inside** it once, so the arm64 side gets its own tool file. Install missing tools from inside the chroot (`sudo apt install …`). Claude Code must be installed in the chroot (`~/.local/bin/claude`).

Shared state: the chroot shares `$HOME` with the host, so `~/.local/{bin,opt}` and `~/.config/init-files` are the same on both sides. `uname -m` is `aarch64` on both, so local release installs (`rg`, `fzf`, `bat`, `lsd`, `coderabbit`) fetch the same arm64 binaries either way; dynamically linked ones (Claude Code, `coderabbit`) only run from inside the chroot. The chroot never claims the host's MAC in the `host-mac` registry, and each side keeps the other's per-host state (`<host>` and `<host>-arm64`) out of orphan cleanup. `arm64_chroot` records every chroot hostname it uses (including `--hostname` overrides) in `~/.config/init-files/chroot-hosts`; both sides' orphan cleanup treat those names as live, whether they are registered, retired or never registered.

## SSH control masters (`ssh_master`)

A **control master** (OpenSSH `ControlMaster`; the socket it listens on is the `ControlPath`) is one persistent, authenticated connection that later `ssh`, `scp`, `rsync` or `git` runs to the same host ride, with no new handshake and no new password, passphrase or 2FA prompt. `ssh_master` opens, inspects, uses and closes them for **any** host; a bashrc wrapper of the same name calls the script in the clone.

```bash
ssh_master start myserver          # authenticates once (prompts on the terminal); stays up 4h after its last client
ssh_master run myserver uname -a   # one command over it; no COMMAND = an interactive shell (--tty forces a tty)
ssh_master connect myserver        # an interactive shell on the live master (fails closed like run)
ssh -S "$(ssh_master socket myserver)" myserver   # or point any ssh-family tool at the socket
ssh_master status myserver         # exit 0 up, 1 down
ssh_master list                    # every master this tool started on this machine
ssh_master stop myserver           # or: ssh_master stop --all
```

`HOST` is anything `ssh` accepts: a name from your ssh config (its `User`, `Port` and `IdentityFile` then apply), a DNS name, an IPv4, or `USER@HOST`. `-p PORT`, `-i KEY` / `--like HOST` (the key your ssh config gives that host), `-t TIME` (persist window, `90m` / `8h` / `2d`) and `-S PATH` override the defaults; `-n` prints the `ssh` command instead of running it. `--batch` makes the start key-only and non-prompting, which is what an agent with no terminal needs: the key must be usable without a prompt, that is loaded in `ssh-agent`. With `-i` or `--like` that is checked first and the exact `ssh-add` command is given if it is not; with neither, ssh picks the key itself and a missing one shows up as ssh's own BatchMode error.

Sockets default to `~/.ssh/cm-<machine>@<HOST>.sock` (the `@` between the two cannot occur in a machine name, so machine `mac` with host `mini-server` and machine `mac-mini` with host `server` never share a path; an `@` in `USER@HOST` becomes `+`, the name is lower-cased so case-insensitive filesystems cannot fold two spellings together silently, and the fixed `.sock` suffix keeps a host named `alpha.target` or `alpha.lock` off another socket's record and lock; a name too long for a Unix socket path falls back to a checksum), scoped per machine because a control socket only works where it was made and homes may be NFS-shared. Next to each socket a `.target` record names the destination it serves. A mux client ignores the destination it is given and rides whatever master owns the socket, so `run`, `status` and `stop` check the record first: a socket that serves another host, or another explicit `--port`, is refused instead of acting on the wrong machine, and a `start` for a different destination on a socket that is already up is refused the same way. The port recorded at start is the one ssh will use (your ssh config's when you gave none), so a later explicit `--port` that differs is refused, and one you leave out is taken from the record. A start that cannot write its record closes the master again rather than leave one nobody can address. `list` and `stop --all` read an append-only per-machine registry (`~/.config/init-files/ssh-master.<machine>`) of the sockets this tool started, so a master on a `--socket` outside `~/.ssh` is found, and another machine's sockets on a shared home are not touched. A socket is only used in a directory you own that nobody else can write to, and only when its path is not a symlink (a `0600` socket does not stop a planted symlink in a shared directory from redirecting a client that runs as you), so a `--socket` in a shared directory such as `/tmp` is refused before anything is probed. The socket is mode `0600`; anyone who can use it is logged in as you on that host, so `stop` it when done.

**Leftover sockets.** A master that died (a reboot, a dropped link, `ssh -O exit` from elsewhere) leaves its record and sometimes its socket file behind. Every command that names a host (`start`, `stop`, `status`, `run`, `connect`) first probes the other recorded masters, which is a local mux check and costs nothing, and removes each one found down, with a line on stderr (`cleaned up the leftover socket for …`). It never touches the host the command is about (that one keeps its own handling: `status` says down, `stop` clears it), a master whose start is under way (its lock is held), a socket in an untrusted directory, or anything under `start --print`. A refused `--socket` is refused before anything is cleaned. `list` also removes the leftovers it finds down (it says so per line); `list --no-clean` only reports them and changes nothing. Only sockets this machine named (`cm-<scope key>@HOST`) are removed: a custom `--socket` path may be another machine's live socket on a shared home, so it is reported as kept. The probe is made outside the start lock (a healthy master never contends with a start) and again under it before anything is deleted, and has a deadline (`SSH_MASTER_PROBE_TIMEOUT`, 5 seconds) so a master that accepts the connection but never answers cannot hold up every command; a probe that times out leaves the master alone. The probe ignores your ssh configuration (`-F /dev/null`) and counts a master as down only when nothing listens on its socket, so a config error or any other failure leaves the record and socket in place (`list` shows those as `down … (kept: …)`), as does a socket that cannot be removed (the record is kept with it, so a later command finds it again). `list` shows a dead master once as `down … (leftover removed)` and removes it, so the next `list` no longer shows it.

**Cached passphrases (`cssh_master`).** `ssh_master` never prompts for a cached key by itself: with the key in `ssh-agent` ssh uses it, and `--batch` fails fast when it is missing. `cssh_master` is to `ssh_master` what `cssh` is to `ssh`: for `start` it first runs `cache_ssh` for the destination's key (the `IdentityFile` of that host, or `-i KEY`, or `--like HOST`'s), so the passphrase is asked once and the agent holds it; every other action, `--print` and `--help` go straight to `ssh_master`. Scripts keep calling `ssh_master`. Completion is the same for both names.

**Tab completion** works like `chrome` / `edge`: the actions first (`start stop status list run connect socket`), then the destination: for every action but `start` the hosts with a recorded master come first (a record stays until `stop` or until a command finds the master down and cleans it up, see above; completion itself does not probe), then your `~/.ssh/config` (and `config.d`, and every file they `Include`, cycles ended) `Host` names and cleartext `known_hosts` names (wildcard patterns and an `@cert-authority` / `@revoked` marker skipped); `bob@al<TAB>` completes to `bob@alpha`, never to a destination that already has a user; `-` completes the options, and `-S` / `-i` complete files. `connect HOST` is `run HOST` with no command under a name that is easy to find: it takes no command (use `run`) and, like `run`, exits 3 when the master is down.

`run` **fails closed**: with the master down it exits 3 and says so, and it never opens a direct connection instead (it rides the socket with `ControlMaster=no`, `ProxyCommand=false` and no authentication methods, so a vanished master cannot turn into a fresh login). The phone tools below are the same mechanism with a Termux-specific front end: `lib/ssh_master` holds what they share (validators, socket probe, the master command line, the locked start, the fail-closed attach) and `lib/phone_tunnel` only the remembered-phone state. Tests: `tests/ssh-master.test`.

## Browser profiles (`chrome`, `edge`, `browser_profile`)

macOS only. Chrome and Edge keep one profile per account (`Default`, `Profile 1`, …, each a folder under `~/Library/Application Support/Google/Chrome/` or `~/Library/Application Support/Microsoft Edge/`), and the list that maps a folder to its name and signed-in account is the `Local State` file in that parent folder. `browser_profile` reads it, so you ask for a profile by the **account email**, the part you remember, and never by `Profile 3`:

```bash
chrome me@example.com https://github.com    # Chrome, on the profile signed in as that account
edge me@brk.example --incognito             # Edge; everything after the profile goes to the browser
chrome me@ex                                # a start (or any part) of the email is enough when unambiguous
chrome list                                 # account, name and full folder path of every Chrome profile
edge new me@brk.example --name "me @ BRK"   # create a profile for an account (see below)
chrome rename me@example.com "me @ home"    # rename a profile
chrome delete me@example.com                # remove a profile; its folder goes to the Trash
edge add-search --all --opensearch http://127.0.0.1:8000/opensearch.xml --keyword b   # a search engine in every profile
```

`chrome` and `edge` are bashrc wrappers that preset the browser of `browser_profile [--chrome|--edge] …` (the script in the clone). A profile is matched by the exact account, then the exact folder, then the exact name, and only then the fuzzier ways (the start of an account, any part of one, any part of a name), so a profile named `Work` is never shadowed by another one signed in as `work@example.com`; a full folder path (as `list` prints it) always means exactly that folder, never an account that happens to spell it; a match of more than one profile exits 2 and lists them so you can name one by directory. Off macOS the `chrome` / `edge` functions step aside and run whatever `chrome` / `edge` the PATH provides (the Linux `chrome` alias still launches its binary), and `browser_profile` itself fails closed.

**Tab completion** covers all of it. The first word completes the actions only (`list new rename open delete add-search recover help`); after `open`, `rename` or `delete` it completes the profiles by account email (a profile with no account by its name, then its directory), `new` offers the accounts already signed in to the *other* browser, and `rename` offers an email as the new name. The bare `chrome EMAIL` form works but does not complete; type `chrome open <TAB>` for the emails. Readline cuts words at `@`, so the completer splits the line up to the cursor itself (`COMP_LINE`) instead of trusting `COMP_WORDS`, and trims each candidate to what readline replaces (after the last `@`). It reads the profile list on every Tab, so a profile you just created is there at once. Every candidate is checked against the resolver first: a word that would select a different profile (two profiles signed in as one account, say) is replaced by that profile's full folder path.

**`new ACCOUNT`** is the part a script cannot finish for you: neither browser has a command-line or API way to sign an account in, because that needs your password and MFA in the browser. So `new` names the profile's folder after the account (`~/Library/Application Support/<Browser>/me@example.com`: lower-cased, anything outside `a-z 0-9 @ . _ + -` becomes `_`, a taken name gets `-2`, `-3`, … — so no email can make the folder escape the data directory), prints its full path, opens it on the browser's sign-in page with the email prefilled (Google `ServiceLogin?Email=`, Microsoft `login_hint=`), waits for you to finish and accept the browser's sign-in prompt (`--wait`, default 10 minutes; exit 4 if it never appears), checks the account that signed in is the one you asked for, then names the profile (default: the email; `--name` to choose). Naming edits the browser's profile list. A running browser keeps that list in memory and rewrites it when it exits, so an edit made underneath it is lost; the **whole browser therefore has to close, every window of every profile, not only the one you are changing**, and the tool **asks before quitting it** (`--yes` skips the question; a non-interactive run without `--yes` refuses), makes the edit (`Local State` and the profile's `Preferences`, keeping `Local State.init-files.bak`, the state just before the latest edit), and reopens the browser on that profile. Windows come back only if the browser is set to "continue where you left off". `--no-signin` only creates and opens the profile.

Quitting is AppleScript first (macOS can refuse it under Automation, and the browser can hold it behind a "close all windows?" prompt), then `SIGTERM` on the browser's main process, which Chromium handles as a clean shutdown (while another instance of the same app runs on a different `--user-data-dir`, AppleScript is skipped, since it would quit both, and only this data directory's main process is signalled). "Running" means that main process (`Contents/MacOS/…`): Edge and Chrome leave background processes of the same name under `Contents/Frameworks/` after the app quits, so a plain name match would call a closed browser running. The AppleScript call is bounded (`with timeout`), so a "close all windows?" dialog cannot hold the SIGTERM fallback, and only this user's browser counts, and the instance is told by the process's real argument vector (read from the kernel, not `ps` text, so a directory with spaces such as `<root> Proxy` is never mistaken for the root): a browser with another `--user-data-dir` counts as this one only when that directory resolves (symlinks, `/.`, trailing slash) to this browser's data directory, and a process whose arguments cannot be read, or whose `--user-data-dir` is relative (its working directory is unknown), stops the change before anything is quit, signalled or edited (a `pgrep` that itself fails stops it too: that is not "no browser running"); directories are compared by filesystem identity, so another letter case on a case-insensitive volume is the same directory (another logged-in user's process is neither counted nor signalled). If the browser still will not close, nothing is changed: the tool opens the browser's own profile settings (`edge://settings/profiles` / `chrome://settings/manageProfile`) on that profile, prints what to click and the exact retry command, and exits 6 (everything done except the name). That guided route is for a browser that will not close, or an answer of *no* at the prompt; with nobody to ask (no terminal and no `--yes`) the tool stops, launches nothing and changes nothing. If the browser ends up signed in as a different account than you asked for, `new` stops before naming it (exit 5) and prints the delete command. The backups are mode 600.

**One run at a time.** `open` takes the same lock (and first finishes an interrupted `delete`: the Trash move is noted before it happens, and a later run puts the folder back, or stops and says where it is, before a browser can recreate an empty profile; it also stops, keeping the note, when `Local State` is missing or cannot be read, when the folder exists again next to the Trash copy, or when neither copy exists any more, and a delete that cannot write the note moves nothing; the move out of and back into the profile folder is an atomic rename that refuses an existing destination, and when the Trash copy exists after an unclear move the note is kept and the browser left closed): while another run holds it, `open` reports the holder and exits, so retry afterwards (relaunching the browser while a change has it closed would let it overwrite the change), and a browser started by something else (the Dock, a link) between the quit and the edit is noticed: the tool looks once more right before editing and, if the browser is back, changes nothing (only a start after that last look can still win; no tool can lock out launches it does not make), and `new` reserves its folder while holding the lock, so a slow browser start cannot make a second run choose the same name, and `new`, `rename` and `delete` read the profile list, shut the browser down, change it and write it back, so two at once would each write from a stale read and the second would undo the first. Each holds a per-browser lock (`~/.local/state/init-files/browser-profile.<browser>.lock`, always under `$HOME` like the browser data, never `XDG_STATE_HOME`; a lock left by a killed run is reclaimed under a second guard directory that re-reads the holder, one still being taken counts as busy, and a run only releases a lock that is still its own; the lock records `host pid` where host is the machine's ComputerName (short hostname off macOS), read once per run, and one written by another host, which a local pid check cannot judge on a shared home, is reported with how to clear it, never reclaimed) for the whole change, and a second run says who holds it and stops. The retry commands the tool prints name the profile by its full folder path and are shell-quoted (`rename '/Users/me/Library/Application Support/Microsoft Edge/Profile 3' 'my name'`), so they paste, run and cannot select another profile. A rename reads and checks both `Local State` and the profile's `Preferences` before writing either, and undoes the first write if the second fails, staging the saved bytes in a temporary file before the first write so that undoing is one atomic replace (if even that fails, the browser stays closed and the message names `Local State.init-files.bak`); a Preferences file that is not a JSON object (`null`, a list) is refused before anything is written. an explicit folder path picks the exact-case folder first (a differently cased spelling only when it matches one folder); a delete whose folder cannot be put back from the Trash leaves the browser closed and says where the folder is; `delete` re-checks that it is not the last profile once the browser is closed, counting only profiles whose folder exists (so a cached entry without a folder neither allows the delete nor becomes `last_used`), and moves the folder to a Trash entry that is always new (a same-named one is never nested into). `--wait` and the quit timeout take plain decimal numbers (`08` is eight; the digits are checked as text before any arithmetic, so a number past 64 bits is refused or capped, never wrapped). `new` re-reads the signed-in account after the browser has closed and names nothing if it changed meanwhile; a profile whose name starts with `-` is offered by its folder name (or, when that does not select it, its full folder path) so it is never read as an option; a failed launch releases the folder `new` reserved; a single-dash `-user-data-dir=` is read like the double-dash form and nothing after a bare `--` is; the Local State backup is built in a private temporary file and swapped in whole; without an exclusive rename on the system the Trash move refuses and changes nothing.

**`delete PROFILE`** removes the profile from the browser's list and moves its folder to `~/.Trash/<Browser> <dir> <timestamp>`, so the cookies and local data are recoverable until you empty the Trash (the folder moves first, so a filesystem failure changes nothing, and it is put back if the list edit then fails; the list edit is undone by restoring `Local State.init-files.bak` with the browser closed, which is the file as it was just before the latest edit, so do it before the next change; the account's synced data lives in the cloud and is untouched). It asks first (default no; `--yes` skips), closes the whole browser like `rename` (every window, every profile), never touches `Default` (the browser's fallback profile) or the last remaining profile, and reopens the browser on its last-used profile.

**Interrupted deletes, and what is checked again.** After the browser has closed, `delete` reads the profile's account from the list once more and refuses (nothing moved) when it is no longer the one you confirmed, because a browser can save another account, or a signed-out state, as it quits; the editor repeats the check before it saves. If the editor fails after the Trash move, the saved `Local State` decides what happens next: a list that no longer names the profile means the edit was committed (the editor can be killed right after it replaces the file), so the delete stands and nothing is put back; a list that still names it gets the folder back; a list that cannot be read keeps the recovery note, leaves the folder in the Trash and the browser closed (exit with a message), and the next run settles it. The replacement `Local State` is flushed to disk before it replaces the old file and its directory afterwards (`F_FULLFSYNC` on macOS), and the recovery note is removed only after the profile folder's and the Trash's directories are flushed; if they cannot be, the note stays and the next run clears it. A run recovers only its own browser's note (the lock is per browser): `list` and `help` take no lock, and a run for one browser sees the other's note only by name, so they print a warning naming it and `browser_profile --<browser> recover`, which takes the lock (finishing or undoing the interrupted delete first, as every lock-taking action does) and reports.

**`add-search (PROFILE | --all)`** adds (or updates) a search engine in a profile's `Web Data` (the `keywords` table), so it appears in the address bar as `KEYWORD<space>` (`--keyword`, default the lower-cased first word of the name). Give `--name` and `--url` (with `{searchTerms}`, plus an optional `--suggest-url`), or `--opensearch URL` to read the name and URLs from an OpenSearch description (what a self-hosted search page such as a local Bunnify server publishes at `/opensearch.xml`). `--all` covers every profile of the browser that has a `Web Data` file. It closes the whole browser like `rename` (asks first, `--yes` skips), keeps `Web Data.init-files.bak` per profile, and reopens it. Re-running is a no-op when the row is current, and a keyword that belongs to a built-in or policy engine is left alone (exit 1). The row has no integrity hash when written; the browser adds it on its next start and keeps the row (checked on Edge). **It does not make the engine the default.** That choice is guarded by a MAC in `Secure Preferences` (plus a Keychain-encrypted copy) that the browser resets when it was edited from outside, so set the default once per profile in the browser's search settings (`edge://settings/search`), or with the browser's `DefaultSearchProvider*` policy where an MDM allows it (a hand-placed `/Library/Managed Preferences/com.microsoft.Edge.plist` is removed at the next Intune sync).

**Output** is one line per step (`▸` step, `✓` done, `!` warning, `·` note), labeled fields indented under it, and any command to copy on its own `$` line; the prompts show the default answer in bold, `[Y/n]` or `[y/N]`. Color is decoration only and appears just on a terminal: `NO_COLOR=1` turns it off, `CLICOLOR_FORCE=1` forces it on (`lib/error` carries the logic, so `ERROR:` / `WARNING:` from every script follow the same rules).

Tests: `tests/browser-profile.test` (fake `Local State` files and stubbed `open` / `osascript` / `pgrep`: nothing starts a browser).

## Network restart (`network_restart`)

macOS only. For a (hotel) Wi-Fi that is connected but dead. It runs in numbered phases, each printing the commands it runs (indented, dim) under a colored header; color appears only on a terminal (`NO_COLOR=1` off, `CLICOLOR_FORCE=1` on):

1. **Diagnose** (read-only, no sudo): the interface's address, the gateway, and Apple's captive-portal check (which also tells a DNS failure from a connection failure). If the internet answers it says so and **stops** (exit 0, nothing restarted); if a captive portal answers it tells you to sign in and stops (exit 3; `--portal` opens the page), because restarting would not help. Only a network that really has no answer goes on. `--force` restarts anyway.
2. **DNS**: `dscacheutil -flushcache`, restart `mDNSResponder`.
3. **ARP and routes**: `arp -a -d`, `route -n flush`.
4. **configd**: restart it (launchd brings it back).
5. **Wi-Fi**: power-cycle (`networksetup -setairportpower`), renew the lease (`ipconfig set DEV DHCP`).
6. **Verify**: wait for an address and probe again.

```bash
network_restart              # diagnose; restart only if the network is stuck (sudo asked once, after the diagnosis)
network_restart --print      # show every phase's commands, run nothing (skips the diagnosis)
network_restart --force      # restart even when the diagnosis finds nothing wrong
network_restart --no-wifi    # skip the Wi-Fi power cycle and DHCP renewal (wired / tethered)
network_restart --portal     # open the sign-in page when a captive portal answers
```

Exit 0: the internet answers (or already did); 3: a captive portal is in the way (sign in); 4: restarted, but no address or no answer within `--wait` seconds (default 20). The Wi-Fi interface is found with `networksetup` (`--device DEV` overrides; a device that is not Wi-Fi is refused before anything is reset). It never touches DNS servers, proxies or saved networks. **Validation:** run for real only on Darwin 27 (macOS 26+). On older macOS (Darwin 21–24) the commands it uses (`dscacheutil`, `killall`, `arp`, `route`, `networksetup -setairportpower`, `ipconfig set`) exist, but recovery of a stuck network has not been confirmed there; try `network_restart --print` first. If a run is interrupted between Wi-Fi off and on, an exit trap turns Wi-Fi back on. Tab completion covers the options and, after `--device`, the Wi-Fi interfaces. Tests: `tests/network-restart.test` (stubbed `sudo` / `networksetup` / `curl` / `route` / `ping`).

## Termux (Android phone)

init-files runs in [Termux](https://termux.dev) (`OSTYPE=linux-android`) with a few specializations, gated on `_init_is_termux` (bashrc) / `is_termux` (`provision_init_files`):

| Difference | What init-files does |
| --- | --- |
| No root, no usable `sudo` | Hints and upgrades use `pkg` (apt-based, runs as the app user); no "ask an admin" handoff. |
| Bionic libc | glibc GitHub-release binaries and nvm/fnm Node do not run: provision skips the local release installs and offers `pkg install` instead; Node is `pkg install nodejs`. |
| Hostname is always `localhost` | The per-host scope key is `termux-<device model>` (from `getprop ro.product.model`). |
| `$PREFIX` instead of `/usr` | Tools resolve from `PATH`; `bash-completion` is also found under `$PREFIX/share`. |
| One font file | Termux ignores fontconfig and draws with `~/.termux/font.ttf`: `iterm2/install_meslo_nerd_font` installs the Meslo **Mono Regular** face there (a different existing font is kept once as `font.ttf.before-init-files`) and runs `termux-reload-settings`. Provision offers it, and only counts a font the helper marked (`font.ttf.init-files`), never one you chose. |
| mosh scrolling | `cmsh` adds `--no-init` (when this mosh supports it) on Termux exactly as on the Mac, so the alternate screen is not entered and a wheel/swipe at a prompt scrolls scrollback instead of sending arrow-up. Verified against Termux's mosh 1.4.0; needs `mosh-server` on the remote end. |
| Host completion | `cssh`, `cesh`, `cmsh` and `cssh_master` complete the dotted Host name (`applepie.house.hcma`) when the same `Host` line also has the short name. The dotted name resolves without a DNS search domain. |

Bootstrap by hand first: `pkg install git curl`. Then follow the normal install; `pkg install fzf bat lsd ripgrep` is what provision offers for the optional tools.

### Phone tunnel (`phone_tunnel`, `ssh_phone_via_tunnel`)

Built on the same library as [`ssh_master`](#ssh-control-masters-ssh_master). The phone's `sshd` is **public-key only** (`sshd_config.d/10-key-only.conf`: no passwords). `phone_tunnel` opens one SSH master connection with your key (`ControlMaster` + `ControlPersist`, default 8h), and `ssh_phone_via_tunnel` rides it — so you, or an agent, get shells and commands with no further authentication. Both are scripts in the clone with bashrc wrappers of the same name.

```bash
phone_tunnel --like other-host       # key = whatever your ssh config gives host "other-host"; remembered afterwards
phone_tunnel -i ~/.ssh/some_key   # or name the key directly
phone_tunnel status
phone_tunnel stop
phone_tunnel scan                 # list hosts answering SSH on the Termux port (IP, MAC, host-key fingerprint)
ssh_phone_via_tunnel              # interactive shell on the phone over the tunnel
ssh_phone_via_tunnel uname -a     # or one command (exit status passes through; -t forces a tty)
```

The key must already be in `ssh-agent` (`ssh-add KEY`): the tool never asks for a passphrase and always runs `BatchMode`, so it also works for an agent with no terminal. If it is missing you get the exact `ssh-add` command. Key paths are never hardcoded in the repo; `--like HOST` / `--identity` choose it and it is remembered. `ssh_phone_via_tunnel` **fails closed**: with the tunnel down it exits 3 and says so — it never quietly opens a fresh direct connection. Authorize the key on the phone by appending its *public* half to Termux's `~/.ssh/authorized_keys`; the private key never leaves this machine.

Discovery: the last working host is offered first; otherwise the /24 around this machine is probed for port 8022 (Termux `sshd`), each hit must send an `SSH-` banner, and its MAC is read from the ARP table (some interfaces report a placeholder MAC, so the sshd host-key fingerprint, and whether it is already in `known_hosts`, is shown too). It always asks before connecting — `--yes` only accepts an unambiguous match. The Termux user (`whoami`, e.g. `u0_a123`), host, port, key and socket are remembered per machine in `~/.config/init-files/phone-tunnel.<host>` (the control socket defaults to `~/.ssh/cm-termux-<host>`, since a socket only works on the machine that made it and homes may be NFS-shared). `<host>` is the same scope key as the prompt (macOS ComputerName, not the Bonjour name). A state file left under this machine's previous hostname or Bonjour name is renamed the next time `phone_tunnel` or `ssh_phone_via_tunnel` runs; the socket path recorded in it is kept, so a master that is already up can still be closed. A file that only matches another machine's underscored ComputerName is left alone. The socket is mode `0600`; anyone who can use it has a shell on the phone, so `phone_tunnel stop` when done. On macOS the terminal needs Local Network access for the scan. Tests: `tests/phone-tunnel.test`, `tests/termux.test`.

### Reaching your LAN machines from the phone (`cmsh`, `ssh`, `mosh`)

The phone has no access to the private overlay repo by default, so on its own `cmsh HOST` stops with `cache_ssh: no usable SSH key found` (the key list comes from overlay `config.github` and the host's own `ssh` config entry). Seed the overlay's **`.ssh/` directory only** — a non-git overlay with `.ssh/` is accepted, and nothing else from the overlay (notes, bookmarks, Claude guidelines) needs to leave the workstation:

Seeding **replaces** the phone's overlay `.ssh/` wholesale, so the phone mirrors the workstation: edits made there are discarded, and no stale file survives to shadow a transferred one (provisioning prefers `config.hosts` over the legacy `config.house`, and `authorized_keys.shared` over `authorized_keys.house`). Keep phone-only settings in `~/.ssh/config.d/*.conf` (see below), which the seed never touches.

```bash
# on the workstation, with the tunnel up (phone_tunnel). The overlay directory is
# ${INIT_FILES_PRIVATE_CONFIG_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/config} on each host (see lib/config_paths):
cfg="${INIT_FILES_PRIVATE_CONFIG_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/config}"
# The phone's directory, written out explicitly: a non-interactive remote command does not see variables the phone sets only in
# its interactive profile. This default is right unless the phone overrides INIT_FILES_PRIVATE_CONFIG_DIR / XDG_DATA_HOME.
phone_cfg='$HOME/.local/share/config'
tar -C "$cfg" -cf - .ssh | ssh_phone_via_tunnel "umask 077; rm -rf \"$phone_cfg/.ssh\" && mkdir -p \"$phone_cfg\" && tar -C \"$phone_cfg\" -xf -"
# put the shared private key where config.github / config.hosts expect it (passphrase-protected; never in a repo; if they name a path
# that does not exist on the phone, e.g. a workstation-absolute one, install the key under that path or add an IdentityFile for it in a
# phone-local 00-phone.conf, see below). It is written to
# a fresh 0600 file (`cat >` onto an existing 0644 file would keep 0644 and cache_ssh refuses that) and only moved into place if the
# destination is absent or identical: a *different* key already there is never overwritten, so back it up or pick another name.
ssh_phone_via_tunnel 'umask 077; mkdir -p ~/.ssh && t="$(mktemp ~/.ssh/.KEYFILE.XXXXXX)" && cat > "$t" && chmod 600 "$t" && { [ ! -e ~/.ssh/KEYFILE ] || cmp -s "$t" ~/.ssh/KEYFILE || { rm -f "$t"; echo "~/.ssh/KEYFILE exists and differs; back it up first" >&2; exit 1; }; } && mv -f "$t" ~/.ssh/KEYFILE' < ~/.ssh/KEYFILE
# next: review the authorized keys (paragraph below), and only then run, on the phone (normal flow; the script is not on its
# PATH, so use the full path):
#   ~/.local/share/init-files/provision_init_files   # installs config.d/init-files-{hosts,github}.conf
```

**Review the authorized keys before provisioning.** Two files matter, and the second is the one that actually grants access:

- The file provisioning merges: `.ssh/authorized_keys.shared`, or the legacy `.ssh/authorized_keys.house` when there is no `.shared`. The transfer above has already put a copy of it on the phone. Inspect that phone-side copy (`ssh_phone_via_tunnel 'ssh-keygen -lf "$HOME/.local/share/config/.ssh/authorized_keys.shared"'`, adjusting directory and file name) and delete any line the phone should not accept from **that copy** before running `provision_init_files`. Do not edit the workstation's overlay file for this: your other hosts use it.
- The phone's own `~/.ssh/authorized_keys`. Provisioning only **appends** to it, so removing a key from the overlay copy does not revoke one an earlier run already merged. Inspect it too (`ssh_phone_via_tunnel 'ssh-keygen -lf ~/.ssh/authorized_keys'`) and delete unwanted lines there. Every key left in it can log in to the phone (its `sshd` is key-only, but that is still access).

After that `cmsh HOST` finds the key (via the host's own `IdentityFile`, else overlay `config.github`), prompts once for its passphrase (`cache_ssh`) and the same agent entry serves every host that shares the key. Hosts the overlay defines name the key and set `IdentitiesOnly yes`, which limits ssh to the identity files the **effective** configuration for that host lists (the `IdentityFile` entries of every matching `Host` block, `Host *` included) instead of every key in the agent. A key that only `config.github` names (for `github.com`) is therefore not offered to a LAN host. A host you add locally needs its own `IdentityFile` line (and `IdentitiesOnly yes`) naming the key, not just a `User`.

ssh uses the **first** value it finds and reads `config.d/*.conf` in sorted order, so file names matter:

- A host that is **not** in the overlay's `config.hosts` can go in any local `~/.ssh/config.d/*.conf`, with its `User`, its `IdentityFile` and `IdentitiesOnly yes`.
- A host the overlay already defines, where this phone needs a different `User` (or another first-wins option), must be overridden in a file that sorts **before** the managed `init-files-hosts.conf` / `init-files-github.conf` (for example `00-phone.conf`); a later file such as `local.conf` is read after them and its values are ignored.
- `IdentityFile` is the exception: entries **accumulate** across blocks instead of replacing each other. A key named in an earlier file is tried first, but the managed key is still offered (and `cmsh` is satisfied by it if it is loaded). To stop the phone using the managed key, do not install or load it there; a config entry cannot remove it.
- A default login name for hosts that name no `User` anywhere is **not** created by provisioning (it only adds the `AddKeysToAgent` default; without one ssh uses the Termux account name). Add it yourself to the phone's `~/.ssh/config` **after** the `Include` line, so it only fills in what no snippet set:

  ```
  Host *
      User YOUR_LAN_LOGIN
  ```

Accept each host key interactively the first time; do not pre-seed `known_hosts` blindly.

---

## Platform notes

- **Termux (Android)**: see [Termux (Android phone)](#termux-android-phone) — `pkg` instead of `sudo apt`, no glibc release binaries, device-model host key.
- **Rocky Linux 8.1**: skips development tool version checks and omits the git commit id from the prompt.
- **macOS 26+ (Darwin 25+)**: Homebrew is supported (GNU userland via `*/libexec/gnubin`, brew tool paths in `provision_init_files`). Install with `brew install coreutils gnu-sed grep` (and optionally `findutils gawk gnu-tar`).
- **Older macOS**: system/BSD userland only — Homebrew paths are not used or recommended. Brew is often infeasible here (unsupported formulae, multi-hour from-source dependency builds); prefer Xcode CLT, MacGPG2, app bundles, or `~/.local` GitHub releases.
- **macOS**: MacVim remote tabs, volume helpers, ChromeCast/Globo aliases, `cache_ssh` without Keychain auto-unlock. Linux-only helpers are not defined.
- **Linux**: ssh-agent via `~/.ssh/environment`, VNC server helpers, terminator/kwin aliases. macOS-only helpers are not defined.

See [.cursor/rules/platform-isolation.mdc](.cursor/rules/platform-isolation.mdc) and [AGENTS.md](AGENTS.md) for agent guidance when changing bashrc / install. Interactive shell operator docs: [docs/shell-ux.md](docs/shell-ux.md).

---

## Private config overlay (SSH)

User-specific SSH materials and policy live in a **private config overlay** (not in this public repo):

| Path | Role |
| --- | --- |
| `~/.local/share/config` | Git clone of your private overlay (`INIT_FILES_CONFIG_REPO` / remembered URL; prompted with an example when missing) |

Interactive clone of a **GitHub HTTPS** overlay URL uses `gh auth` (checks status, offers `gh auth login` for 2FA/SSO, configures `gh auth git-credential`) and prints git’s stderr on failure — never username/password prompts.
| `~/.local/share/config/.ssh/` | Templates provision installs into `~/.ssh` |
| `~/.ssh/` | Live OpenSSH home: **private keys**, `authorized_keys`, `config`, `known_hosts` |

### Overlay files (canonical)

| Overlay file | Installed to / effect |
| --- | --- |
| `authorized_keys.shared` | Merged into `~/.ssh/authorized_keys` (adds lines; does not remove others) |
| `config.hosts` | `~/.ssh/config.d/init-files-hosts.conf` |
| `config.github` | Parsed for `IdentityFile` order → `~/.ssh/config.d/init-files-github.conf` (**only keys that exist on this host**) |

Legacy names `authorized_keys.house` / `config.house` / `init-files-house.conf` are still read for one release; prefer the canonical names above.

Provision also ensures `Include ~/.ssh/config.d/*.conf` at the top of `~/.ssh/config`.

### Host snippet from another git clone (tab completion for LAN machines)

`cssh`, `cmsh` and `cesh` complete every `Host` alias in `~/.ssh/config.d/*.conf`. A name and its own dotted form on the same `Host` line (`Host web web.example.org`) complete as one candidate, the short name, also for `cssh`, `cesh` and `cmsh` when they inherit the ssh or mosh completer; a `Host` line with a negation is never folded; the long spelling still works when typed (`tests/ssh-host-names.test`). On Termux the candidate is the dotted name instead, which resolves without a DNS search domain. `cssh_master` follows the same choice. When the host list is generated in another repository (for example a private infrastructure repo that renders an ssh snippet from its DHCP and DNS data), point provision at it instead of copying it into the overlay:

```bash
# <clone-dir>:<path-in-repo>; one line, per host (the hostname scope key of the prompt)
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/init-files"
printf '%s\n' "$HOME/path/to/clone:ssh/hosts.conf" > "${XDG_CONFIG_HOME:-$HOME/.config}/init-files/ssh-snippet-src.<hostname>"
# or, for one run: INIT_FILES_SSH_SNIPPET_SRC=<clone-dir>:<path-in-repo> ./provision_init_files
```

- `provision_init_files` reads the file from the clone's **`origin/main`** (`git show`), so a dirty or unmerged working tree never reaches `~/.ssh`; run `git fetch` in the clone to pick up a merged change, then run `provision_init_files` from the init-files checkout, or by its absolute path (`./provision_init_files` fails from the source clone; a fetch alone installs nothing, and a plain `refresh_init_files` skips provisioning when the init-files HEAD has not changed). The ref is spelled `refs/remotes/origin/main`, so a local branch or tag named `origin/main` cannot stand in for it, and the clone directory must be an absolute path (a relative one would resolve against whatever directory provision runs from). It installs the file as `~/.ssh/config.d/init-files-lan-hosts.<hostname>.conf` (mode 600). The name carries the host key, like the source preference, so on a home shared over NFS each host keeps and removes only its own copy. ssh still includes every host's copy on every host that shares the home (`Include ~/.ssh/config.d/*.conf`), so give hosts that share a home the same source, and note that only the ssh on the host that provisions is checked; that is why the allowlist leaves out directives that older OpenSSH rejects, such as `PubkeyAcceptedAlgorithms`.
- The name sorts after `init-files-hosts.conf`. ssh keeps the first value it finds **for each directive**, so for a host both files define, the overlay's values win for the directives the overlay sets, and this snippet fills in the rest (`Port`, `User`, an extra `IdentityFile`, and so on).
- Only plain connection directives are accepted: `Host`, `HostName`, `User`, `Port`, `IdentityFile`, `IdentitiesOnly`, `ServerAliveInterval` and `ServerAliveCountMax` (any letter case; `=` is accepted except on `Host`, which must use whitespace because tab completion reads whitespace-separated `Host` headers). A snippet with any other directive (`ProxyCommand`, `LocalCommand`, `Match`, `Include`, `PKCS11Provider`, `SecurityKeyProvider` and so on, since ssh can run code from many of them) is refused whole, with a warning that names the directive. The file must also be a list of host blocks: `Host` comes before any other directive, and every `Host` pattern is a plain name that is not `github.com` (a wildcard such as `*` or `?`, a `!` negation, or a directive above the first `Host` would apply to every connection, and a `github.com` block could redirect git-over-ssh; GitHub settings belong to the overlay's `config.github`). A file with a NUL byte is refused (OpenSSH reads a NUL as the end of a line, bash does not). Finally `ssh -G` must accept it, for **every** ssh that will read the file (the one provision recorded for `cssh`/`cmsh`/`cesh`, the first on `PATH`, which git uses, and `/usr/bin/ssh`), because OpenSSH versions differ in what they accept and a bad value such as `Port banana` makes ssh abort for every destination. Each declared host name is probed as well as an unmatched one, since a value like `HostName %Q` fails only for the host that matches; with no ssh found to check with, the file is refused. A refusal is a warning that `--quiet` does not hide.
- When no snippet is installed on a run (nothing configured, the source is refused, missing on `origin/main` or empty, or no longer a clone), a copy installed earlier is removed so stale host blocks do not stay active (a removal that fails is reported and fails the step). Without `git` on the host the run warns and leaves an installed copy alone. The directory must be the root of the clone, not a subdirectory of another repository, and the file is written with an atomic rename.
- Nothing is configured by default: with no source set, provision installs nothing.

### What lives where

- **Private keys** stay on each host under `~/.ssh/` (never commit them to init-files or the overlay).
- **Public keys** you want every host to accept go in overlay `authorized_keys.shared`.
- **Host aliases** / per-host `IdentityFile` paths go in overlay `config.hosts`.
- **GitHub SSH** IdentityFile preference order goes in overlay `config.github`.

Prefer **passphrase-protected** keys. Load with `cache_ssh` before scripted / BatchMode hops. `cache_ssh` adds only the key it was asked for, with `SSH_CACHE_TIMEOUT` as its lifetime: when it has to start an agent it does not load your default keys (`start_agent --no-add`; the login-time `start_agent` still does), and `cache_ssh --check` only looks, never starting an agent (no agent running means "not cached"). For interactive logins after the agent lifetime expires, use **`cssh`** (`ssh`), **`cmsh`** (`mosh` — sleep/IP roaming; needs `mosh-server`), or **`cesh`** (`et` / Eternal Terminal — reconnectable like mosh but a normal pty so CSI-u / Shift+Enter work; needs `etserver` on the remote). Each resolves the destination through `ssh -G` and caches that host's effective `IdentityFile`; `SSH_CACHE_KEY` remains an explicit global override. With no arguments, all three fuzzy-pick from SSH config + cleartext **known_hosts** via **fzf** when available. None replace the underlying binaries.

### Adding a new key

1. On each host that should use it, place the key under `~/.ssh/`:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/<name> -C 'you@example'
chmod 600 ~/.ssh/<name>
chmod 644 ~/.ssh/<name>.pub
```

   Or copy an existing key pair onto the host (`scp`, or `bootstrap_host --key-from HOST`).

2. Optional — if other hosts should **accept** this key for login, append the **public** line to the overlay:

```bash
# edit in the private overlay repo:
# ~/.local/share/config/.ssh/authorized_keys.shared
```

3. Optional — for host aliases, add a `Host` block in overlay `config.hosts` with `IdentityFile ~/.ssh/<name>` (and `IdentitiesOnly yes` when you want only that key).

4. For GitHub SSH, add an `IdentityFile` line to overlay `config.github` (order = preference). Missing files are omitted when provision writes `init-files-github.conf`.

5. Never commit private key material to the overlay repo.

6. Push the overlay; on each host:

```bash
refresh_init_config
```

Overrides: `INIT_FILES_SSH_KEY` (absolute path), `INIT_FILES_SSH_KEY_BASENAME` (for `--key-from`), remembered `~/.config/init-files/ssh-key-basename`. Legacy `INIT_FILES_HOUSE_KEY*` still work.

### When the overlay is applied

| Trigger | Behavior |
| --- | --- |
| `./provision_init_files` | Always merges/installs overlay SSH materials when present |
| `refresh_init_config` | Fetches and previews incoming commits/files, confirms, fast-forwards the overlay (or initializes a clean clone with an unborn `HEAD` from `origin/main`), provisions it, and reloads the current shell |
| `refresh_init_files` (full) | Provisions after pull when HEAD is new / drifted / forced; records `last-provisioned.<hostname>` |
| `refresh_init_files -q` (daily) | When the private overlay moved, invokes the same `refresh_init_config` preview/confirm/update flow |
| `bootstrap_host` | May prompt for overlay git URL, clone it, then provision |

### GitHub transport (HTTPS when gh is logged in, else SSH)


#### Where the flags are available

| Surface | How |
| --- | --- |
| On disk (NFS-safe, per host) | `~/.config/init-files/github-https.<hostname>` — HTTPS preferred |
| | `~/.config/init-files/github-ssh.<hostname>` — SSH opt-out (wins over gh auto-HTTPS) |
| | `~/.config/init-files/public-only.<hostname>` — no GitHub credentials (wins over both; no transport marker is written) |
| `bootstrap_host` | Interactive chooser (first question: public-only; then `gh auth login`); `--public-only` / `--github-https` / `--github-ssh`; `--key-from HOST` fetches preferred SSH key only (does not force GitHub SSH) |
| `./provision_init_files` | `--public-only` / `--github-https` / `--github-ssh` (see [install flags](#process-first-time-installation)) |
| `refresh_init_files` | `--github-https` / `--github-ssh` (same persistence; re-runs `provision_init_files` with the flag) |
| Auto (no flag file yet) | If `gh auth status` succeeds and `github-ssh.<hostname>` is absent → write `github-https.<hostname>` and use HTTPS |

`<hostname>` is the same scope key as `no-dev.<hostname>` / PS1 (macOS **ComputerName**, Linux short hostname). See [On-disk layout](#on-disk-layout).

Confirm on this host:

```bash
ls -l ~/.config/init-files/github-{https,ssh}."${init_files_host:-$(scutil --get ComputerName 2>/dev/null || hostname -s)}"
git config --global --get url.git@github.com:.insteadof   # empty ⇒ HTTPS; https://github.com/ ⇒ SSH rewrite
git config --global --get-regexp 'credential\.https://github.com'   # HTTPS: !gh auth git-credential
```

**Auto HTTPS:** if `gh auth status` succeeds and this host has no `github-ssh.<hostname>` opt-out, install/refresh prefer HTTPS (clear `insteadOf`, point `credential.https://github.com.helper` at `gh auth git-credential`) and remember `github-https.<hostname>`.

**SSH (when gh is not logged in, or with `--github-ssh`):** a key registered on GitHub + `insteadOf` so documented `https://github.com/…` remotes speak SSH. Prefer `gh auth login` / HTTPS when possible. New hosts without gh:

1. Copy the private key onto the host (never commit it).
2. `git config --global url."git@github.com:".insteadOf "https://github.com/"`
3. `Host github.com` with `User git` + IdentityFiles from private overlay `config.github` (applied by `./provision_init_files` when the overlay is present).
4. `cache_ssh` then `ssh -T git@github.com`.

Then `git clone https://github.com/thehcma/init-files.git …` and `refresh_init_files` use SSH under the hood.

**Force HTTPS** (also happens automatically when gh is logged in, and is the interactive `bootstrap_host` default):

```bash
install --github-https          # or: refresh_init_files --github-https
# remembers ~/.config/init-files/github-https.<hostname>
# clears the https→ssh insteadOf rewrite on this machine
```

**Force SSH** despite gh auth:

```bash
install --github-ssh            # or: refresh_init_files --github-ssh
# remembers ~/.config/init-files/github-ssh.<hostname>
```

Plain later `provision_init_files` / `refresh_init_files` keep remembered prefs (or re-detect gh when neither flag exists).

Note: preference flags are NFS-safe per hostname; the `insteadOf` setting lives in shared `~/.gitconfig`, so the last host to apply transport wins on NFS-shared homes.

### NFS home hygiene

Shared homes correctly keep **per-host** `tools.*` / `no-dev.*` / `github-*.*` / `pipx/<host>/`. Over time, retired names leave leftovers (ComputerName renames, legacy unscoped `tools`).

Each interactive shell registers this machine’s **primary MAC → hostname** under `~/.config/init-files/host-mac/<mac>`. That registry is the keep set for NFS peers — other live hosts are never treated as stale just because their hostname differs. When a MAC’s hostname changes, the previous name is appended to `host-mac-retired` and becomes eligible for cleanup (unless another MAC still claims it).

| Keep | Safe to prune (after confirming) |
| --- | --- |
| `*.<hostname>` for every MAC still registered under `host-mac/` | Prefs / pipx for names in `host-mac-retired` with no live MAC claim |
| `~/.config/init-files/nfs-hosts` / `--keep` (optional extras) | Legacy unscoped `tools` once `tools.<host>` exists |

```bash
init_files_doctor                 # deploy sanity (symlink, tools, pipx wrapper, …)
init_files_cleanup_orphans        # list MAC-retired leftovers + legacy tools (dry run)
init_files_cleanup_orphans --apply
# Rare: also list host keys that never registered a MAC (not offered weekly):
init_files_cleanup_orphans --include-unregistered
```

Interactive shells **offer** `init_files_cleanup_orphans --apply` about once a week when **retired** leftovers are present (stamp: `~/.local/state/init-files/last-orphan-cleanup-offer`). Emergency skip: `INIT_FILES_SKIP_ORPHAN_CLEANUP_OFFER=1`.

`provision_init_files` / interactive bashrc **migrate** legacy pipx dir names and Bonjour-scoped prefs onto the canonical host key; they never delete foreign hosts’ state. Cleanup is always explicit (`--apply`) or confirmed at the weekly prompt.

`./provision_init_files` also:

1. **Merges** overlay `authorized_keys.shared` into `~/.ssh/authorized_keys` (does not remove other keys).
2. Installs overlay `config.hosts` → `~/.ssh/config.d/init-files-hosts.conf`.
3. Installs GitHub snippet from overlay `config.github` → `~/.ssh/config.d/init-files-github.conf`.
4. Ensures `Include ~/.ssh/config.d/*.conf` is at the top of `~/.ssh/config`.
5. Sets or clears the GitHub `insteadOf` rewrite according to this host’s preference.

After changing shared/GitHub SSH materials in the private overlay: pull the overlay, then on each host `refresh_init_files` / `./provision_init_files`.
