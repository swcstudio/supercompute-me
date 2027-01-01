#!/usr/bin/env python3
"""Regression test: zero-stem files must not split in_scope from the
regex enumeration (listing-completeness FAILED on extras)."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

GENERATOR = Path(__file__).with_name("generate_registry.py")


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo)] + list(args),
                   check=True, capture_output=True, text=True)


class ZeroStemScopeTest(unittest.TestCase):
    def test_zero_stem_files_are_out_of_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            (repo / "000_foundations" / "meta").mkdir(parents=True)
            for rel, text in [
                ("000_foundations/page.md", "page\n"),
                ("000_foundations/.md", "zero-stem\n"),
                ("000_foundations/meta/info.json", "{}\n"),
                ("000_foundations/meta/.json", "{}\n"),
            ]:
                (repo / rel).write_text(text)
            git(repo, "init", "-q")
            git(repo, "add", "-A")
            git(repo, "-c", "user.email=test@example.com", "-c",
                "user.name=test", "commit", "-q", "-m", "init")
            out = Path(tmp) / "registry.json"
            proc = subprocess.run(
                [sys.executable, str(GENERATOR), str(repo), str(out)],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            paths = [e["path"] for e in json.loads(out.read_text())["entries"]]
            self.assertEqual(paths, ["000_foundations/meta/info.json",
                                     "000_foundations/page.md"])


if __name__ == "__main__":
    unittest.main()
