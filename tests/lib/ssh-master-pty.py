#!/usr/bin/env python3
"""Type LINE into an interactive bash (BASH), press <TAB> where marked, press Enter, and print the
arguments the ssh_master stub received. Tests the real readline insertion, not only COMPREPLY.
Usage: ssh-master-pty.py BASH REPO LINE   (<TAB> in LINE is a Tab key)"""
import os, pty, shlex, sys, time, select, re, tempfile
bash, wt, line = sys.argv[1], sys.argv[2], sys.argv[3]
home = tempfile.mkdtemp()
os.makedirs(home + "/.ssh/config.d"); os.makedirs(home + "/.ssh/keys/id_dir")
open(home + "/.ssh/config", "w").write("Host alpha carol\nHost beta\nInclude config.d/work\n")
open(home + "/.ssh/config.d/work", "w").write("Host workbox\n")
open(home + "/.ssh/known_hosts", "w").write("@cert-authority server.example ssh-ed25519 AAAA\nalpha ssh-ed25519 AAAA\n")
for n in ("id alpha", "id_beta", "id_dir/x", "id$USER", "it's", "q$(echo hi)"): open(home + "/.ssh/keys/" + n, "w").write("x")
rc = home + "/rc"
open(rc, "w").write(f'''
init_files_dir={shlex.quote(wt)}
sed -n '/^function _init_ssh_tagged/,/^}}/p;/^function _init_ssh_hosts/,/^}}/p;/^function _init_ssh_config_tree/,/^}}/p;/^function _init_files_ssh_master_complete/,/^}}/p;/^function _init_files_ssh_master_reply/,/^}}/p' {shlex.quote(wt + '/bashrc')} > {shlex.quote(home + '/fn.sh')}
source {shlex.quote(home + '/fn.sh')}
ssh_master() {{ printf 'ARGS:'; printf '[%s]' "$@"; echo; }}
if complete -o nosort -F _init_files_ssh_master_complete ssh_master 2>/dev/null; then :; else complete -F _init_files_ssh_master_complete ssh_master; fi
cd {shlex.quote(home + '/.ssh')}
''')
pid, fd = pty.fork()
if pid == 0:
    os.environ.update(HOME=home, PS1="$ ", TERM="dumb")
    os.execv(bash, [bash, "--noprofile", "--rcfile", rc, "-i"])
def rd(t=1.0):
    out = b""
    while select.select([fd], [], [], t)[0]:
        try: d = os.read(fd, 4096)
        except OSError: break
        if not d: break
        out += d; t = 0.4
    return out.decode(errors="replace")
rd(1.5)
os.write(fd, line.encode().replace(b"<TAB>", b"\t").replace(b"<CR>", b"\r")); rd(1)
os.write(fd, b"\r"); o = rd(1.5)
m = re.findall(r"ARGS:.*", o)
print((m[-1] if m else o[-300:]).strip())
os.write(fd, b"exit\r")
