#!/usr/bin/env python
"""Brief §6: the parameter audit itself, assembled as JSON for the draft generator.

Deliverables 1-4 are built here; deliverable 5 (the effective count) is computed in
effective.py and attached. Nothing in this module fits anything -- it reads the fit
results and the counts and arranges them. Keeping the arrangement separate from the
fitting is what lets the audit be re-tabulated under a different convention without
re-running a single fit (ASSUMPTIONS.md A1's consequence clause).
"""
import os

import numpy as np

import counting
import external_constants as ext
import fitting
import models

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# Deliverable 1. Transcribed from METHOD.md §1, which was written before the data were
# seen. The shared assumptions are listed once and apply to every model identically.
SHARED_ASSUMPTIONS = [
    "Newtonian gravity in the weak field, or its MOND modification per model.",
    "Circular, coplanar, axisymmetric orbits in a thin disc.",
    "The SPARC decomposition of the observed curve into Vgas, Vdisk, Vbul.",
    "The SPARC distances and inclinations as catalogue values (Run A); floated under "
    "the catalogue's own quoted errors in Run B.",
    "The quoted velocity errors as the error model, with no added systematic floor.",
]

BOUNDARY_NOTE = (
    "These five are held identically fixed across all four models, so they cannot shift "
    "the comparison between them -- though they can shift every model's absolute fit "
    "quality together. One asymmetry is recorded rather than discovered later: the three "
    "non-null models are compared on a decomposition (Vdisk, Vbul) produced under "
    "Newtonian assumptions in a photometric pipeline. This is not a defect of SPARC, "
    "whose decomposition is photometric rather than dynamical, but it is a shared "
    "assumption and it is not neutral ground between MOND and the halo models in the way "
    "a naive reading suggests."
)

FRAMEWORK_BOUNDARY = {
    "baryons": "Counted: the stellar mass-to-light ratios alone. Assumed and not counted: "
               "that the tabulated baryonic components are the whole mass. The null "
               "baseline of brief §1(iv), included because a comparison without a floor "
               "has no scale.",
    "nfw": "Counted: the two halo parameters (V200, c) and the mass-to-light ratios. "
           "Assumed and not counted: the NFW functional form itself, the virial "
           "definition r200 = V200/(10 H0), and the value of H0 -- which is a "
           "cosmological input to a halo fit and is listed in the parameter table as a "
           "fixed value with its source rather than hidden in the code.",
    "burkert": "Counted: the two halo parameters (rho0, r_core) and the mass-to-light "
               "ratios. Assumed and not counted: the Burkert functional form. Chosen "
               "over the pseudo-isothermal sphere per ASSUMPTIONS.md A3, with that profile "
               "run as a declared robustness variant.",
    "piso": "As Burkert. Recorded separately because its enclosed mass diverges, so any "
            "total halo mass quoted for it would depend on a truncation radius that is "
            "not fitted and would be an undeclared parameter. None is quoted.",
    "mond": "Counted: the mass-to-light ratios, plus a0 under whichever of METHOD §2's "
            "three treatments is in force (M-1 fixed, M-2 one value sample-wide, M-3 one "
            "per galaxy). Assumed and not counted as a continuous parameter, but recorded "
            "as a discrete framework degree of freedom: the choice of interpolating "
            "function (ASSUMPTIONS.md A4).",
}


