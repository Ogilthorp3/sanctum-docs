"""Regression tests for public/install.sh on brand-new Apple Silicon Macs.

Covers the three fresh-Mac traps:
  1. `curl ... | bash` pipes stdin (! -t 0): Homebrew's installer must receive
     `/dev/tty` (or fail cleanly with 2-step instructions if truly headless).
  2. Node.js Foundation .pkg prefers `sudo installer -pkg ... -target /`
     (works over SSH and avoids 6-screen GUI prompts) before falling back to
     `open -W`.
  3. First-time Homebrew installs persist `brew shellenv` to ~/.zprofile and
     print the PATH reload hint for the current Terminal tab.
  4. Both `.sha256` sidecars stay in sync with `public/install.sh`.
"""

from __future__ import annotations

import hashlib
import os
import pathlib
import stat
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[1]
INSTALL_SH = REPO / "public" / "install.sh"
SHA256_FILE = REPO / "public" / "install.sh.sha256"
SHA256_TXT = REPO / "public" / "install.sh.sha256.txt"


def test_install_sh_syntax_and_sha256_sidecars() -> None:
    res = subprocess.run(["bash", "-n", str(INSTALL_SH)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    actual = hashlib.sha256(INSTALL_SH.read_bytes()).hexdigest()
    for sidecar in (SHA256_FILE, SHA256_TXT):
        text = sidecar.read_text(encoding="utf-8").strip()
        assert text == f"{actual}  install.sh", f"{sidecar.name} out of sync with install.sh"


def test_install_sh_rewires_tty_for_homebrew_and_node_pkg() -> None:
    src = INSTALL_SH.read_text(encoding="utf-8")
    assert "export HOMEBREW_NO_ASK=1" in src
    assert '/bin/bash -c "$BREW_INSTALL_SCRIPT" < /dev/tty' in src
    assert 'sudo installer -pkg "$PKG_PATH" -target / < /dev/tty' in src
    assert 'eval "$(/opt/homebrew/bin/brew shellenv)"' in src
    assert "beta_feedback.yml" in src
    assert "sysctl -n hw.memsize" in src
    assert "needs a dedicated Signal number)? %s[y/N]" in src
    assert "encrypted Cloudflare R2 backups (%ssanctum onboard --recipe family%s)? %s[y/N]" in src
    assert "exec sanctum ui < /dev/tty" in src


def test_install_sh_piped_headless_without_sudo_fails_with_clear_fallback(
    tmp_path: pathlib.Path,
) -> None:
    """When piped (`curl | bash`) with no TTY and no cached sudo, exit cleanly with 2-step hint."""
    stub_bin = tmp_path / "bin"
    stub_bin.mkdir()

    def _stub(name: str, body: str) -> None:
        p = stub_bin / name
        p.write_text("#!/bin/bash\n" + body + "\n", encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    _stub("uname", 'if [ "$1" = "-s" ]; then echo Darwin; else echo arm64; fi')
    _stub("sw_vers", "echo 15.4")
    _stub("curl", 'echo "echo stub-homebrew"')
    _stub("sudo", "exit 1")

    # Hide any host brew binary by using a minimal PATH (stub_bin + /usr/bin + /bin)
    # and skip the /opt/homebrew fallback via an isolated copy only if /opt/homebrew/bin/brew exists.
    script_text = INSTALL_SH.read_text(encoding="utf-8")
    isolated = tmp_path / "install-isolated.sh"
    isolated.write_text(
        script_text.replace("/opt/homebrew/bin/brew", str(tmp_path / "missing-brew")).replace(
            "/usr/local/bin/brew", str(tmp_path / "missing-local-brew")
        ),
        encoding="utf-8",
    )

    env = {
        "HOME": str(tmp_path / "home"),
        "PATH": f"{stub_bin}:/usr/bin:/bin",
        "SANCTUM_NO_TELEMETRY": "1",
        "TERM": "dumb",
    }
    os.makedirs(env["HOME"], exist_ok=True)

    # start_new_session=True detaches controlling terminal so `/dev/tty` is unavailable,
    # while piping the script into bash simulates `curl ... | bash`.
    proc = subprocess.run(
        ["/bin/bash"],
        input=isolated.read_text(encoding="utf-8"),
        capture_output=True,
        text=True,
        env=env,
        start_new_session=True,
        timeout=15,
    )
    assert proc.returncode == 1
    combined = proc.stdout + proc.stderr
    assert "interactive Terminal" in combined
    assert "curl -fsSLO https://sanctum.run/install.sh && bash install.sh" in combined
    assert "beta_feedback.yml" in combined


def test_install_sh_piped_in_real_pty_installs_brew_node_and_joins_hive(
    tmp_path: pathlib.Path,
) -> None:
    """Exact fresh Mac Mini `curl | bash` simulation inside a real controlling PTY."""
    import fcntl
    import pty
    import select
    import termios
    import time

    home = tmp_path / "home"
    home.mkdir()
    fake_brew_dir = tmp_path / "opt-homebrew" / "bin"
    fake_local_bin = tmp_path / "usr-local" / "bin"
    stub_bin = tmp_path / "stubs"
    stub_bin.mkdir()
    trace = tmp_path / "trace.log"

    def _stub(path: pathlib.Path, body: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/bash\n" + body + "\n", encoding="utf-8")
        path.chmod(0o755)

    _stub(stub_bin / "uname", 'if [ "$1" = "-s" ]; then echo Darwin; else echo arm64; fi')
    _stub(stub_bin / "sw_vers", "echo 26.1")
    _stub(stub_bin / "sysctl", "echo 34359738368")
    _stub(stub_bin / "xcode-select", "echo /Library/Developer/CommandLineTools")
    _stub(
        stub_bin / "pkgutil",
        'echo "Status: signed by a developer certificate issued by Apple for distribution"\n'
        'echo "1. Developer ID Installer: Node.js Foundation (HX7739G8FX)"',
    )
    _stub(
        stub_bin / "codesign",
        'if [ "$1" = "--verify" ]; then exit 0; fi\n'
        'echo "Authority=Developer ID Application: Node.js Foundation (HX7739G8FX)"\n'
        'echo "TeamIdentifier=HX7739G8FX"',
    )
    _stub(
        stub_bin / "sudo",
        f'echo "SUDO tty=$([ -t 0 ] && echo YES || echo NO) args=$*" >> "{trace}"\n'
        f'if [ "$1" = "installer" ]; then\n'
        f'  mkdir -p "{fake_local_bin}"\n'
        f'  printf "#!/bin/bash\\necho v26.0.0\\n" > "{fake_local_bin}/node"\n'
        f'  chmod 755 "{fake_local_bin}/node"\n'
        f"fi\nexit 0",
    )

    fake_pkg_sha = hashlib.sha256(b"FAKE_NODE_PKG_BYTES").hexdigest()
    fake_brew_installer = f"""
if ! [ -t 0 ]; then
  echo "FATAL: Homebrew stdin is NOT a TTY!" >&2
  exit 42
fi
echo "HOMEBREW_INSTALLER_TTY=YES" >> "{trace}"
mkdir -p "{fake_brew_dir}"
cat > "{fake_brew_dir}/brew" <<'BREWEOF'
#!/bin/bash
if [ "$1" = "shellenv" ]; then
  echo 'export PATH="{fake_brew_dir}:$PATH"'
  exit 0
fi
if [ "$1" = "install" ]; then
  echo "BREW_INSTALL no_ask=${{HOMEBREW_NO_ASK:-unset}} args=$*" >> "{trace}"
  cat > "{fake_brew_dir}/sanctum" <<'SEOF'
#!/bin/bash
if [ "$1" = "--version" ]; then echo "sanctum 1.0.10"; exit 0; fi
echo "SANCTUM_CALLED tty=$([ -t 0 ] && echo YES || echo NO) args=$*" >> "{trace}"
exit 0
SEOF
  chmod 755 "{fake_brew_dir}/sanctum"
  exit 0
fi
exit 0
BREWEOF
chmod 755 "{fake_brew_dir}/brew"
"""
    _stub(
        stub_bin / "curl",
        f"""url="${{@: -1}}"
out=""
prev=""
for a in "$@"; do
  if [ "$prev" = "-o" ]; then out="$a"; fi
  prev="$a"
done
case "$url" in
  *Homebrew/install*)
    cat <<'HBEOF'
{fake_brew_installer}
HBEOF
    ;;
  *SHASUMS256.txt)
    printf "{fake_pkg_sha}  node-v26.0.0.pkg\\n" > "$out"
    ;;
  *node-v26.0.0.pkg)
    printf "FAKE_NODE_PKG_BYTES" > "$out"
    ;;
  *)
    exit 0
    ;;
esac""",
    )

    iso = (
        INSTALL_SH.read_text(encoding="utf-8")
        .replace("/opt/homebrew/bin/brew", str(fake_brew_dir / "brew"))
        .replace("/usr/local/bin/brew", str(fake_local_bin / "brew"))
        .replace("/usr/local/bin/node", str(fake_local_bin / "node"))
    )

    master_fd, slave_fd = pty.openpty()

    def _preexec() -> None:
        os.setsid()
        fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)

    env = {
        "HOME": str(home),
        "PATH": f"{stub_bin}:/usr/bin:/bin",
        "SANCTUM_NO_TELEMETRY": "1",
        "TERM": "dumb",
    }
    proc = subprocess.Popen(
        ["/bin/bash"],
        stdin=subprocess.PIPE,
        stdout=slave_fd,
        stderr=slave_fd,
        preexec_fn=_preexec,
        env=env,
        close_fds=True,
    )
    os.close(slave_fd)

    assert proc.stdin is not None
    proc.stdin.write(iso.encode("utf-8"))
    proc.stdin.close()
    # 1/4 Hive=y, InviteToken=<Enter>(none), 2/4 Haus=n, 3/4 Yoda=<Enter>(default N), 4/4 Onboard=<Enter>(default N), ★ UI=<Enter>(default Y)
    os.write(master_fd, b"y\n\nn\n\n\n\n")

    output = bytearray()
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        r, _, _ = select.select([master_fd], [], [], 0.2)
        if r:
            try:
                chunk = os.read(master_fd, 4096)
                if not chunk:
                    break
                output.extend(chunk)
            except OSError:
                break
        if proc.poll() is not None:
            break
    os.close(master_fd)
    rc = proc.wait(timeout=5)
    trace_txt = trace.read_text(encoding="utf-8")
    zprofile_txt = (home / ".zprofile").read_text(encoding="utf-8")
    rendered = output.decode("utf-8", errors="replace")

    assert rc == 0, rendered[-1000:]
    assert "HOMEBREW_INSTALLER_TTY=YES" in trace_txt
    assert "BREW_INSTALL no_ask=1 args=install ogilthorp3/sanctum/sanctum-cli" in trace_txt
    assert "SUDO tty=YES args=installer -pkg" in trace_txt
    assert "SANCTUM_CALLED tty=YES args=hive join" in trace_txt
    assert "args=yoda setup" not in trace_txt
    assert "args=onboard" not in trace_txt
    assert "SANCTUM_CALLED tty=YES args=ui" in trace_txt
    assert "~15 GB" in rendered
    assert "brew shellenv" in zprofile_txt

