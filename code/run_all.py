#!/usr/bin/env python
"""Run T001 end to end. The stage order is itself part of the pre-registration.

    0  environment recorded
    1  catalogue retrieved and logged (URL, bytes, SHA-256)
    2  catalogue parsed; schema and units read from the header into metadata.json
    3  gates: the fiducial M/L must have been read; external constants must have been
       retrieved. Both refuse rather than defaulting.
    4  self-checks D3-D9: the standard error sources, each logged whether or not it finds
       anything
    5  synthetic validation and the cross-model contamination matrix -- written to disk
       BEFORE any real-data fit is assembled (ASSUMPTIONS.md A10), because the contamination
       matrix bounds what every real-data comparison below it can mean
    6  the real-data fits, runs A and B
    7  the parameter audit and the effective count
    8  figures
    9  the draft

Stages 5 and 6 are in that order deliberately and the ordering is enforced here rather
than left to whoever runs the file. Discovering the resolution limit after computing the
comparison invites reporting the comparison anyway.

Usage:
    python code/run_all.py                 # everything
    python code/run_all.py --stage 5       # stop after validation
    python code/run_all.py --quick         # small n, for debugging the pipeline only
"""
import argparse
import json
import os
import sys
import traceback

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)
RESULTS = os.path.join(ROOT, "results")

import audit as audit_mod
import counting
import effective
import external_constants as ext
import fetch_sparc
import figures
import fitting
import models
import nu_spread
import selfcheck as selfcheck_mod
import sparc_io
import symmetry
import validate


def _say(stage, msg):
    print(f"[{stage}] {msg}", flush=True)


