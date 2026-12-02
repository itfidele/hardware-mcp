"""scripts/check_public_safety.py: keeps personal data out of a public repo.

Each test builds a throwaway git repo. Sample personal values are assembled at
runtime so this file doesn't trip the check itself.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "check_public_safety.py"

AT = "@"
PERSONAL = "jane.doe" + AT + "mail.test"
NOREPLY = "12345+jane" + AT + "users.noreply.github.com"
HOME = "/Us" + "ers/jane/projects/hardware-mcp"
LAN_IP = "192." + "168.1.20"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """An empty git repo whose commits are authored with a noreply address."""
    env = {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Jane",
        "GIT_COMMITTER_NAME": "Jane",
        "GIT_AUTHOR_EMAIL": NOREPLY,
        "GIT_COMMITTER_EMAIL": NOREPLY,
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    for key in (
        "GITHUB_ACTIONS",
        "GITHUB_EVENT_NAME",
        "GITHUB_EVENT_PATH",
        "HARDWARE_MCP_STRICT_EMAILS",
        "PRE_COMMIT_FROM_REF",
        "PRE_COMMIT_TO_REF",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.chdir(tmp_path)
    git("init", "-q", "-b", "main")
    return tmp_path


def git(*args, env=None):
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True, env=env
    ).stdout.strip()


def commit(files: dict[str, str], message="change", email=None):
    for name, text in files.items():
        Path(name).parent.mkdir(parents=True, exist_ok=True)
        Path(name).write_text(text)
    git("add", "-A")
    env = None
    if email:
        env = {**os.environ, "GIT_AUTHOR_EMAIL": email, "GIT_COMMITTER_EMAIL": email}
    git("commit", "-q", "--allow-empty", "-m", message, env=env)
    return git("rev-parse", "HEAD")


def check(*args):
    r = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def test_clean_repository_passes(repo):
    commit(
        {
            "README.md": "Contact security" + AT + "nexttek.io. Config: /Users/you/x.yaml\n",
            "examples/mock.yaml": "url: socket://127.0.0.1:7777\n",
            ".env.example": "HA_TOKEN=\n",
        }
    )
    code, out = check("--commits", "HEAD")
    assert code == 0, out
    assert "warn" not in out.lower()


@pytest.mark.parametrize(("flags", "expected_code"), [([], 0), (["--strict-emails"], 1)])
def test_file_email_is_masked_and_only_blocks_in_strict_mode(repo, flags, expected_code):
    commit({"notes.md": f"Contact {PERSONAL}\n"})
    code, out = check(*flags, "notes.md")
    assert code == expected_code, out
    assert "notes.md:1: email address" in out
    assert PERSONAL not in out and "j***@m***.test" in out
    if not flags:
        assert "warn" in out.lower()


def test_github_email_warning_annotation_and_optional_enforcement(repo, monkeypatch):
    commit({"notes.md": f"Contact {PERSONAL}\n"})
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    code, out = check("--github")
    assert code == 0 and "::warning" in out and PERSONAL not in out
    monkeypatch.setenv("HARDWARE_MCP_STRICT_EMAILS", "1")
    code, out = check("--github")
    assert code == 1 and "email address j***@m***.test" in out and PERSONAL not in out


def test_flags_email_home_path_and_lan_address_without_echoing_them(repo):
    commit({"notes.md": f"mail {PERSONAL}\nrun {HOME}/x\nha at http://{LAN_IP}:8123\n"})
    code, out = check()
    assert code == 1
    assert "warn" in out.lower()
    assert "notes.md:1: email address" in out
    assert "notes.md:2: home-directory path" in out
    assert "notes.md:3: private network address 192.168.x.x" in out
    for secret in (PERSONAL, "jane/projects", LAN_IP):
        assert secret not in out, "the report must not re-publish what it found"


def test_allow_pragma(repo):
    commit({"notes.md": f"{LAN_IP}  # public-safety: allow (documented test address)\n"})
    assert check()[0] == 0


@pytest.mark.parametrize(
    "path", [".env", "certs/server.pem", "audit.jsonl", "hardware-mcp.yaml", "docs/.DS_Store"]
)
def test_private_files(repo, path):
    commit({path: "x\n"})
    code, out = check()
    assert code == 1 and "private file" in out


@pytest.mark.parametrize(("flags", "expected_code"), [([], 0), (["--strict-emails"], 1)])
def test_commit_emails(repo, monkeypatch, flags, expected_code):
    commit({"a.txt": "a\n"})
    commit({"b.txt": "b\n"}, email=PERSONAL)
    commit({"c.txt": "c\n"}, message="c\n\nCo-authored-by: Bot <noreply" + AT + "anthropic.com>")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", PERSONAL)
    commit(
        {"d.txt": "d\n"},
        message=f"d\n\nCo-authored-by: Jane <{PERSONAL}>\nSigned-off-by: Jane <{PERSONAL}>",
    )
    code, out = check(*flags, "--commits", "HEAD")
    assert code == expected_code, out
    for kind in ("author", "committer", "co-authored-by", "signed-off-by"):
        assert f"{kind} email j***@m***.test" in out.lower()
    assert PERSONAL not in out and "j***@m***.test" in out
    if not flags:
        assert "warn" in out.lower()


def test_pushed_only_checks_unpublished_commits(repo, tmp_path):
    commit({"a.txt": "a\n"}, email=PERSONAL)  # already public: not this push's problem
    remote = tmp_path.parent / (tmp_path.name + "-remote.git")
    git("init", "-q", "--bare", str(remote))
    git("remote", "add", "origin", str(remote))
    git("push", "-q", "origin", "main")
    commit({"b.txt": "b\n"})
    code, out = check("--pushed")
    assert code == 0 and "author email" not in out
    commit({"c.txt": "c\n"}, email=PERSONAL)
    code, out = check("--pushed")
    assert code == 0 and "author email j***@m***.test" in out
    assert "warn" in out.lower()


def test_github_push_event_checks_only_the_pushed_range(repo, tmp_path, monkeypatch):
    before = commit({"a.txt": "a\n"}, email=PERSONAL)
    after = commit({"b.txt": "b\n"})
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"before": before, "after": after}))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    code, out = check("--github")
    assert code == 0 and "author email" not in out
    # A brand-new branch has no "before": all of its history is checked.
    event.write_text(json.dumps({"before": "0" * 40, "after": after}))
    code, out = check("--github")
    assert code == 0 and "author email j***@m***.test" in out
    assert "warn" in out.lower()
    assert check("--strict-emails", "--github")[0] == 1


def test_windows_home_path(repo):
    commit({"notes.md": "config at C:" + "\\\\Users\\\\jane\\\\hardware-mcp.yaml\n"})
    code, out = check()
    assert code == 1 and "home-directory path" in out


def test_this_repository_is_publishable():
    """The project's tracked and new files must pass the default public-safety policy."""
    if not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    files = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    r = subprocess.run(
        [sys.executable, str(SCRIPT), *[f for f in files.split("\0") if f]],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
