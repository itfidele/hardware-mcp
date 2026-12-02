#!/usr/bin/env python3
"""Check that what gets committed and pushed is safe for a public repository.

Secret scanners (gitleaks) find API keys and tokens. This script finds the
personal data they don't look for:

  files    files that must never be committed: .env, private keys, HardwareMCP
           audit logs, your real hardware-mcp.yaml, macOS .DS_Store
  content  email addresses, home-directory paths (/Users/<name>/...) and
           private LAN addresses (192.168.x.x ...) in tracked files
  commits  author, committer, Co-authored-by and Signed-off-by email addresses

Usage:
  python scripts/check_public_safety.py               # every tracked file
  python scripts/check_public_safety.py FILE...       # only these files (pre-commit)
  python scripts/check_public_safety.py --pushed      # + commits not on a remote yet (pre-push)
  python scripts/check_public_safety.py --github      # + commits in this push or PR (CI)
  python scripts/check_public_safety.py --commits HEAD   # + every commit in history

Email findings warn by default. Use --strict-emails or set HARDWARE_MCP_STRICT_EMAILS=1
to make them fail the check.
Silence a false positive by putting `public-safety: allow` on the same line.
Values found are masked in the output, so a public CI log doesn't leak them again.
Standard library only; works on Python 3.10+.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# -- policy -------------------------------------------------------------------

# Emails that may appear in files and commits. Everything else is flagged.
ALLOWED_EMAILS = [
    r"[^@\s]+@users\.noreply\.github\.com",  # GitHub's private commit address
    r"noreply@github\.com",  # commits made in the GitHub web UI
    r"no-?reply@[^@\s]+",  # any no-reply address (bots, Co-authored-by trailers)
    r"git@[^@\s]+",  # SSH remotes such as git@github.com:org/repo
    r"[^@\s]+@example\.(?:com|org|net)",  # documentation examples
    r"security@nexttek\.io",  # published contact in SECURITY.md
]

# Placeholder user names that are fine in documentation paths (/Users/you/...).
PLACEHOLDER_USERS = {"you", "user", "username", "yourname", "your-name", "me", "runner", "example"}

# Files that must never be committed: (basename glob, why).
PRIVATE_FILES = [
    (".env", "environment file (usually holds secrets)"),
    (".env.*", "environment file (usually holds secrets)"),
    ("*.pem", "private key or certificate"),
    ("*.key", "private key"),
    ("*.p12", "private key bundle"),
    ("*.pfx", "private key bundle"),
    ("id_rsa*", "SSH key"),
    ("id_ecdsa*", "SSH key"),
    ("id_ed25519*", "SSH key"),
    (".netrc", "stored credentials"),
    (".pypirc", "PyPI credentials"),
    ("credentials.json", "stored credentials"),
    ("secrets.yaml", "ESPHome secrets (Wi-Fi password, API key)"),
    ("settings.local.json", "personal local settings"),
    ("audit*.jsonl", "HardwareMCP audit log (a record of your hardware activity)"),
    (
        "hardware-mcp.yaml",
        "your real config (ports, hostnames, entities): keep examples in examples/",
    ),
    (".DS_Store", "macOS folder metadata (leaks file and folder names)"),
]
PRIVATE_FILE_EXCEPTIONS = {".env.example", ".env.sample", ".env.template"}

ALLOW_PRAGMA = "public-safety: allow"
MAX_FILE_BYTES = 2_000_000

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
HOME_PATH_RE = re.compile(r"(?:/Users/|/home/|\b[A-Za-z]:\\{1,2}Users\\{1,2})([A-Za-z0-9._-]+)")
PRIVATE_IP_RE = re.compile(
    r"(?<![\w.])"
    r"(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})"
    r"(?!\.?\d)"
)
TRAILER_RE = re.compile(r"^(co-authored-by|signed-off-by):.*<([^>]+)>", re.I | re.M)
ZERO_SHA = re.compile(r"^0+$")


@dataclass
class Finding:
    where: str
    what: str
    is_email: bool = False

    def __str__(self) -> str:
        return f"{self.where}: {self.what}"


# -- helpers ------------------------------------------------------------------


def email_allowed(email: str) -> bool:
    return any(re.fullmatch(p, email, re.I) for p in ALLOWED_EMAILS)


def mask(value: str) -> str:
    """Hide most of a value so the report itself doesn't leak it."""
    if "@" in value:
        local, _, domain = value.partition("@")
        tld = domain.rsplit(".", 1)[-1]
        return f"{local[:1]}***@{domain[:1]}***.{tld}"
    if len(value) <= 2:
        return "***"
    return f"{value[:1]}***"


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], check=True, capture_output=True).stdout
    return [f for f in out.decode("utf-8", "replace").split("\0") if f]


# -- checks -------------------------------------------------------------------


def check_private_file(path: str) -> Finding | None:
    name = Path(path).name
    if name in PRIVATE_FILE_EXCEPTIONS:
        return None
    for pattern, why in PRIVATE_FILES:
        if fnmatch.fnmatch(name.lower(), pattern.lower()):
            return Finding(path, f"private file must not be committed: {why}")
    return None