def parameter_table(model, run, a0_mode, has_bulge_example=True):
    """Deliverable 2: symbol, role, fitted or fixed, and the source of every fixed value
    and every bound. Read from fitting.param_spec so it cannot disagree with the fit."""
    fit_a0 = (model == "mond" and a0_mode == "per_galaxy")
    rows = []
    for p in fitting.param_spec(model, has_bulge_example, run, fit_a0=fit_a0):
        rows.append({
            "symbol": p["name"],
            "role": p["role"],
            "status": "fitted",
            "per": "galaxy",
            "bound": (f'[{p["lo"]}, {p["hi"]}]' if "lo" in p else "Gaussian prior"),
            "bound_source": p["source"],
        })
    # Fixed quantities that carry a value and must therefore appear in the table.
    if model == "nfw":
        rows.append(_fixed_row("H0", "Hubble constant; enters only through "
                                     "r200 = V200/(10 H0)"))
    if model == "mond":
        if a0_mode == "fixed":
            rows.append(_fixed_row(
                "a0",
                "MOND acceleration scale, held at the literature value (run M-1). That "
                "value is a mean over nine galaxies with a quoted galaxy-to-galaxy "
                "dispersion of 22 per cent (0.09 dex), and it was derived under the "
                "standard interpolating function, not the simple one used here"))
        elif a0_mode == "shared":
            rows.append({"symbol": "a0", "role": "MOND acceleration scale, one value "
                                                 "shared sample-wide (run M-2)",
                         "status": "fitted", "per": "sample",
                         "bound": f'[{fitting.BOUNDS["a0"]["lo"]}, {fitting.BOUNDS["a0"]["hi"]}]',
                         "bound_source": fitting.BOUNDS["a0"]["source"]})
        rows.append({"symbol": "nu", "role": "interpolating function",
                     "status": "discrete framework choice, not a fitted parameter",
                     "per": "framework", "bound": "one of "
                     + ", ".join(sorted(models.NU_FUNCTIONS)),
                     "bound_source": "not fitted; the three are run separately and the "
                                     "spread across them is reported, since a framework "
                                     "that needs a particular member of a function family "
                                     "has spent freedom a naive count does not show"})
    rows.append({"symbol": "Ydisk_fid, Ybul_fid", "role": "the fiducial mass-to-light "
                 "ratios at which SPARC tabulates Vdisk and Vbul",
                 "status": "fixed", "per": "catalogue",
                 "bound": "-", "bound_source": "read from Lelli et al. 2016; the "
                                               "analysis refuses to run without it rather "
                                               "than assuming a value"})
    return rows


def _fixed_row(name, role):
    try:
        rec = ext.require(name)
        src = f'{rec["source"]} ({rec.get("doi","no doi")}), retrieved {rec["retrieved"]}'
        val = rec["value"]
        unit = rec["unit"]
    except ext.ConstantMissing:
        src, val, unit = "NOT RETRIEVED -- analysis refuses to run", None, None
    return {"symbol": name, "role": role, "status": "fixed", "per": "all galaxies",
            "value": val, "unit": unit, "bound": "-", "bound_source": src}


def counts_block(curves, galmeta, meta, models_and_modes, runs=("A", "B")):
    """Deliverables 3 and 4: N under both conventions, P as a range, and the field's own
    count printed beside mine with the difference attributed to a named cause."""
    N = counting.count_N(curves, galmeta, meta)
    n_gal = N["n_galaxies"]
    n_bulge = sum(1 for c in curves.values()
                  if np.any(np.asarray(c["Vbul"], float) != 0.0))

    table = []
    for model, a0_mode in models_and_modes:
        for run in runs:
            P = counting.count_P(model, curves, galmeta, run=run, a0_mode=a0_mode)
            field = counting.field_convention_count(model, n_gal, n_bulge)
            table.append({
                "model": model, "run": run, "a0_mode": a0_mode,
                "P_total_this_audit": P["P_total"],
                "P_per_galaxy_range": P["P_per_galaxy_range"],
                "P_shared_sample_wide": P["P_shared_sample_wide"],
                "P_total_field_convention": field["P_total"],
                "field_convention_statement": field["statement"],
                "why_the_counts_differ": field["differences_from_this_audit"],
                "N1": N["N1_total"], "N2": N["N2_total"],
                "N1_over_P": counting.ratios(P["P_total"], N["N1_total"]),
                "N2_over_P": counting.ratios(P["P_total"], N["N2_total"]),
            })
    return {"N": N, "n_galaxies": n_gal, "n_galaxies_with_bulge": n_bulge,
            "table": table,
            "note": ("P is summed over galaxies rather than multiplied by the sample "
                     "size, because whether a bulge M/L exists is a property of the "
                     "galaxy, not of the model. The bulge-galaxy count is given so the "
                     "total can be checked by hand.")}


