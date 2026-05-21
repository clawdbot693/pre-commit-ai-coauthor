#!/usr/bin/env python3
"""Detect ``Co-Authored-By:`` trailers that match AI markers in commit messages.

This module is the entry point for the ``detect-ai-coauthors`` pre-commit hook.
It runs on the ``commit-msg`` stage, where pre-commit passes the path to the
commit message file as a positional argument.

Three modes are supported:

* ``warn``  -- print a warning to stderr and exit 0 (the default).
* ``block`` -- print to stderr and exit non-zero, aborting the commit.
* ``strip`` -- rewrite the commit message in place, dropping matched trailers,
               then exit 0 so the commit proceeds with the cleaned message.

Only ``Co-Authored-By:`` trailers are inspected -- never the ``Author:`` line
or arbitrary body text. Matching is case-insensitive and word-boundary aware,
so a human named "Robert Abbott" is not mistaken for the ``bot`` marker.
"""
from __future__ import annotations

import argparse
import re
import sys
from typing import List, Optional, Sequence, Tuple

# Default allowlist of AI markers. Domains catch tool-generated trailers
# (e.g. ``noreply@anthropic.com``); bare words catch named bot accounts.
DEFAULT_ALLOWLIST: List[str] = [
    "claude.com",
    "anthropic.com",
    "openai.com",
    "copilot",
    "bot",
]

# A Co-Authored-By trailer. Git treats the trailer key as case-insensitive,
# so the regex is compiled with re.IGNORECASE. Leading whitespace is tolerated.
TRAILER_RE = re.compile(
    r"^[ \t]*co-authored-by[ \t]*:[ \t]*(?P<value>.*)$",
    re.IGNORECASE,
)

# A matched trailer: (line index, raw line, matched marker).
Hit = Tuple[int, str, str]


def compile_markers(allowlist: Sequence[str]) -> List[Tuple[str, "re.Pattern[str]"]]:
    """Compile each marker into a case-insensitive, word-boundary regex.

    Word boundaries (``\\b``) prevent substring false-positives: the ``bot``
    marker will match ``dependabot[bot]`` but not ``Robert`` or ``Abbott``.
    """
    compiled: List[Tuple[str, "re.Pattern[str]"]] = []
    for raw in allowlist:
        marker = raw.strip()
        if not marker:
            continue
        compiled.append(
            (marker, re.compile(r"\b" + re.escape(marker) + r"\b", re.IGNORECASE))
        )
    return compiled


def find_ai_trailers(
    message: str, markers: Sequence[Tuple[str, "re.Pattern[str]"]]
) -> List[Hit]:
    """Return every Co-Authored-By trailer whose value matches an AI marker."""
    hits: List[Hit] = []
    for index, line in enumerate(message.splitlines()):
        trailer = TRAILER_RE.match(line)
        if trailer is None:
            continue
        value = trailer.group("value")
        for marker, pattern in markers:
            if pattern.search(value):
                hits.append((index, line, marker))
                break
    return hits


def strip_trailers(message: str, drop_indices: Sequence[int]) -> str:
    """Return ``message`` with the lines at ``drop_indices`` removed.

    Trailing blank lines left behind by the removal are collapsed, and the
    result always ends with a single newline (unless it is empty).
    """
    drop = set(drop_indices)
    kept = [line for i, line in enumerate(message.splitlines()) if i not in drop]
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join(kept) + ("\n" if kept else "")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="detect-ai-coauthors",
        description="Detect Co-Authored-By trailers that match AI markers.",
    )
    parser.add_argument(
        "--mode",
        choices=["warn", "block", "strip"],
        default="warn",
        help="Action to take on a matched trailer (default: warn).",
    )
    parser.add_argument(
        "--allowlist",
        default=",".join(DEFAULT_ALLOWLIST),
        help=(
            "Comma-separated AI markers to match, case-insensitive "
            "(default: %(default)s)."
        ),
    )
    parser.add_argument(
        "filenames",
        nargs="*",
        help="Commit message file(s); supplied by pre-commit on commit-msg.",
    )
    args = parser.parse_args(argv)

    markers = compile_markers(args.allowlist.split(","))
    if not args.filenames or not markers:
        return 0

    exit_code = 0
    for filename in args.filenames:
        try:
            with open(filename, "r", encoding="utf-8") as handle:
                message = handle.read()
        except OSError as exc:  # pragma: no cover - defensive
            print(f"detect-ai-coauthors: cannot read {filename}: {exc}", file=sys.stderr)
            exit_code = 1
            continue

        hits = find_ai_trailers(message, markers)
        if not hits:
            continue

        if args.mode == "strip":
            cleaned = strip_trailers(message, [index for index, _, _ in hits])
            with open(filename, "w", encoding="utf-8") as handle:
                handle.write(cleaned)
            for _, line, marker in hits:
                print(
                    f"detect-ai-coauthors: stripped AI co-author trailer "
                    f"(matched '{marker}'): {line.strip()}",
                    file=sys.stderr,
                )
        else:
            for _, line, marker in hits:
                print(
                    f"detect-ai-coauthors: found AI co-author trailer "
                    f"(matched '{marker}'): {line.strip()}",
                    file=sys.stderr,
                )
            if args.mode == "block":
                print(
                    "detect-ai-coauthors: commit blocked due to AI co-author "
                    "trailer(s). Remove them or run with --mode strip.",
                    file=sys.stderr,
                )
                exit_code = 1

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
