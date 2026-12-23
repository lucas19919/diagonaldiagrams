# diagonaldiagrams

[![PyPI](https://img.shields.io/pypi/v/diagonaldiagrams)](https://pypi.org/project/diagonaldiagrams/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/lucas19919/diagonaldiagrams/blob/master/LICENSE)

diagonaldiagrams is a Python library and MCP server that lets an AI agent draw diagrams and charts as SVG, and check them for overlapping text, arrows through boxes and text that spills, before showing them.

![An architecture diagram drawn by diagonaldiagrams, with one chat request traced through an AI agent platform](https://lucas19919.github.io/diagonaldiagrams/showcase/hero.gif)

**[Site and gallery](https://lucas19919.github.io/diagonaldiagrams/)** · **[Install](#install)** · **[Benchmarks](https://github.com/lucas19919/diagonaldiagrams/tree/master/bench)**

## How it works

1. **Describe.** The agent writes a short description of the figure, in Mermaid, JSON or CSV.
2. **Draw.** diagonaldiagrams lays it out and saves an SVG.
3. **Check.** It audits the drawing and prints one line of JSON: all clear, or what is wrong and how to fix it. The agent reads that line instead of a screenshot.

```text
$ diagonaldiagrams mermaid flow.mmd -o flow.svg
{"ok": true, "svg": "flow.svg", "layout": ["rows 1-3: Start / Ready? (decision) / Done"]}
```

When `ok` is `false`, each error comes with a `fix`.

## Gallery

| ![Services as 3D blocks, taller and darker with more requests a second](https://lucas19919.github.io/diagonaldiagrams/gallery/load.svg) | ![Sales by region and quarter as 3D columns](https://lucas19919.github.io/diagonaldiagrams/gallery/sales.svg) |
| --- | --- |
| ![A line chart of monthly signups for three products](https://lucas19919.github.io/diagonaldiagrams/gallery/signups.svg) | ![A sequence diagram of one checkout request](https://lucas19919.github.io/diagonaldiagrams/gallery/sequence.svg) |
| ![Four database tables and their relations](https://lucas19919.github.io/diagonaldiagrams/gallery/data-model.svg) | ![A mind map of a product launch](https://lucas19919.github.io/diagonaldiagrams/gallery/launch.svg) |

## Install

Needs Python 3.11 or newer.

**Command line**

```bash
pip install diagonaldiagrams
```

**MCP** (Cursor, Claude Desktop and other MCP apps). Add this to the app's MCP settings; it needs [uv](https://docs.astral.sh/uv/). The server is in the [official MCP registry](https://registry.modelcontextprotocol.io) as `io.github.lucas19919/diagonaldiagrams`.

```json
{
  "mcpServers": {
    "diagonaldiagrams": { "command": "uvx", "args": ["diagonaldiagrams", "mcp"] }
  }
}
```

Claude Desktop can also open the `.mcpb` file from the [latest release](https://github.com/lucas19919/diagonaldiagrams/releases/latest).

**Claude Code**

```text
/plugin marketplace add lucas19919/diagonaldiagrams
/plugin install diagonaldiagrams@diagonaldiagrams
```

**Any other agent:** tell it `Install diagonaldiagrams from https://github.com/lucas19919/diagonaldiagrams`. It follows the [install skill](https://github.com/lucas19919/diagonaldiagrams/blob/master/.agents/skills/diagonaldiagrams-install/SKILL.md), then draws with the [drawing skill](https://github.com/lucas19919/diagonaldiagrams/blob/master/.agents/skills/graph-engine/SKILL.md). The short version for models is [`llms.txt`](https://github.com/lucas19919/diagonaldiagrams/blob/master/llms.txt).

## What it draws

| Command | Input | Draws |
| --- | --- | --- |
| `mermaid` | `flowchart`, `stateDiagram`, `sequenceDiagram`, `erDiagram`, `mindmap`, `pie`, `journey` | The figure Mermaid would, laid out and checked here |
| `flow`, `arch`, `seq`, `schema` | JSON | Steps, services, messages, tables |
| `iso` | JSON | A layer stack in isometric 3D, with links between layers |
| `bar`, `line`, `scatter` | CSV | A comparison, a trend, a relationship |
| `geo` | CSV or GeoJSON | Places on a built-in coastline |
| `chart <kind>` | CSV or JSON | 42 more: pie, heatmap, sankey, gantt, 3D columns, Venn, mind map, math and others |

`diagonaldiagrams describe <type>` shows how to write any of them, with an example.

### Make it yours

| Option | What it does |
| --- | --- |
| `--theme` | `editorial`, `ink`, `print`, `blueprint`, `sand` or `violet` |
| `--accent "#7c3aed"`, `--palette` | Your colors |
| `--font` | A font name or file; the layout is measured with it |
| `--fit` | `slide`, `page` or `column`. Charts also take pixels: `900x500` |
| `--text-scale 1.3` | Larger text in a chart |
| `--view iso` | A flow, an architecture or a Mermaid flowchart as 3D blocks |
| `--style brand.json` | A whole stylesheet for diagrams: borders, gradients, shadows, rules |

### After drawing

- `export` writes PNG, PDF, draw.io or Excalidraw.
- `apply` edits a spec with a small patch, so an agent need not write it again.
- `story` turns one figure into an animated page, and `--gif` films it (needs ffmpeg).

## How it compares

Version 0.8.0 against [Mermaid CLI](https://github.com/mermaid-js/mermaid-cli) and [Pele](https://pele.run), measured on 2026-10-19.

| | diagonaldiagrams | Pele | Mermaid CLI |
| --- | ---: | ---: | ---: |
| Time, 20-step flowchart | 152 ms | **101 ms** | 2,340 ms |
| Agent's tokens, 20 steps | 5.1k | **1.3k** | 4.0k |
| Agent's tokens, 40 steps | 6.4k | **6.3k** | 15.4k |
| Ours judged clearer, on a slide | | 85% of pairs | 97% of pairs |

- **Where it wins:** clear figures on slides, and a cost that stays about the same as they grow.
- **Where it loses:** small flowcharts cost fewer tokens elsewhere. In a narrow column it lost most database diagrams and the architecture translated from Mermaid.
- **How far to trust it:** two runs a size, and the judges were two Claude models, not people.

Every table, the method and the scripts are in [`bench/`](https://github.com/lucas19919/diagonaldiagrams/tree/master/bench).

## Develop

```bash
python -m unittest discover tests/unit   # unit tests
python tests_smoke.py                    # the command-line contract
python scripts/golden.py                 # the reference figures, byte for byte
```

How the engine is put together: [`docs/ARCHITECTURE.md`](https://github.com/lucas19919/diagonaldiagrams/blob/master/docs/ARCHITECTURE.md). How releases are made: [`PUBLISHING.md`](https://github.com/lucas19919/diagonaldiagrams/blob/master/PUBLISHING.md).

## License

MIT. See [LICENSE](https://github.com/lucas19919/diagonaldiagrams/blob/master/LICENSE).

<!-- mcp-name: io.github.lucas19919/diagonaldiagrams -->
