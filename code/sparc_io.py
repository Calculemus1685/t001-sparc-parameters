#!/usr/bin/env python
"""Parse the retrieved SPARC tables and record their schema (brief §4).

Design rule: this module reads the column names and units *out of the VizieR header*
and writes them to data/metadata.json. It does not carry a hard-coded schema, because
a hard-coded schema silently survives a change in the catalogue and is exactly the
"metadata is the commonest error source here" failure the workspace notes warn about.

It also refuses to hand out mass-model data until the fiducial mass-to-light ratio of
Vdisk/Vbul has been entered into data/fiducial.json from a *read* source. See
ASSUMPTIONS.md A7 and METHOD.md §10.
"""
import json
import os
import re

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "raw")
META = os.path.join(ROOT, "data", "metadata.json")
FIDUCIAL = os.path.join(ROOT, "data", "fiducial.json")

# Counts stated in Lelli, McGaugh & Schombert 2016 (AJ 152, 157). Filled in from the
# paper when it is retrieved; brief §4 requires the comparison, and a mismatch is a
# finding to be written to DISCREPANCIES.md before any fit.
# Read 2026-08-20 from two retrieved sources that agree:
#   Lelli, McGaugh & Schombert 2016 (arXiv:1606.09251), title and Sect. 2: 175 galaxies;
#   CDS ReadMe for J/AJ/152/157, File Summary: table1.dat 175 records, table2.dat 3391.
PAPER_COUNTS = {"n_galaxies": 175, "n_curve_points": 3391}


def parse_vizier_tsv(path):
    """Return (DataFrame, schema dict) from a VizieR ASU-TSV response.

    VizieR TSV format: '#'-prefixed comment lines carrying the column metadata, then a
    line of column names, a line of units, a line of dashes, then data.
    """
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()

    comments = [ln for ln in lines if ln.startswith("#")]
    body = [ln for ln in lines if not ln.startswith("#") and ln.strip() != ""]
    if len(body) < 3:
        raise ValueError(f"{path}: fewer than 3 non-comment lines; response was probably "
                         f"an error page, not a table. First lines: {body[:3]}")

    names = body[0].split("\t")
    units = body[1].split("\t")
    dashes = body[2]
    if not set(dashes.replace("\t", "")) <= {"-"}:
        raise ValueError(f"{path}: expected a dashed separator on line 3, got {dashes!r}. "
                         f"The VizieR format may have changed; do not guess, inspect the file.")

    rows = [ln.split("\t") for ln in body[3:]]
    rows = [r for r in rows if len(r) == len(names)]
    df = pd.DataFrame(rows, columns=names)
    for c in df.columns:
        stripped = df[c].astype(str).str.strip()
        # pandas removed errors="ignore" from to_numeric in 3.0, so the fall-back to the
        # string column is done explicitly rather than delegated to it. Columns that are
        # not wholly numeric (galaxy names, quality flags stored as text) stay as strings.
        try:
            df[c] = pd.to_numeric(stripped, errors="raise")
        except (ValueError, TypeError):
            df[c] = stripped

    # Column descriptions as VizieR states them, so units are recorded, not assumed.
    desc = {}
    for ln in comments:
        m = re.match(r"#\s*Column\s+(\S+)\s*\(([^)]*)\)\s*(.*)", ln)
        if m:
            desc[m.group(1)] = {"unit_from_comment": m.group(2), "description": m.group(3).strip()}

    schema = {
        "file": os.path.relpath(path, ROOT),
        "n_rows": int(len(df)),
        "columns": [
            {"name": n, "unit_from_header": u.strip(), **desc.get(n, {})}
            for n, u in zip(names, units)
        ],
        "n_comment_lines": len(comments),
    }
    return df, schema


def load_tables():
    t1, s1 = parse_vizier_tsv(os.path.join(RAW, "table1_vizier.tsv"))
    t2, s2 = parse_vizier_tsv(os.path.join(RAW, "table2_vizier.tsv"))
    meta_for_counts = {"table1": s1, "table2": s2}

    name_col_1 = find_name_column(meta_for_counts, "table1")
    name_col_2 = find_name_column(meta_for_counts, "table2")
    checks = {
        "table1_rows": int(len(t1)),
        "table1_unique_galaxies": int(t1[name_col_1].nunique()),
        "table2_rows": int(len(t2)),
        "table2_unique_galaxies": int(t2[name_col_2].nunique()),
        "paper_states": PAPER_COUNTS,
        "galaxies_in_table2_missing_from_table1": sorted(
            set(t2[name_col_2]) - set(t1[name_col_1])
        ),
        "galaxies_in_table1_missing_from_table2": sorted(
            set(t1[name_col_1]) - set(t2[name_col_2])
        ),
    }
    agree = {}
    for k, v in PAPER_COUNTS.items():
        if v is None:
            agree[k] = "paper value not yet read; brief §4 comparison OUTSTANDING"
        else:
            got = checks["table1_unique_galaxies"] if k == "n_galaxies" else checks["table2_rows"]
            agree[k] = "agrees" if got == v else f"DISAGREES: catalogue {got}, paper {v}"
    checks["agreement_with_paper"] = agree

    meta = {"table1": s1, "table2": s2, "counts": checks}
    with open(META, "w") as fh:
        json.dump(meta, fh, indent=2)
    return t1, t2, meta


