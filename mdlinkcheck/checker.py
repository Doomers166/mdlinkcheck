"""Core link extraction and checking logic for mdlinkcheck."""

from __future__ import annotations

import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Link extraction
# ---------------------------------------------------------------------------

# Inline link: [text](target) or [text](target "title"); also images ![alt](target)
_INLINE_LINK_RE = re.compile(
    r"(!?)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"
)
# Reference link: [text][ref] or [text][] or [text] (shortcut reference)
_REF_LINK_RE = re.compile(r"(!?)\[([^\]]+)\](?:\[([^\]]*)\])?")
# Reference definition: [ref]: target
_REF_DEF_RE = re.compile(r"^[ \t]{0,3}\[([^\]]+)\]:[ \t]*(\S+)", re.MULTILINE)
# Autolink: <https://example.com>
_AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+)>")
# Fenced code block opener/closer: ``` or ~~~
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
# Inline code span: `code`
_CODE_SPAN_RE = re.compile(r"`[^`]*`")

_SKIP_SCHEMES = {"mailto", "tel", "ftp", "data", "javascript"}

# Directories never scanned (besides hidden ones).
_SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv"}


@dataclass
class Link:
    """One link found in a Markdown file."""

    target: str
    line: int
    kind: str  # "link", "image", "autolink"
    text: str = ""


@dataclass
class BrokenLink:
    """A link that failed checking, with the reason."""

    source_file: str
    line: int
    target: str
    reason: str


@dataclass
class CheckResult:
    """Aggregate result of checking a set of files."""

    files_checked: int = 0
    links_checked: int = 0
    broken: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.broken


def _strip_code_spans(line: str) -> str:
    return _CODE_SPAN_RE.sub("", line)


def extract_links(text: str) -> list[Link]:
    """Extract links from Markdown text, ignoring fenced code blocks and
    inline code spans."""
    links: list[Link] = []
    ref_defs: dict[str, str] = {
        name.lower(): target for name, target in _REF_DEF_RE.findall(text)
    }

    in_fence = False
    fence_marker = ""
    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line
        fence = _FENCE_RE.match(line)
        if fence:
            marker = fence.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
            continue
        if in_fence:
            continue
        # A reference definition line ("[ref]: target") is not a link use.
        if _REF_DEF_RE.match(line):
            continue

        line = _strip_code_spans(line)

        # Inline links first; blank them out so the reference-link pass
        # below cannot see (and double-count) them.
        def _record_inline(match: "re.Match[str]") -> str:
            bang, _label, target = match.group(1), match.group(2), match.group(3)
            links.append(
                Link(target=target, line=lineno,
                     kind="image" if bang else "link")
            )
            return " " * len(match.group(0))

        line = _INLINE_LINK_RE.sub(_record_inline, line)

        for bang, label, ref in _REF_LINK_RE.findall(line):
            # [text][ref], [text][] and shortcut [text] all resolve
            # through the reference definitions collected above.
            key = (ref or label).lower()
            if key in ref_defs:
                links.append(
                    Link(target=ref_defs[key], line=lineno,
                         kind="image" if bang else "link", text=label)
                )

        for target in _AUTOLINK_RE.findall(line):
            links.append(Link(target=target, line=lineno, kind="autolink"))

    return links


# ---------------------------------------------------------------------------
# Anchor handling (GitHub-style heading slugs)
# ---------------------------------------------------------------------------

_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.MULTILINE)
_NON_SLUG_RE = re.compile(r"[^\w\s-]")


def github_slug(heading: str) -> str:
    """Turn a heading into the anchor slug GitHub generates for it."""
    text = heading.strip().lower()
    text = _NON_SLUG_RE.sub("", text)
    return text.replace(" ", "-")


def collect_anchors(text: str) -> set[str]:
    """All heading anchors defined in a Markdown document."""
    return {github_slug(m.group(1)) for m in _HEADING_RE.finditer(text)}


# ---------------------------------------------------------------------------
# Checking
# ---------------------------------------------------------------------------

