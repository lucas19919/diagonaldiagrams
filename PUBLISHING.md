# Publishing

Each step publishes under your name, so each is yours to run.

1. **Version.** Set the same number in `diagonaldiagrams/__init__.py`, `.claude-plugin/plugin.json`,
   `.mcpb/manifest.json` and `server.json` (twice).
2. **Check.** All three must pass:

   ```bash
   py -3 tests_smoke.py
   py -3 scripts/golden.py
   py -3 scripts/build_site.py
   ```

3. **Merge** the release pull request once CI is green. The site updates from `docs/` on `master`.
4. **Release.** Attach the wheel, the sdist and the desktop bundle:

   ```bash
   py -3 -m build --outdir <somewhere-outside-the-repo>
   py -3 scripts/build_mcpb.py       # writes dist/diagonaldiagrams-X.Y.Z.mcpb
   gh release create vX.Y.Z --target master --title X.Y.Z --notes-file notes.md <wheel> <sdist> dist/*.mcpb
   ```

Publishing the release runs [`publish.yml`](.github/workflows/publish.yml). It uploads to PyPI, then to the MCP
registry, and needs no token. The registry finds the package by the `mcp-name:` line at the bottom of README.md.
