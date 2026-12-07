"""Tests for mdlinkcheck."""

import os
import tempfile
import unittest

from mdlinkcheck.checker import (
    check_paths,
    collect_anchors,
    extract_links,
    github_slug,
)


class TestSlug(unittest.TestCase):
    def test_github_slug(self):
        self.assertEqual(github_slug("Hello World"), "hello-world")
        self.assertEqual(github_slug("Getting Started!"), "getting-started")
        self.assertEqual(github_slug("API & Reference"), "api--reference")
        self.assertEqual(github_slug("  Trim Me  "), "trim-me")

    def test_collect_anchors(self):
        text = "# Title\n\n## Getting Started\n\n### API & Reference\n"
        self.assertEqual(
            collect_anchors(text), {"title", "getting-started", "api--reference"}
        )


class TestExtractLinks(unittest.TestCase):
    def test_inline_and_image_links(self):
        text = (
            "See [the guide](./guide.md) and ![logo](img/logo.png).\n"
            "Remote: [site](https://example.com).\n"
        )
        links = extract_links(text)
        self.assertEqual(
            [(l.target, l.kind) for l in links],
            [("./guide.md", "link"), ("img/logo.png", "image"),
             ("https://example.com", "link")],
        )

    def test_reference_links(self):
        text = (
            "See [the guide][guide] and [shortcut].\n\n"
            "[guide]: ./guide.md\n"
            "[shortcut]: ./other.md\n"
        )
        links = extract_links(text)
        self.assertEqual(
            [l.target for l in links], ["./guide.md", "./other.md"]
        )

    def test_code_is_ignored(self):
        text = (
            "```\n[not a link](./nope.md)\n```\n"
            "Inline `code [also not](./nope.md)` is ignored.\n"
            "But [this one](./real.md) counts.\n"
        )
        links = extract_links(text)
        self.assertEqual([l.target for l in links], ["./real.md"])

    def test_autolink(self):
        links = extract_links("Visit <https://example.com> today.\n")
        self.assertEqual(
            [(l.target, l.kind) for l in links],
            [("https://example.com", "autolink")],
        )


class TestCheckPaths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name, content):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def test_all_good(self):
        self._write("guide.md", "# Guide\n\n## Setup\n")
        self._write(
            "index.md",
            "# Home\n\n[guide](./guide.md#setup) and [anchor](#home).\n",
        )
        result = check_paths([self.root])
        self.assertTrue(result.ok)
        self.assertEqual(result.files_checked, 2)
        self.assertEqual(result.links_checked, 2)

    def test_broken_file_and_anchor(self):
        self._write(
            "index.md",
            "# Home\n\n[missing](./gone.md) and [bad anchor](#nope).\n",
        )
        result = check_paths([self.root])
        self.assertFalse(result.ok)
        self.assertEqual(len(result.broken), 2)
        reasons = {b.target: b.reason for b in result.broken}
        self.assertIn("target file does not exist", reasons["./gone.md"])
        self.assertIn("not found in this file", reasons["#nope"])

    def test_broken_anchor_in_other_file(self):
        self._write("guide.md", "# Guide\n\n## Setup\n")
        self._write("index.md", "[guide](./guide.md#missing-section)\n")
        result = check_paths([self.root])
        self.assertEqual(len(result.broken), 1)
        self.assertIn("anchor #missing-section not found",
                      result.broken[0].reason)

    def test_mailto_and_remote_skipped_by_default(self):
        self._write(
            "index.md",
            "[mail](mailto:a@b.com) and [web](https://example.com).\n",
        )
        result = check_paths([self.root])
        self.assertTrue(result.ok)
        self.assertEqual(result.links_checked, 2)


if __name__ == "__main__":
    unittest.main()
