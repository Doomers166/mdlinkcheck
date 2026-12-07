# mdlinkcheck

A zero-dependency command line tool that finds broken links in Markdown
files. It is the kind of thing every docs-heavy repository needs and nobody
enjoys doing by hand: rename a file, move a section, and your links quietly
rot. `mdlinkcheck` catches that before your readers do.

- Checks **local file links** (`[guide](./guide.md)`) — reports missing files.
- Checks **`#anchor` links** (`[setup](./guide.md#setup)`) against the
  headings that actually exist, using GitHub-style anchor slugs.
- Checks **image links** (`![logo](img/logo.png)`) the same way.
- Understands **reference-style links** (`[text][ref]`), autolinks
  (`<https://example.com>`) and skips links inside fenced code blocks and
  inline code spans.
- Optionally checks **remote http(s) links** with `--remote`.
- Skips `mailto:`, `tel:` and other non-file schemes.
- Exit code `0` when everything is fine, `1` when broken links are found —
  ready for CI.

Only the Python standard library is used. No installation of third-party
packages is needed, and no network access happens unless you pass `--remote`.

## Install

Requires Python 3.9 or newer.

```bash
pip install .
```

This installs the `mdlinkcheck` command. You can also run it without
installing:

```bash
python -m mdlinkcheck
```

## Usage

Check the current directory (recursively):

```bash
mdlinkcheck
```

Check specific files or directories:

```bash
mdlinkcheck docs/ README.md
```

Also verify remote links (slower, needs network):

```bash
mdlinkcheck --remote docs/
```

Machine-readable output for CI scripts:

```bash
mdlinkcheck --json docs/
```

Example output:

```
docs/guide.md:12: ./old-page.md -> target file does not exist
docs/guide.md:27: #missing-section -> anchor #missing-section not found in this file
FAIL: 2 broken link(s) out of 34 checked in 5 file(s).
```

## Options

| Option | Description |
| --- | --- |
| `paths` | Files or directories to scan (default: `.`) |
| `--remote` | Also check http(s) links (default: local links only) |
| `--timeout SECONDS` | Timeout for remote checks (default: 10) |
| `--json` | Print the result as JSON |
| `--version` | Print the version and exit |

## How it works

1. Every `*.md` / `*.markdown` file under the given paths is collected
   (hidden directories, `.git`, `node_modules` and `__pycache__` are skipped).
2. Links are extracted from the Markdown, ignoring fenced code blocks
   (```` ``` ```` / `~~~`) and inline code spans (`` `code` ``).
3. For a local link, the target file must exist relative to the Markdown
   file that links to it. If the link has an `#anchor`, the target file
   must contain a heading that produces that anchor.
4. Remote links are only fetched when `--remote` is given, with a `HEAD`
   request (falling back to `GET` for servers that reject `HEAD`).

## Demo

The `demo/` folder contains two small files to try it out:

```bash
python -m mdlinkcheck demo/good.md    # exit 0, nothing broken
python -m mdlinkcheck demo/broken.md  # exit 1, 4 broken links reported
```

## Development

Run the tests (Python's built-in `unittest`, no extra dependencies):

```bash
python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