def fit_summary(result):
    """Per-model fit quality in the bands fixed by ASSUMPTIONS.md A6 before residuals were
    seen. The headline is the fraction of the sample in each band, not the sample mean,
    because a mean is dominated by the handful of bright, densely-sampled spirals with
    the smallest quoted errors."""
    ok = [f for f in result["fits"] if f["status"] == "ok"]
    if not ok:
        return {"model": result["model"], "run": result["run"], "n": 0,
                "status": "no successful fits"}
    red = np.array([f["chi2_reduced"] for f in ok])
    bands = {b: float(np.mean([f["band"] == b for f in ok]))
             for b in ("acceptable", "marginal", "unacceptable")}
    return {
        "model": result["model"], "run": result["run"],
        # A string, not the raw boolean: assemble() keys the parameter tables on this and
        # parameter_table() dispatches on the literals 'fixed' / 'shared' / 'per_galaxy'.
        # Passing True through would silently produce a MOND table with no a0 row at all.
        "a0_mode": "per_galaxy" if result.get("fit_a0_per_galaxy") else "fixed",
        "n": len(ok),
        "n_skipped": len(result["skipped"]),
        "skipped_reasons": sorted({s["reason"] for s in result["skipped"]}),
        "band_fractions": bands,
        "median_chi2_reduced": float(np.median(red)),
        "p16_chi2_reduced": float(np.percentile(red, 16)),
        "p84_chi2_reduced": float(np.percentile(red, 84)),
        "AIC_total": float(sum(f["AIC"] for f in ok)),
        "BIC_total": float(sum(f["BIC"] for f in ok)),
        "fraction_any_param_at_bound": float(np.mean([any(f["at_bound"].values()) for f in ok])),
        "fraction_multistart_mattered": float(np.mean([f["n_starts_better_than_first"] > 0
                                                       for f in ok])),
        "total_points_with_negative_vsq": int(sum(f["n_points_negative_vsq"] for f in ok)),
        "total_points_nonpositive_gbar": int(sum(f["n_points_nonpositive_gbar"] for f in ok)),
        "caveat": ("No systematic error floor is added (METHOD §3). Quoted SPARC errors "
                   "generally omit non-circular motions, so every reduced chi2 here is "
                   "expected to be too large in absolute terms, for every model alike. "
                   "The bands are therefore read as a relative ranking across models on "
                   "identical data, not as an absolute goodness-of-fit statement."),
    }


def assemble(counts, summaries, effective_results, validation, provenance):
    """The complete audit object the draft generator consumes."""
    return {
        "deliverable_1_framework_boundary": {
            "shared_assumptions": SHARED_ASSUMPTIONS,
            "note": BOUNDARY_NOTE,
            "per_model": FRAMEWORK_BOUNDARY,
        },
        # Every (model, run, a0-treatment) combination that appears anywhere in the
        # audit gets a block. Building the key set from `summaries` alone omitted the two
        # runs in which a0 is fitted -- shared and per-galaxy -- although both appear in
        # the count table and one produces a headline result, and their absence left the
        # a0 search box stated nowhere in the paper (referee item 6b).
        "deliverable_2_parameter_tables": {
            f"{m}|run{r}|a0={a}": parameter_table(m, r, a)
            for (m, a) in (
                {(s["model"], s.get("a0_mode") or "fixed") for s in summaries}
                | {("mond", "shared"), ("mond", "per_galaxy")})
            for r in ("A", "B")
        },
        "deliverable_3_and_4_counts": counts,
        "deliverable_5_effective_count": effective_results,
        "fit_quality": summaries,
        "validation": {
            "recovery_failure_conditions_triggered": validation["failure_condition"]["triggered"],
            "separability": validation["separability"],
            "note": ("ASSUMPTIONS.md A10: the contamination matrix is computed and written "
                     "before the real-data comparison is assembled. Any model pair listed "
                     "as indistinguishable bounds what the real-data comparison between "
                     "those two can mean."),
        },
        "external_constants": provenance,
        "permitted_conclusions": (
            "METHOD §8, fixed before any result: arithmetic (counts, ratios, "
            "chi-squares), the data (where fitted values fall relative to independently "
            "published ranges), and documented convention (what the field counts and what "
            "it does not). No sentence may argue from a parameter count, or from any "
            "notion of complexity, to the falsity or improbability of a model; no sentence "
            "may state or suggest that dark matter does not exist; no sentence may endorse "
            "MOND."
        ),
    }
