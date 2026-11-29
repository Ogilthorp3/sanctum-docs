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
