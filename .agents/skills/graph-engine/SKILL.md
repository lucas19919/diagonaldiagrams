---
name: graph-engine
description: Draw charts, flowcharts, sequence diagrams, architecture maps, database schemas, maps, and math plots as SVG with diagonaldiagrams. One command checks the spec, draws, and audits the layout for collisions. Use for any request to chart, plot, diagram, or visualize data, logic, a codebase, or a schema.
---

# Draw with diagonaldiagrams

Run `diagonaldiagrams`, or `py -3 <path>/graph.py` (Windows) / `python3 <path>/graph.py`. If it isn't
installed, use the `diagonaldiagrams-install` skill.

## Flowcharts, sequences, ER diagrams: Mermaid on stdin

```bash
diagonaldiagrams mermaid - -o flow.svg <<'EOF'
flowchart TD
  A([Ticket arrives]) --> B{Sev1?}
  B -->|yes| C[Page on-call]
  B -->|no| D[Queue it]
EOF
```

It prints one line of JSON:

- `"ok": true`: done, the figure is at `svg`. No text overlaps or spills, and no arrow crosses a box or a
  label, so don't open, screenshot or grep the SVG. `layout` says what stands where; check the content with it.
- `"ok": false`: each error has a `fix`. Change the input and run again. Never edit the SVG.
- `warnings`: it is drawn; act on one only if it matters.

`-->` arrow, `---` line, `-.->` dashed, `==>` or `:::focal` coral, `[(x)]` store, `subgraph` a frame,
`fa:fa-database` an icon. Mermaid's own colors (`style`, `classDef`) are not drawn. In a sequence, `alt` and `loop`
become `[guards]` on their messages, and a note is added to a message in brackets. `stateDiagram-v2`, `mindmap`,
`pie` and `journey` are read too.

## Everything else

`describe` lists the kinds, and `describe KIND` prints a kind's spec, flags and an example.

- `flow`, `arch`, `seq`, `schema`, `iso` (a 3D stack of layers) take JSON: `diagonaldiagrams arch spec.json -o arch.svg`
- `bar data.csv --cat COL --val COL`, `line` and `scatter` with `--x COL --y COL`, `geo` with `--lat COL --lon COL`.
  All take `--title`, `--subtitle`, `--highlight VALUE`; bar, line and scatter take `--group COL`
- `chart KIND FILE` draws the other kinds: sankey, gantt, heatmap, 3D columns, Venn, mind map, math and more

Say where a diagram will be read: `--fit column` for a README, docs page or chat (narrow, any height), `--fit page` for
print, or `--fit slide` (the default).

`--view iso` draws a flow, an arch or a Mermaid flowchart as 3D blocks. `--theme` (ink, print, blueprint, sand, violet),
`--accent COLOR` and `--palette COLORS` recolor any figure. `--fit slide|page|column` sizes it; a chart also takes `--fit 900x500` and `--text-scale 1.3`.

Titles state the finding. Color at most two things coral. Split a figure that a warning calls hard to read.

## After drawing

- `export flow.svg --to png` (or pdf, drawio, excalidraw) needs the `flow.graph.json` that was drawn beside it.
- To change a JSON spec, patch it and draw it again at the same `-o`; `changed` then says what moved:
  `diagonaldiagrams apply spec.json patch.json`, with a patch such as `[{"op": "place", "id": "fix", "row": ["review", "fix"]},
  {"op": "text", "id": "api", "name": "Gateway"}]`. Other operations: `order`, `style`, `add`, `remove`, `move-to-group`.
- `story STORY.json -o story.html` walks through one figure view by view (`describe story`).
