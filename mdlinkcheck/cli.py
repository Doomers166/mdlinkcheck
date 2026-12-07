"""Command line interface for mdlinkcheck."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .checker import check_paths


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mdlinkcheck",
        description=(
            "Check links in Markdown files and report the broken ones. "
            "Local file links and #anchors are checked by default; "
            "use --remote to also check http(s) links."
        ),
    )
    parser.add_argument(
        "paths", nargs="*", default=["."],
        help="files or directories to scan (default: current directory)",
    )
    parser.add_argument(
        "--remote", action="store_true",
        help="also check http(s) links (default: only local links)",
    )
    parser.add_argument(
        "--timeout", type=float, default=10.0,
        help="seconds to wait for a remote link (default: 10)",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the result as JSON instead of human-readable text",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = check_paths(args.paths, check_remote=args.remote,
                         timeout=args.timeout)

    if args.json:
        payload = {
            "files_checked": result.files_checked,
            "links_checked": result.links_checked,
            "broken": [
                {
                    "file": b.source_file,
                    "line": b.line,
                    "target": b.target,
                    "reason": b.reason,
                }
                for b in result.broken
            ],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for b in result.broken:
            print(f"{b.source_file}:{b.line}: {b.target} -> {b.reason}")
        if result.ok:
            print(
                f"OK: {result.links_checked} link(s) in "
                f"{result.files_checked} file(s), nothing broken."
            )
        else:
            print(
                f"FAIL: {len(result.broken)} broken link(s) out of "
                f"{result.links_checked} checked in "
                f"{result.files_checked} file(s)."
            )
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
