"""The wheel ships what the source has: every folder, with its scripts and stylesheets.
Run: py -3 -m unittest discover tests/unit"""
import os
import tomllib
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Packaging(unittest.TestCase):
    def test_every_file_is_shipped(self):
        with open(os.path.join(REPO, "pyproject.toml"), "rb") as f:
            tools = tomllib.load(f)["tool"]["setuptools"]
        self.assertEqual(tools["packages"]["find"]["include"], ["diagonaldiagrams*"])  # every folder, with or without __init__.py
        shipped = {".py"} | {p.lstrip("*") for p in tools["package-data"]["*"]}
        found = {os.path.splitext(name)[1] for r, _, files in os.walk(os.path.join(REPO, "diagonaldiagrams"))
                 if "__pycache__" not in r for name in files}
        self.assertEqual(found - shipped, set(), "add these to [tool.setuptools.package-data] in pyproject.toml")


if __name__ == "__main__":
    unittest.main()