def require_fiducial():
    """Return the fiducial M/L of Vdisk and Vbul, or refuse.

    METHOD §10: the M/L results are not produced with a guessed fiducial.
    """
    if not os.path.exists(FIDUCIAL):
        raise RuntimeError(
            "data/fiducial.json is absent. It must contain the mass-to-light ratio at "
            "which SPARC tabulates Vdisk and Vbul, together with the section of "
            "Lelli et al. 2016 it was read from, e.g.\n"
            '  {"Ydisk_fid": <value>, "Ybul_fid": <value>, "band": "3.6um", '
            '"source": "Lelli+2016 §<n>, retrieved <date>"}\n'
            "METHOD §10 forbids proceeding with a guessed value."
        )
    with open(FIDUCIAL) as fh:
        f = json.load(fh)
    for k in ("Ydisk_fid", "Ybul_fid", "source"):
        if k not in f:
            raise RuntimeError(f"data/fiducial.json lacks {k!r}")
    return f


def find_name_column(meta, table):
    """Resolve the galaxy-name column of `table` ('table1'/'table2') from the header.

    NOT t.columns[0]. VizieR prepends a 'recno' record-number column whenever the query
    asks for all columns (-out.all), so the first column is the row index, not the name.
    Keying galaxies by it produces one "galaxy" per row, silently: every downstream join
    still succeeds, on record numbers, and nothing raises. Found on the first contact
    with the real catalogue; the fabricated catalogue of test_pipeline.py has no recno
    column and so could not expose it (DISCREPANCIES.md D21).

    Resolution order: a column literally named 'Name'; else one whose VizieR description
    identifies it as the galaxy name or identifier; else the first non-numeric column,
    reported as such. Ambiguity raises rather than picking.
    """
    cols = meta[table]["columns"]
    by_name = {c["name"]: c for c in cols}
    if "Name" in by_name:
        return "Name"
    cand = [c["name"] for c in cols
            if "galaxy name" in c.get("description", "").lower()
            or "galaxy identifier" in c.get("description", "").lower()]
    if len(cand) == 1:
        return cand[0]
    if len(cand) > 1:
        raise RuntimeError(f"{table}: several columns look like the galaxy name: {cand}. "
                           "Resolve by hand from data/metadata.json; do not guess.")
    raise RuntimeError(
        f"{table}: no column is named 'Name' and none is described as the galaxy name. "
        f"Columns: {[c['name'] for c in cols]}. Do not fall back to the first column: "
        "with -out.all that is VizieR's record number.")


def galaxy_curves(t2, meta):
    """Split table2 into per-galaxy arrays, resolving column roles by description.

    Roles are matched against the VizieR descriptions rather than assumed positions.
    A role that cannot be resolved raises, rather than defaulting.
    """
    cols = {c["name"]: c for c in meta["table2"]["columns"]}

    def find(*keys):
        for name, c in cols.items():
            hay = (name + " " + c.get("description", "")).lower()
            if all(k.lower() in hay for k in keys):
                return name
        raise RuntimeError(
            f"no table2 column matches {keys!r}. Columns present: {list(cols)}. "
            "Resolve by reading data/metadata.json; do not guess."
        )

    role = {
        "name": find_name_column(meta, "table2"),
        "R": find("rad"),
        "Vobs": find("vobs"),
        "eV": find("e_vobs"),
        "Vgas": find("vgas"),
        "Vdisk": find("vdisk"),
        "Vbul": find("vbul"),
        # Surface-brightness profiles. Needed to split the total 3.6um luminosity of
        # table1 into disc and bulge light, which the abundance-matching comparison
        # requires and which table1 alone cannot supply (DISCREPANCIES.md D19).
        "SBdisk": find("sbdisk"),
        "SBbul": find("sbbul"),
    }
    out = {}
    for gname, grp in t2.groupby(role["name"]):
        grp = grp.sort_values(role["R"])
        out[gname] = {k: np.asarray(grp[v], dtype=float) for k, v in role.items() if k != "name"}
    return out, role


if __name__ == "__main__":
    t1, t2, meta = load_tables()
    print(json.dumps(meta["counts"], indent=2))
    print(f"\nwritten: {META}")