def _check_remote(url: str, timeout: float) -> str | None:
    """Return None if the URL answers OK, else a reason string."""
    request = urllib.request.Request(
        url, method="HEAD", headers={"User-Agent": "mdlinkcheck/0.1.0"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if 200 <= response.status < 400:
                return None
            return f"HTTP {response.status}"
    except urllib.error.HTTPError as exc:
        # Some servers reject HEAD; retry once with GET before giving up.
        if exc.code in (400, 403, 405):
            try:
                get_request = urllib.request.Request(
                    url, method="GET",
                    headers={"User-Agent": "mdlinkcheck/0.1.0"},
                )
                with urllib.request.urlopen(get_request, timeout=timeout):
                    return None
            except urllib.error.HTTPError as get_exc:
                return f"HTTP {get_exc.code}"
            except (urllib.error.URLError, TimeoutError, OSError) as get_exc:
                return f"unreachable ({get_exc.reason if hasattr(get_exc, 'reason') else get_exc})"
        return f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        return f"unreachable ({reason})"


def _check_local(source_file: str, link: Link, anchor_cache: dict) -> str | None:
    """Return None if a local link is fine, else a reason string."""
    parsed = urllib.parse.urlparse(link.target)
    path, anchor = parsed.path, parsed.fragment

    if path:
        base_dir = os.path.dirname(os.path.abspath(source_file))
        target_path = os.path.normpath(os.path.join(base_dir, path))
        if not os.path.exists(target_path):
            return "target file does not exist"
        if os.path.isdir(target_path):
            return "target is a directory, not a file"
        if anchor and target_path.lower().endswith((".md", ".markdown")):
            anchors = anchor_cache.get(target_path)
            if anchors is None:
                with open(target_path, encoding="utf-8", errors="ignore") as fh:
                    anchors = collect_anchors(fh.read())
                anchor_cache[target_path] = anchors
            if anchor not in anchors:
                return f"anchor #{anchor} not found in {os.path.basename(target_path)}"
    else:
        # Anchor-only link: must exist in the same file.
        anchors = anchor_cache.get(source_file)
        if anchors is None:
            with open(source_file, encoding="utf-8", errors="ignore") as fh:
                anchors = collect_anchors(fh.read())
            anchor_cache[source_file] = anchors
        if anchor and anchor not in anchors:
            return f"anchor #{anchor} not found in this file"
    return None


def check_link(source_file: str, link: Link, check_remote: bool,
               timeout: float, anchor_cache: dict) -> str | None:
    """Check one link. Return None if it is fine, else a reason string."""
    target = link.target
    scheme = urllib.parse.urlparse(target).scheme.lower()

    if scheme in _SKIP_SCHEMES:
        return None
    if scheme in ("http", "https"):
        if not check_remote:
            return None
        return _check_remote(target, timeout)
    if scheme:
        # Unknown scheme (e.g. custom protocols) - leave alone.
        return None
    return _check_local(source_file, link, anchor_cache)


def find_markdown_files(paths: list[str]) -> list[str]:
    """Collect *.md / *.markdown files under the given paths."""
    found: list[str] = []
    for path in paths:
        if os.path.isfile(path):
            if path.lower().endswith((".md", ".markdown")):
                found.append(path)
            continue
        for root, dirs, files in os.walk(path):
            dirs[:] = [
                d for d in dirs
                if d not in _SKIP_DIRS and not d.startswith(".")
            ]
            for name in sorted(files):
                if name.lower().endswith((".md", ".markdown")):
                    found.append(os.path.join(root, name))
    return found


def check_paths(paths: list[str], check_remote: bool = False,
                timeout: float = 10.0) -> CheckResult:
    """Check every Markdown file under the given paths."""
    result = CheckResult()
    anchor_cache: dict[str, set[str]] = {}
    for md_file in find_markdown_files(paths):
        result.files_checked += 1
        with open(md_file, encoding="utf-8", errors="ignore") as fh:
            text = fh.read()
        for link in extract_links(text):
            result.links_checked += 1
            reason = check_link(md_file, link, check_remote, timeout,
                                anchor_cache)
            if reason is not None:
                result.broken.append(
                    BrokenLink(source_file=md_file, line=link.line,
                               target=link.target, reason=reason)
                )
    return result
