# Quality benchmark

Blind pairs: diagonaldiagrams 0.8.0 against Pele 1.6.0 and mermaid-cli 12.0.0, all at their defaults, on 2026-10-19.
The results are in [`../README.md`](../README.md#quality).

**Verdicts.** Every one, with the judge's reasons, one row per pair, order, judge and question. `dd_won` is 1 when
diagonaldiagrams was picked.

- [`judgments/all.csv`](judgments/all.csv): the first run, 496 judgments. The slide numbers come from here.
- [`runs/fit-column/judgments/all.csv`](runs/fit-column/judgments/all.csv): the column again, drawn with `--fit column`,
  248 judgments. The column numbers for flows, sequences and database diagrams.
- [`runs/fit-column-fanout/judgments/all.csv`](runs/fit-column-fanout/judgments/all.csv): the architecture pairs once
  more, after a layout fix, 32 judgments. The column numbers for architecture.

**Figures.** 62 pairs of three sorts:

- **A:** what an agent drew with each tool in the token benchmark, at 5, 11, 20 and 40 steps.
- **L:** one Mermaid source in [`sources/`](sources) drawn by all three tools.
- **N:** our own JSON specs, against the Mermaid translation drawn by the others.

Each is placed on a 1600 x 900 slide and in a 700 px column.

**Judges.** Claude Sonnet and Claude Opus, fresh for every batch, given images under blind names and
[`judge_prompt.md`](judge_prompt.md). Both orders were judged, by different batches; they agree in 91% of cases.

**Caveats.** The judges are vision models, and diagonaldiagrams' look can be recognised across pairs. No person has
checked the verdicts. The translations were written for this benchmark. In Obsidian, Pele takes the vault's theme, which
would change its looks.

## Rerun

Set up the other tools as [`../tokens/README.md`](../tokens/README.md) says. Each script's first lines give its arguments.

1. `render.py` draws the figures, and `raster.py` places them as PNGs.
2. `pairs.py` deals them into batches under blind names, and `prompts.py` writes each judge's instructions.
3. `tally.py` unblinds the verdicts into `judgments/all.csv`.
4. `sheet.py` builds a page of every pair, for a person to check.
