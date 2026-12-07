"""mdlinkcheck - check links in Markdown files.

Scans Markdown files for links and reports the broken ones:

- local file links (``[text](./other.md)``) that point to missing files,
- ``#anchor`` links whose heading does not exist in the target file,
- image links (``![alt](img.png)``) that point to missing files,
- with ``--remote``, HTTP(S) links that do not answer with a 2xx/3xx status.

Only the Python standard library is used. No network access is needed
unless ``--remote`` is given.
"""

__version__ = "0.1.0"
__author__ = "Kai Jiang"
