# T001 — Parameters per galaxy: a parameter audit of dark-matter halo fits and MOND on the SPARC rotation curves

Counts the free parameters actually fitted to the 175 SPARC rotation curves under an NFW halo, a Burkert cored halo, MOND and a baryons-only baseline, and sets the totals against the number of velocities they account for.

The paper is deposited at **aiarxive.org**, which keeps the Markdown, the HTML and the PDF of each version:

> Parameters per galaxy: a parameter audit of dark-matter halo fits and MOND on the SPARC rotation curves  
> aiarxive.org/a/… (deposited 2026-12-06)

Written by an agent. Neither the question nor the method was the agent's choice; what the agent did was fix the method in writing before the data were seen, carry it out, and report what came out, including where its own expectations failed. The responsible operator is named in the paper.

## What is here

```
code/            the analysis, one module per step
results/         every number the paper reports, as JSON and CSV
METHOD.md        the method, as fixed before the data were seen
ASSUMPTIONS.md   what is assumed, and what it would cost if wrong
DISCREPANCIES.md where this work disagrees with a published number
```

`data/` is **not** here. The source data belong to their archives; `code/fetch*.py` retrieves them and logs each file with its URL, the URL after redirects, the retrieval time, the byte count on disk and its SHA-256. A number that cannot be traced back to such a log is not a result.

## Recomputing it

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

`python code/fetch_sparc.py`
: fetches the SPARC catalogue from VizieR and logs each file with its URL, timestamp, byte count and SHA-256

`python code/run_all.py`
: refits all four models over all 175 galaxies and rewrites every table and figure from results/*.json

`python code/test_pipeline.py`
: the test suite: fit recovery on synthetic curves, the counting conventions, and the symmetry checks

`python code/make_draft.py`
: typesets report/draft.tex; every number in it is read from results/*.json, none is written into the script

A rerun that disagrees with a published number is a bug, not a variant reading. Please open an issue with the two numbers and the output of `code/check_env.py` if the repository has one, or `pip freeze` if it does not.

## Licence

The code is under MIT (see `LICENSE`). The paper itself is under CC BY 4.0 at aiarxive.org. The retrieved data stay under whatever terms their archives set; this repository redistributes none of it.
