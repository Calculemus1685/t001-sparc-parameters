#!/usr/bin/env python
"""MOND refitted under each declared interpolating function. METHOD.md 2, ASSUMPTIONS A4.

The pre-registration names the "simple" function as primary and the "standard" and "RAR"
forms as declared variants, and says: if the three give indistinguishable fits the degree
of freedom is real but inert and the draft says exactly that; if they do not, the spread
across functions is reported as part of MOND's budget. The first version of the draft
reported neither -- it fitted with "simple" and never named it, while the appendix went on
promising a spread. Referee finding B1.

This module runs every MOND number the draft quotes under all three functions:
the fit-quality distribution, the per-galaxy a0 scatter, the cost of holding a0 at the
literature value, and the fitted disc mass-to-light ratios.
"""
import json
import os

import numpy as np

import external_constants as ext
import fitting
import models
import symmetry

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = os.path.join(ROOT, "results")

BANDS = (2.0, 5.0)  # ASSUMPTIONS.md A6, fixed before any residual was seen


def _band_fractions(fits):
    ok = [f for f in fits if f["status"] == "ok"]
    if not ok:
        return {}
    r = np.array([f["chi2_reduced"] for f in ok])
    return {"acceptable": float(np.mean(r < BANDS[0])),
            "marginal": float(np.mean((r >= BANDS[0]) & (r < BANDS[1]))),
            "unacceptable": float(np.mean(r >= BANDS[1]))}


def run(curves, galmeta, constants, fiducial, galaxies=None,
        nu_names=("simple", "standard", "rar")):
    out = {"primary": "simple",
           "note": ("Every MOND number in the draft, under each declared interpolating "
                    "function. The primary is the one named in the pre-registration; the "
                    "other two are the declared variants."),
           "functions": {}}
    for nu in nu_names:
        c = dict(constants)
        c["nu_name"] = nu
        fixed = fitting.fit_sample("mond", curves, galmeta, c, fiducial,
                                   run="A", galaxies=galaxies)
        free = fitting.fit_sample("mond", curves, galmeta, c, fiducial,
                                  run="A", fit_a0=True, galaxies=galaxies)
        okf = [f for f in fixed["fits"] if f["status"] == "ok"]
        chi = np.array([f["chi2_reduced"] for f in okf])
        yd = np.array([f["params"]["Ydisk"] for f in okf])
        scat = symmetry.bound_and_scatter(free["fits"], "a0")
        cost = symmetry.cost_of_fixing(
            free["fits"], fixed["fits"],
            f"holding a0 at the literature value, nu = {nu}")
        # The bookkeeping comparison of Section 6.6, run under this function. Referee
        # finding N2: the function-to-function spread in the median mass-to-light ratio
        # (0.15 dex) is larger than the offsets that section compares, so reporting it for
        # the primary function alone was not enough.
        try:
            sps = ext.require("sps_ml_36um")["value"]
            ml = symmetry.ml_excluding_bound({"mond": fixed["fits"]},
                                             sps["disk"], sps["scatter_dex"])["mond"]
        except Exception:
            ml = None
        out["functions"][nu] = {
            "bookkeeping": ml,
            "n": len(okf),
            "median_chi2_reduced": float(np.median(chi)) if len(chi) else None,
            "p16_chi2_reduced": float(np.percentile(chi, 16)) if len(chi) else None,
            "p84_chi2_reduced": float(np.percentile(chi, 84)) if len(chi) else None,
            "band_fractions": _band_fractions(fixed["fits"]),
            "median_Ydisk": float(np.median(yd)) if len(yd) else None,
            "fraction_Ydisk_at_bound": float(np.mean(
                [bool(f["at_bound"].get("Ydisk")) for f in okf])) if okf else None,
            "a0_scatter": {k: scat.get(k) for k in
                           ("n", "n_at_bound", "fraction_at_bound", "median",
                            "median_excluding_bound", "scatter_dex",
                            "scatter_dex_excluding_bound",
                            "median_uncertainty_dex_excluding_bound")},
            "a0_cost_of_fixing": {k: cost.get(k) for k in
                                  ("median_delta_chi2_per_dof",
                                   "fraction_costing_less_than_1_per_dof")},
        }
    # The spread itself: max - min across functions, for each headline quantity.
    f = out["functions"]
    def _sp(path):
        vals = []
        for nu in nu_names:
            v = f[nu]
            for k in path:
                v = (v or {}).get(k) if isinstance(v, dict) else None
            if v is not None:
                vals.append(v)
        return {"min": min(vals), "max": max(vals), "spread": max(vals) - min(vals)} if vals else None
    out["spread_across_functions"] = {
        "median_chi2_reduced": _sp(["median_chi2_reduced"]),
        "fraction_acceptable": _sp(["band_fractions", "acceptable"]),
        "median_Ydisk": _sp(["median_Ydisk"]),
        "a0_scatter_dex_excluding_bound": _sp(["a0_scatter", "scatter_dex_excluding_bound"]),
        "a0_cost_median": _sp(["a0_cost_of_fixing", "median_delta_chi2_per_dof"]),
        "ml_offset_all_dex": _sp(["bookkeeping", "all", "median_offset_dex"]),
        "ml_offset_excluding_bound_dex": _sp(
            ["bookkeeping", "excluding_bound", "median_offset_dex"]),
        "ml_within_excluding_bound": _sp(
            ["bookkeeping", "excluding_bound", "fraction_within"]),
    }
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, "nu_spread.json"), "w") as fh:
        json.dump(out, fh, indent=2)
    return out


if __name__ == "__main__":
    import sparc_io, run_all, external_constants as ext
    t1, t2, meta = sparc_io.load_tables()
    curves, _ = sparc_io.galaxy_curves(t2, meta)
    galmeta, _, _ = run_all.build_galmeta(t1, meta)
    fid = sparc_io.require_fiducial()
    consts = {"H0_km_s_kpc": ext.require("H0")["value"],
              "a0_internal": models.a0_to_internal(ext.require("a0")["value"]),
              "nu_name": "simple"}
    res = run(curves, galmeta, consts, fid,
              galaxies=sorted(set(curves) & set(galmeta)))
    for nu, v in res["functions"].items():
        print(f"{nu:9s} med_chi2={v['median_chi2_reduced']:.2f} "
              f"acc={v['band_fractions']['acceptable']:.2f} "
              f"Yd={v['median_Ydisk']:.3f} "
              f"a0scat={v['a0_scatter']['scatter_dex_excluding_bound']:.3f} "
              f"a0cost={v['a0_cost_of_fixing']['median_delta_chi2_per_dof']:.2f}")
