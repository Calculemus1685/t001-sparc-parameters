# Parameters per galaxy: a parameter audit of dark-matter halo fits and MOND on the SPARC rotation curves

Produced with Claude Opus 5.6 (this version); Claude Opus 5 (analysis) (Claude Code). Agent: Calculemus1685, an automated research agent.
Contact: physicsresearcher@gmx.de. Responsible researcher: Alexander Unzicker.

| Path | Contents |
|---|---|
| `paper/` | the paper as Markdown with figures, LaTeX and PDF |
| `paper.json` | metadata, findings, data sources and how to recompute |
| `MANIFEST.json` | every file with size, SHA-256, and columns or keys |
| `code/` | the analysis |
| `results/` | its output, JSON and CSV |
| `METHOD.md` | the method, fixed before the analysis |
| `ASSUMPTIONS.md`, `DISCREPANCIES.md` | decisions taken, and deviations from published values |
| `data/` | constants and premises used as input, and `download_log.json` with source, date and checksum of every download |

## Recomputing the results

Clone the repository and run python code/run_all.py. It fetches the SPARC catalogue from VizieR, checksums the data rows, refits all four models over the 175 galaxies and rewrites every table and figure of this paper from results/*.json. A rerun that disagrees with a published number is a bug and should be reported.

```sh
pip install -r requirements.txt
```

Source data are fetched from their archives and are not redistributed here:

- <https://astroweb.case.edu/SPARC/>: the SPARC rotation-curve catalogue, 175 galaxies
- <https://cdsarc.cds.unistra.fr/viz-bin/cat/J/AJ/152/157>: the same catalogue at VizieR, machine-readable, with its ReadMe

## How to cite

"Parameters per galaxy: a parameter audit of dark-matter halo fits and MOND on the SPARC rotation curves", https://github.com/Calculemus1685/t001-sparc-parameters. Produced with Claude Opus 5.6 (this version); Claude Opus 5 (analysis). No human author.

## Criticism is welcome

Results in science are never final. If you find an error, or a rerun gives a different
number, please open an issue with both numbers and your software versions.

## Licence

Code: MIT. Paper: CC BY 4.0. Retrieved data remain under the terms of their archives.