def build_galmeta(t1, meta):
    """Per-galaxy metadata, with column roles resolved from the header, never assumed.

    A galaxy missing a required field is *omitted*, not defaulted. The count of omissions
    is reported by the caller, because a default here would silently enter every fit.
    """
    cols = {c["name"]: c for c in meta["table1"]["columns"]}

    def find(*keys, required=True):
        for name, c in cols.items():
            hay = (name + " " + c.get("description", "")).lower()
            if all(k.lower() in hay for k in keys):
                return name
        if required:
            raise RuntimeError(f"no table1 column matches {keys!r}. Columns: {list(cols)}. "
                               "Resolve from data/metadata.json; do not guess.")
        return None

    # Not t1.columns[0]: see sparc_io.find_name_column and DISCREPANCIES.md D21.
    name_col = sparc_io.find_name_column(meta, "table1")
    c_D = find("dist")
    c_eD = find("e_dist", required=False) or find("e_", "dist", required=False)
    c_i = find("inc")
    # "e_inc" matches nothing: the VizieR column is named e_i and described "Mean error
    # on i", so neither string contains "e_inc". Resolving it to None silently set every
    # inclination error to 0.0 and disabled the Run B inclination prior for the whole
    # sample without raising. Found by inspecting the resolved roles against the real
    # header (DISCREPANCIES.md D20).
    c_ei = find("e_inc", required=False) or find("e_i", required=False)
    c_L = find("lum", required=False) or find("l[3.6]", required=False)
    c_q = find("quality", required=False) or find("flag", required=False)
    # Pre-registered correlation properties (METHOD §7.5). Resolved if the catalogue
    # carries them; where it does not, effective.py reports the correlation as not tested
    # rather than substituting a proxy.
    c_MHI = find("mhi", required=False) or find("hi", "mass", required=False)
    c_SB = find("sbeff", required=False) or find("surface", "brightness", required=False) \
        or find("sbdisk", required=False)

    out, dropped = {}, []
    for _, row in t1.iterrows():
        name = str(row[name_col]).strip()
        try:
            D, inc = float(row[c_D]), float(row[c_i])
        except (TypeError, ValueError):
            dropped.append({"galaxy": name, "reason": "distance or inclination unparseable"})
            continue
        if not (np.isfinite(D) and D > 0 and np.isfinite(inc) and 0 < inc <= 90):
            dropped.append({"galaxy": name, "reason": f"D={D}, inc={inc} out of range"})
            continue
        g = {"name": name, "D": D, "inc": inc,
             "eD": float(row[c_eD]) if c_eD and np.isfinite(_f(row[c_eD])) else 0.0,
             "einc": float(row[c_ei]) if c_ei and np.isfinite(_f(row[c_ei])) else 0.0}
        if c_L:
            g["L36"] = _f(row[c_L]) * 1e9  # table1 quotes 10^9 Lsun; unit from metadata
        if c_q:
            g["quality"] = _f(row[c_q])
        if c_SB:
            g["surface_brightness"] = _f(row[c_SB])
        if c_MHI and c_L and _f(row[c_L]) > 0:
            # Gas-to-stellar-light ratio as the gas-fraction proxy. Named as a ratio of
            # the two tabulated quantities rather than as a true gas fraction, because a
            # true one needs a stellar mass and hence a fitted M/L, which would make the
            # correlation test partly circular.
            # Both columns are tabulated in units of 1e9 (GMsun and GLsun respectively),
            # so the ratio is taken directly: dividing by an extra 1e9, as this line did,
            # left a dimensionally wrong quantity that happened to be monotone in the
            # right one (DISCREPANCIES.md D20).
            g["gas_fraction"] = _f(row[c_MHI]) / _f(row[c_L])
        out[name] = g
    # The resolved roles are recorded so that a reader can check which catalogue column
    # played which part, rather than having to re-derive it from the matching rules.
    roles = {"name": name_col, "D": c_D, "e_D": c_eD, "inc": c_i, "e_inc": c_ei,
             "L36": c_L, "quality": c_q, "MHI": c_MHI, "surface_brightness": c_SB}
    return out, dropped, roles


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", type=int, default=9)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--skip-fetch", action="store_true")
    args = ap.parse_args()
    os.makedirs(RESULTS, exist_ok=True)

    # --- 0 environment ---------------------------------------------------------------
    _say(0, "recording environment")
    import check_env
    check_env.main()
    if args.stage < 1:
        return

    # --- 1 retrieval ------------------------------------------------------------------
    if not args.skip_fetch:
        _say(1, "retrieving catalogue")
        fetch_sparc.main()
    if args.stage < 2:
        return

    # --- 2 parse ----------------------------------------------------------------------
    _say(2, "parsing catalogue and recording schema")
    t1, t2, meta = sparc_io.load_tables()
    curves, role = sparc_io.galaxy_curves(t2, meta)
    galmeta, dropped, t1_roles = build_galmeta(t1, meta)
    _say(2, f"{len(curves)} curves, {len(galmeta)} galaxies with usable metadata, "
            f"{len(dropped)} dropped")
    print(json.dumps(meta["counts"]["agreement_with_paper"], indent=2))
    if args.stage < 3:
        return

    # --- 3 gates ----------------------------------------------------------------------
    _say(3, "checking gates")
    fiducial = sparc_io.require_fiducial()          # METHOD §10
    avail = ext.available()
    _say(3, f"external constants available: {avail}")
    a0 = ext.require("a0")["value"]                 # raises if not retrieved
    H0 = ext.require("H0")["value"]
    constants = {"H0_km_s_kpc": H0,
                 "a0_internal": models.a0_to_internal(a0),
                 "nu_name": "simple"}               # ASSUMPTIONS.md A4 primary
    if args.stage < 4:
        return

    # --- 4 self-checks ----------------------------------------------------------------
    _say(4, "running self-checks D3-D9")
    used_columns = ([f"table1.{v}" for v in t1_roles.values() if v]
                    + [f"table2.{v}" for v in role.values() if v])
    sc = selfcheck_mod.main(meta, curves, galmeta, fiducial, used_columns=used_columns)
    _say(4, f"{sc['n_open']} check(s) open -- see results/selfcheck.json")
    if args.stage < 5:
        return

    # --- 5 validation, written before any real-data fit (ASSUMPTIONS.md A10) -------------
    _say(5, "synthetic validation and contamination matrix (this is a gate)")
    val = validate.main(curves, galmeta, constants, fiducial,
                        n_recovery=20 if args.quick else validate.N_SYNTH,
                        n_contamination=6 if args.quick else 60)
    _say(5, f"separability: {json.dumps(val['separability']['indistinguishable_pairs'])}")
    selfcheck_mod.main(meta, curves, galmeta, fiducial, validation=val,
                       used_columns=used_columns)  # adds D10
    if args.stage < 6:
        return

    # --- 6 real-data fits -------------------------------------------------------------
    _say(6, "fitting the real curves")
    gal_list = sorted(set(curves) & set(galmeta))
    if args.quick:
        gal_list = gal_list[:12]
    results, per_model_fits = {}, {}
    for model in ("baryons", "nfw", "burkert", "piso", "mond"):
        for run in ("A", "B"):
            key = f"{model}|{run}"
            results[key] = fitting.fit_sample(model, curves, galmeta, constants, fiducial,
                                              run=run, galaxies=gal_list)
            _say(6, f"  {key}: {len(results[key]['fits'])} fitted, "
                    f"{len(results[key]['skipped'])} skipped")
        per_model_fits[model] = results[f"{model}|A"]["fits"]

    # MOND runs M-2 and M-3 (METHOD §2)
    _say(6, "MOND: shared a0 (M-2) and per-galaxy a0 (M-3)")
    grid = np.logspace(np.log10(fitting.BOUNDS["a0"]["lo"]),
                       np.log10(fitting.BOUNDS["a0"]["hi"]), 9 if args.quick else 25)
    shared = fitting.profile_a0(curves, galmeta, constants, fiducial, grid, galaxies=gal_list)
    m3 = fitting.fit_sample("mond", curves, galmeta, constants, fiducial,
                            run="A", fit_a0=True, galaxies=gal_list)
    fits_obj = {"runs": results, "mond_shared_a0": shared, "mond_per_galaxy_a0": m3}
    with open(os.path.join(RESULTS, "fits.json"), "w") as fh:
        json.dump(fits_obj, fh, indent=2)
    if args.stage < 7:
        return

    # --- 7 audit and effective count --------------------------------------------------
    _say(7, "assembling the audit")
    counts = audit_mod.counts_block(
        {g: curves[g] for g in gal_list}, galmeta, meta,
        [("baryons", "fixed"), ("nfw", "fixed"), ("burkert", "fixed"),
         ("mond", "fixed"), ("mond", "shared"), ("mond", "per_galaxy")])
    summaries = [audit_mod.fit_summary(r) for r in results.values()]

    sub = {g: curves[g] for g in gal_list}
    eff = {
        "nfw_concentration_mass": effective.nfw_concentration_mass(
            per_model_fits["nfw"], sub, galmeta, constants, fiducial),
        "nfw_halo_stellar_mass": effective.nfw_halo_stellar_mass(
            per_model_fits["nfw"], galmeta, fiducial, curves=sub),
        "burkert_surface_density": effective.burkert_surface_density(
            per_model_fits["burkert"], sub, galmeta, constants, fiducial),
        "mond_a0_universality": effective.mond_a0_universality(
            m3["fits"], shared, galmeta),
        "ml_against_sps": effective.ml_against_sps(per_model_fits),
    }
    # The two cross-tests that measure both frameworks by the same two statistics. Run
    # after the audit's per-galaxy rows exist, because it re-evaluates some of them with
    # the box-edge fits removed.
    audit_obj = audit_mod.assemble(counts, summaries, eff, val, ext.provenance())
    with open(os.path.join(RESULTS, "audit.json"), "w") as fh:
        json.dump(audit_obj, fh, indent=2)
    _say(7, "symmetric cross-tests (scatter and cost, for both frameworks)")
    symmetry.main(fits_obj)
    _say(7, "MOND under each declared interpolating function (METHOD 2)")
    nu_spread.run(curves, galmeta, constants, fiducial, galaxies=gal_list)
    with open(os.path.join(RESULTS, "audit.json"), "w") as fh:
        json.dump(audit_obj, fh, indent=2)
    _say(7, "written results/audit.json")
    if args.stage < 8:
        return

    # --- 8 figures --------------------------------------------------------------------
    _say(8, "generating figures")
    made = figures.make_all(audit_obj, val, per_model_fits, sub, galmeta, constants, fiducial)
    _say(8, json.dumps(made, indent=2))
    if args.stage < 9:
        return

    # --- 9 draft ----------------------------------------------------------------------
    _say(9, "generating the draft")
    import make_draft
    _say(9, f"written {make_draft.build()}")
    _say(9, "The draft has NOT been submitted anywhere. Constitution §9: the principal "
            "approves each publication individually, and a referee pass is required "
            "before it enters submissions/pending/.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        print("\nA stage refused or failed. If it refused, the message above names the "
              "constant, file or gate it wanted. The pipeline is written to stop rather "
              "than to substitute a default; that is the intended behaviour, not a bug.",
              file=sys.stderr)
        sys.exit(1)
