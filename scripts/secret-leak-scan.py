#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Secret-leak gate: scan git content for credential patterns BEFORE relay push.

Usage:
  python scripts/secret-leak-scan.py            # scan git diff main...HEAD (branch增量)
  python scripts/secret-leak-scan.py FILE...    # scan explicit files (e.g. bundles, scripts)

On a hit, prints only file:line and the PATTERN KIND — never the matched value
(it is the pattern itself we are defending against). Exit 1 on any hit; relay
push procedure must run this before `git bundle create`.
"""
import re
import subprocess
import sys

PATTERNS = [
    ("github-pat-classic", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("github-pat-finegrained", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("gateway-key-hardcoded", re.compile(
        r"INTERNAL_LLM_API_KEY\s*=\s*['\"][^'\"]{16,}['\"]")),
    ("generic-bearer-paste", re.compile(
        r"Bearer\s+[A-Za-z0-9_\-.]{32,}")),
]


def files_from_diff():
    # Captured as RAW BYTES and decoded explicitly: a console-locale decoder
    # (Windows GBK) would raise UnicodeDecodeError inside the subprocess reader
    # thread and abort the gate mid-run. bytes -> utf-8(errors=replace) keeps the
    # gate alive on any diff content; decoding never affects what is printed
    # (only file:line + pattern kind are reported, never matched values).
    proc = subprocess.run(
        ["git", "diff", "main...HEAD", "--unified=0"],
        capture_output=True, check=True)
    diff = proc.stdout.decode("utf-8", errors="replace")
    return [("git-diff(main..HEAD)", diff)]


def scan_text(name, text):
    hits = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for kind, pat in PATTERNS:
            if pat.search(line):
                hits.append((name, lineno, kind))
    return hits


def scan_path(path):
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        text = data.decode("utf-8", errors="replace")
    except OSError as exc:
        print(f"unreadable: {path}: {exc}")
        return []
    return scan_text(path, text)


def main(argv):
    if argv:
        hits = []
        for path in argv:
            hits.extend(scan_path(path))
    else:
        hits = []
        for name, text in files_from_diff():
            hits.extend(scan_text(name, text))
    if hits:
        for name, lineno, kind in hits:
            print(f"LEAK-GATE HIT: {name}:{lineno} pattern={kind} (value not shown)")
        print(f"{len(hits)} hit(s) — relay push ABORTED; rotate/remove then retry")
        return 1
    print("secret-leak-scan: clean (0 hits)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