def check_content(path: str) -> list[Finding]:
    p = Path(path)
    try:
        if not p.is_file() or p.stat().st_size > MAX_FILE_BYTES:
            return []
        data = p.read_bytes()
    except OSError as exc:  # fail closed: a file we can't read can't be called safe
        return [Finding(path, f"could not read file ({exc.strerror})")]
    if b"\0" in data[:8192]:
        return []  # binary
    findings = []
    for lineno, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
        if ALLOW_PRAGMA in line:
            continue
        where = f"{path}:{lineno}"
        for m in EMAIL_RE.finditer(line):
            if not email_allowed(m.group()):
                findings.append(Finding(where, f"email address {mask(m.group())}", is_email=True))
        for m in HOME_PATH_RE.finditer(line):
            if m.group(1).lower() not in PLACEHOLDER_USERS:
                path_start = m.group()[: -len(m.group(1))]
                findings.append(
                    Finding(
                        where,
                        f"home-directory path {path_start}{mask(m.group(1))} "
                        "(use a placeholder such as /Users/you/)",
                    )
                )
        for m in PRIVATE_IP_RE.finditer(line):
            octets = m.group().split(".")
            findings.append(
                Finding(
                    where,
                    f"private network address {octets[0]}.{octets[1]}.x.x "
                    "(use a hostname such as homeassistant.local)",
                )
            )
    return findings


def check_commits(rev_args: list[str]) -> list[Finding]:
    if not rev_args:
        return []
    log = git("log", "--format=%H%x1f%ae%x1f%ce%x1f%B%x1e", *rev_args)
    findings = []
    for record in log.split("\x1e"):
        record = record.strip("\n")
        if not record:
            continue
        sha, author, committer, body = record.split("\x1f", 3)
        short = sha[:9]
        if not email_allowed(author):
            findings.append(
                Finding(f"commit {short}", f"author email {mask(author)}", is_email=True)
            )
        if committer != author and not email_allowed(committer):
            findings.append(
                Finding(f"commit {short}", f"committer email {mask(committer)}", is_email=True)
            )
        for kind, email in TRAILER_RE.findall(body):
            if not email_allowed(email):
                findings.append(
                    Finding(f"commit {short}", f"{kind} email {mask(email)}", is_email=True)
                )
    return findings


# -- which commits ------------------------------------------------------------


def _exists(rev: str) -> bool:
    r = subprocess.run(["git", "cat-file", "-e", f"{rev}^{{commit}}"], capture_output=True)
    return r.returncode == 0


def pushed_range() -> list[str]:
    """Commits a `git push` is about to publish (pre-commit sets these variables)."""
    to_ref = os.environ.get("PRE_COMMIT_TO_REF") or "HEAD"
    from_ref = os.environ.get("PRE_COMMIT_FROM_REF", "")
    if from_ref and not ZERO_SHA.match(from_ref) and _exists(from_ref):
        return [f"{from_ref}..{to_ref}"]
    return [to_ref, "--not", "--remotes"]


def github_range() -> list[str]:
    """Commits that a GitHub Actions push or pull_request event brought in."""
    event_name = os.environ.get("GITHUB_EVENT_NAME", "")
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    event = json.loads(Path(event_path).read_text()) if event_path else {}
    if event_name.startswith("pull_request"):
        pr = event["pull_request"]
        return [f"{pr['base']['sha']}..{pr['head']['sha']}"]
    if event_name == "push":
        before, after = event.get("before", ""), event.get("after", "HEAD")
        if ZERO_SHA.match(after or "0"):
            return []  # a branch was deleted
        if before and not ZERO_SHA.match(before) and _exists(before):
            return [f"{before}..{after}"]
        # New branch, or a force push whose old head isn't fetched: everything
        # on this ref that no other branch already has.
        own = "refs/remotes/origin/" + os.environ.get("GITHUB_REF_NAME", "")
        others = [
            r
            for r in git("for-each-ref", "--format=%(refname)", "refs/remotes").split()
            if r != own and not r.endswith("/HEAD")
        ]
        return [after, "--not", *others] if others else [after]
    return ["HEAD"]  # manual or scheduled run: the whole history


# -- main ---------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="*", help="files to check (default: every tracked file)")
    ap.add_argument(
        "--strict-emails",
        action="store_true",
        default=os.environ.get("HARDWARE_MCP_STRICT_EMAILS") == "1",
        help="fail on email findings (also enabled by HARDWARE_MCP_STRICT_EMAILS=1)",
    )
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--commits", metavar="REVS", help="also check commits, e.g. 'main..HEAD'")
    group.add_argument("--pushed", action="store_true", help="also check commits being pushed")
    group.add_argument("--github", action="store_true", help="also check this CI push or PR")
    args = ap.parse_args(argv)

    files = args.files or tracked_files()
    findings: list[Finding] = []
    for f in files:
        private = check_private_file(f)
        if private:
            findings.append(private)
        findings.extend(check_content(f))

    if args.commits:
        revs = shlex.split(args.commits)
    elif args.pushed:
        revs = pushed_range()
    elif args.github:
        revs = github_range()
    else:
        revs = []
    commit_findings = check_commits(revs)
    findings.extend(commit_findings)

    if not findings:
        scope = f"{len(files)} files" + (f" and commits {' '.join(revs)}" if revs else "")
        print(f"public-safety: ok ({scope})")
        return 0
    warnings = 0
    for finding in findings:
        advisory = finding.is_email and not args.strict_emails
        if advisory:
            warnings += 1
        print(f"{'warning' if advisory else 'error'}: {finding}", file=sys.stderr)
    errors = len(findings) - warnings
    if warnings and os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning::{warnings} non-blocking email finding(s). See the masked scan output.")
    if commit_findings:
        print(
            "For future commits, GitHub provides a noreply address under "
            'Settings > Emails > "Keep my email addresses private".',
            file=sys.stderr,
        )
    print(f"public-safety: {errors} blocking finding(s), {warnings} email warning(s)")
    return int(errors > 0)


if __name__ == "__main__":
    sys.exit(main())
