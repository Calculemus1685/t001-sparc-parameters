#!/usr/bin/env python
"""The two statistics applied to BOTH frameworks, so neither is judged by its own metric.

Referee finding 2, and constitution 5: the identical standard must be applied to the
alternative that a result happens to favour. The first version of this audit measured the
halo parameters by one statistic and MOND's a0 by another, and in each case the statistic
chosen was the one that flattered the halo picture:

    NFW c, Burkert rho0*r_core   cost of imposing the external relation   REPORTED
                                 scatter against per-galaxy uncertainty   MISSING
    MOND a0                      scatter against per-galaxy uncertainty   REPORTED
                                 cost of imposing the literature value    MISSING

This module fills the two missing cells. Both statistics are then available for every
fitted parameter of interest, and the draft reports the full 2x2.

Neither statistic is new. `bound_and_scatter` is exactly what effective.mond_a0_universality
already did to a0, lifted out so it can be pointed at any parameter. `cost_of_fixing` is
exactly what effective.nfw_concentration_mass already did to the halos, expressed for a
parameter that is fixed at a literature value rather than tied to a relation.
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = os.path.join(ROOT, "results")


def bound_and_scatter(fits, param, derive=None):
    """Scatter of a fitted parameter in dex, against its own per-galaxy uncertainty.

    Reports the scatter twice: over all successful fits, and over only those fits where
    the parameter did not come to rest on an edge of its search box. A value sitting on a
    bound reports the box rather than the data, so including it inflates the scatter by an
    amount that has nothing to do with the physics. Both numbers are given because
    excluding the bound fits is itself a selection, and the reader should see its size.

    `derive` optionally maps a fit record to a derived quantity (used for the Burkert
    product rho0 * r_core, which is what the published relation constrains, rather than
    either factor alone).
    """
    vals, uncs, at_bound = [], [], []
    for f in fits:
        if f["status"] != "ok":
            continue
        if derive is not None:
            v, u, b = derive(f)
        else:
            if param not in f["params"]:
                continue
            v = f["params"][param]
            u = (f.get("errors") or {}).get(param)
            b = bool((f.get("at_bound") or {}).get(param))
        if v is None or not np.isfinite(v) or v <= 0:
            continue
        vals.append(float(v))
        uncs.append(float(u) if u is not None and np.isfinite(u) else np.nan)
        at_bound.append(b)
    if not vals:
        return {"status": "no fitted values", "parameter": param}

    vals = np.asarray(vals, float)
    uncs = np.asarray(uncs, float)
    at_bound = np.asarray(at_bound, bool)
    logv = np.log10(vals)
    # Fractional uncertainty converted to dex, the same convention the a0 test used.
    with np.errstate(divide="ignore", invalid="ignore"):
        unc_dex = np.abs(uncs / (vals * np.log(10.0)))
    keep = ~at_bound

    def _sc(mask):
        return float(np.std(logv[mask], ddof=1)) if mask.sum() > 1 else None

    med_unc = float(np.nanmedian(unc_dex)) if np.isfinite(unc_dex).any() else None
    med_unc_keep = (float(np.nanmedian(unc_dex[keep]))
                    if keep.sum() and np.isfinite(unc_dex[keep]).any() else None)
    return {
        "status": "ok",
        "parameter": param,
        "n": int(len(vals)),
        "n_at_bound": int(at_bound.sum()),
        "fraction_at_bound": float(at_bound.mean()),
        "median": float(np.median(vals)),
        "median_excluding_bound": float(np.median(vals[keep])) if keep.sum() else None,
        "scatter_dex": _sc(np.ones_like(at_bound, dtype=bool)),
        "scatter_dex_excluding_bound": _sc(keep),
        "median_uncertainty_dex": med_unc,
        "median_uncertainty_dex_excluding_bound": med_unc_keep,
        "scatter_exceeds_uncertainty": (
            None if (_sc(keep) is None or med_unc_keep is None)
            else bool(_sc(keep) > med_unc_keep)),
        "ratio_scatter_to_uncertainty_excluding_bound": (
            None if (_sc(keep) is None or not med_unc_keep)
            else float(_sc(keep) / med_unc_keep)),
    }


def cost_of_fixing(free_fits, fixed_fits, label):
    """chi2 cost per degree of freedom of holding a parameter at an external value.

    The counterpart, for MOND's a0, of `effective._prior_cost` for the halo relations:
    compare the chi2 of the fit in which the parameter was free with the chi2 of the fit
    in which it was held at the literature value, on the same galaxy. A small cost means
    the freedom was not being used, which is the same reading the halo sections give.
    """
    free = {f["galaxy"]: f for f in free_fits if f["status"] == "ok"}
    rows = []
    for g in fixed_fits:
        if g["status"] != "ok" or g["galaxy"] not in free:
            continue
        a = free[g["galaxy"]]
        dof = max(g["n_data"] - g["P"], 1)
        rows.append({"galaxy": g["galaxy"],
                     "delta_chi2": float(g["chi2"] - a["chi2"]),
                     "delta_chi2_per_dof": float((g["chi2"] - a["chi2"]) / dof)})
    if not rows:
        return {"status": "no overlapping fits", "what": label}
    d = np.array([r["delta_chi2_per_dof"] for r in rows])
    return {
        "status": "ok",
        "what": label,
        "n": len(rows),
        "median_delta_chi2_per_dof": float(np.median(d)),
        "p84_delta_chi2_per_dof": float(np.percentile(d, 84)),
        "fraction_costing_less_than_1_per_dof": float(np.mean(d < 1.0)),
        "per_galaxy": rows,
    }


def burkert_sigma0(f):
    """(rho0 * r_core in Msun/pc^2, its propagated uncertainty, whether either hit a bound).

    The published relation constrains the product, so the product is what must be tested;
    testing rho0 or r_core alone would measure a quantity nobody predicted.
    """
    p, e = f["params"], (f.get("errors") or {})
    b = f.get("at_bound") or {}
    if "rho0" not in p or "r_core" not in p:
        return None, None, False
    sigma = p["rho0"] * p["r_core"] * 1e3           # Msun/pc^3 * kpc -> Msun/pc^2
    er, ec = e.get("rho0"), e.get("r_core")
    unc = None
    if er is not None and ec is not None and p["rho0"] > 0 and p["r_core"] > 0:
        rel = np.hypot(er / p["rho0"], ec / p["r_core"])
        unc = sigma * rel
    return sigma, unc, bool(b.get("rho0") or b.get("r_core"))


def excluding_bound_fits(per_galaxy, fits, bound_keys, scatter_dex, key="deviation_dex"):
    """Re-evaluate an external-relation comparison with box-edge fits removed.

    Referee finding 10: the abundance-matching offset is computed from fitted halo masses,
    a quarter of which come from fits that stopped on the concentration bound and are
    therefore reporting the box rather than the data. A comparison that the draft has
    already declared meaningless for one purpose cannot be quietly reused for another.
    Both numbers are reported; excluding the bound fits is itself a selection and its size
    is stated.
    """
    at_bound = {f["galaxy"]: any(bool((f.get("at_bound") or {}).get(k)) for k in bound_keys)
                for f in fits if f["status"] == "ok"}
    dev = np.array([r[key] for r in per_galaxy], float)
    keep = np.array([not at_bound.get(r["galaxy"], False) for r in per_galaxy], bool)
    if not keep.any():
        return {"status": "every fit is at a bound"}
    return {
        "status": "ok",
        "n_all": int(len(dev)),
        "n_excluding_bound": int(keep.sum()),
        "n_excluded": int((~keep).sum()),
        "median_deviation_dex_all": float(np.median(dev)),
        "median_deviation_dex_excluding_bound": float(np.median(dev[keep])),
        "fraction_within_scatter_all": float(np.mean(np.abs(dev) <= scatter_dex)),
        "fraction_within_scatter_excluding_bound": float(
            np.mean(np.abs(dev[keep]) <= scatter_dex)),
        "excluded_on": sorted(bound_keys),
    }


def halo_mass_spread(per_galaxy, fits):
    """How many fitted halo masses are implausibly large, and how many of those are at a
    bound. An unexplained cluster of very massive halos in a sample of disc galaxies is an
    anomaly a reader will notice, so it is counted rather than left in a figure."""
    at_bound = {f["galaxy"]: bool((f.get("at_bound") or {}).get("c"))
                for f in fits if f["status"] == "ok"}
    lm = np.array([r["logM200"] for r in per_galaxy], float)
    atb = np.array([at_bound.get(r["galaxy"], False) for r in per_galaxy], bool)
    return {
        "median_logM200": float(np.median(lm)),
        "median_logM200_at_c_bound": float(np.median(lm[atb])) if atb.any() else None,
        "n_above_1e13": int((lm > 13).sum()),
        "n_above_1e13_at_c_bound": int((lm[atb] > 13).sum()),
        "n_above_1e14": int((lm > 14).sum()),
        "max_logM200": float(lm.max()),
    }


def main(fits_obj):
    """Both statistics for both frameworks. Written to results/symmetry.json."""
    runs = fits_obj["runs"]
    nfw = runs["nfw|A"]["fits"]
    burk = runs["burkert|A"]["fits"]
    mond_fixed = runs["mond|A"]["fits"]
    mond_free = fits_obj["mond_per_galaxy_a0"]["fits"]

    out = {
        "note": (
            "The same two statistics applied to both frameworks. 'scatter' asks whether a "
            "fitted quantity is consistent with being one number across the sample; 'cost' "
            "asks what it costs in fit quality to hold it at an externally supplied value. "
            "Reporting only one of the two for a given framework was referee finding 2."),
        "scatter": {
            "mond_a0": bound_and_scatter(mond_free, "a0"),
            "nfw_c": bound_and_scatter(nfw, "c"),
            "nfw_V200": bound_and_scatter(nfw, "V200"),
            "burkert_sigma0": bound_and_scatter(
                burk, "rho0*r_core", derive=burkert_sigma0),
        },
        "cost": {
            "mond_a0_at_literature_value": cost_of_fixing(
                mond_free, mond_fixed,
                "holding a0 at the literature value instead of fitting it per galaxy"),
        },
    }
    # Referee finding 10: the external-relation comparisons re-evaluated with the box-edge
    # fits removed. Needs the audit's per-galaxy rows, so it is attached only when present.
    audit_path = os.path.join(RESULTS, "audit.json")
    if os.path.exists(audit_path):
        with open(audit_path) as fh:
            eff = json.load(fh)["deliverable_5_effective_count"]
        am = eff.get("nfw_halo_stellar_mass", {})
        bs = eff.get("burkert_surface_density", {})
        cm = eff.get("nfw_concentration_mass", {})
        out["excluding_bound_fits"] = {}
        if am.get("per_galaxy"):
            out["excluding_bound_fits"]["nfw_halo_stellar_mass"] = excluding_bound_fits(
                am["per_galaxy"], nfw, ["c"],
                (am.get("relation") or {}).get("scatter_dex", 0.15))
            out["halo_mass_spread"] = halo_mass_spread(am["per_galaxy"], nfw)
        if bs.get("per_galaxy"):
            out["excluding_bound_fits"]["burkert_surface_density"] = excluding_bound_fits(
                bs["per_galaxy"], burk, ["rho0", "r_core"],
                (bs.get("relation") or {}).get("scatter_dex", 0.2))
        if cm.get("per_galaxy"):
            out["excluding_bound_fits"]["nfw_concentration_mass"] = excluding_bound_fits(
                cm["per_galaxy"], nfw, ["c"],
                (cm.get("relation") or {}).get("scatter_dex", 0.11))
    # Matched-absorber cost test and the box-edge-excluded mass-to-light comparison.
    try:
        import sparc_io, run_all, external_constants as _ext, fitting as _fit
        import models as _mod, effective as _eff
        t1, t2, meta = sparc_io.load_tables()
        curves, _ = sparc_io.galaxy_curves(t2, meta)
        galmeta, _, _ = run_all.build_galmeta(t1, meta)
        fid = sparc_io.require_fiducial()
        consts = {"H0_km_s_kpc": _ext.require("H0")["value"],
                  "a0_internal": _mod.a0_to_internal(_ext.require("a0")["value"]),
                  "nu_name": "simple"}
        out["cost"]["nfw_both_parameters_external"] = nfw_fully_constrained(
            curves, galmeta, consts, fid, nfw, _ext, _fit, _mod, _eff)
        sps = _ext.require("sps_ml_36um")["value"]
        out["ml_excluding_bound"] = ml_excluding_bound(
            {m: runs[f"{m}|A"]["fits"] for m in
             ("baryons", "nfw", "burkert", "piso", "mond")},
            sps["disk"], sps["scatter_dex"])
    except Exception as exc:
        out["cost"]["nfw_both_parameters_external"] = {"status": "blocked",
                                                       "detail": repr(exc)}

    os.makedirs(RESULTS, exist_ok=True)
    path = os.path.join(RESULTS, "symmetry.json")
    with open(path, "w") as fh:
        json.dump(out, fh, indent=2)
    return out




# =====================================================================================
# A cost-of-fixing test with the SAME number of remaining free parameters per galaxy.
# =====================================================================================
def _moster_logM200_from_logMstar(logMstar, v, lo=8.0, hi=15.0):
    """Invert Moster et al. (2013) Eq. 2 numerically. Monotone over this range."""
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        x = 10.0 ** (mid - v["log10_M1"])
        pred = np.log10(2.0 * v["N"] / (x ** (-v["beta"]) + x ** v["gamma"])) + mid
        if pred < logMstar:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def nfw_fully_constrained(curves, galmeta, constants, fiducial, free_fits, ext, fitting,
                          models, effective):
    """Cost of imposing BOTH external relations on NFW, leaving only Upsilon free.

    Referee finding B4. The cost-of-fixing column compared unlike with unlike: fixing
    MOND's a0 leaves one free number per galaxy (the disc mass-to-light ratio), while
    imposing the concentration-mass relation on NFW removes one of three and leaves two
    (V200 and Upsilon) to absorb the constraint. A model with more absorbers pays less by
    construction, so the comparison was biased toward low halo costs.

    This is the matched version. Both halo parameters are determined externally:

        Upsilon -> stellar mass -> M200 by inverting abundance matching
                -> c by the concentration-mass relation -> V200 from M200

    so exactly one free number per galaxy remains, as for MOND with a0 held fixed. The
    chi2 cost is then measured against the same unconstrained NFW fit as before.
    """
    try:
        cm = ext.require("concentration_mass")["value"]
        am = ext.require("halo_stellar_mass")["value"]
        H0 = ext.require("H0")["value"]
    except Exception as exc:
        return {"status": "blocked", "detail": str(exc)}
    if am.get("form") != "moster2013":
        return {"status": "blocked", "detail": "abundance-matching form is not moster2013"}

    free = {f["galaxy"]: f for f in free_fits if f["status"] == "ok"}
    yd_lo, yd_hi = fitting.BOUNDS["Ydisk"]["lo"], fitting.BOUNDS["Ydisk"]["hi"]
    rows = []
    for name, f in free.items():
        curve, gal = curves.get(name), galmeta.get(name)
        if curve is None or gal is None or not gal.get("L36"):
            continue
        fbul = (effective.bulge_light_fraction(curve)
                if f.get("has_bulge") else 0.0)
        R = np.asarray(curve["R"], float)
        Vobs = np.asarray(curve["Vobs"], float)
        eV = np.asarray(curve["eV"], float)

        def chi2_of(Yd):
            Yb = Yd  # bulge tied to disc here; the free fit's extra bulge freedom is
            # removed too, so the constrained model has exactly one free number.
            Mstar = (Yd * (1.0 - fbul) + Yb * fbul) * gal["L36"]
            if Mstar <= 0:
                return 1e30
            logM200 = _moster_logM200_from_logMstar(np.log10(Mstar), am)
            c = 10.0 ** (cm["a"] + cm["b"] * (logM200 - cm["pivot"]))
            M200 = 10.0 ** logM200
            # V200 follows from M200 by the same virial definition the model uses:
            # M200 = V200^3 / (10 G H0)  =>  V200 = (10 G H0 M200)^(1/3)
            V200 = (10.0 * models.G * H0 * M200) ** (1.0 / 3.0)
            vbar = models.v_baryons_sq(curve, Yd, Yb,
                                       fiducial["Ydisk_fid"], fiducial["Ybul_fid"])
            v2 = vbar + models.v_nfw_sq(R, V200, c, H0)
            v = np.sqrt(np.clip(v2, 0.0, None))
            return float(np.sum(((Vobs - v) / eV) ** 2))

        grid = np.logspace(np.log10(yd_lo), np.log10(yd_hi), 60)
        vals = [chi2_of(y) for y in grid]
        best = float(np.min(vals))
        dof = max(len(R) - 1, 1)
        rows.append({"galaxy": name,
                     "chi2_constrained": best,
                     "chi2_free": f["chi2"],
                     "delta_chi2": best - f["chi2"],
                     "delta_chi2_per_dof": (best - f["chi2"]) / dof,
                     "Ydisk_constrained": float(grid[int(np.argmin(vals))])})
    if not rows:
        return {"status": "no galaxies"}
    d = np.array([r["delta_chi2_per_dof"] for r in rows])
    return {
        "status": "ok",
        "what": ("cost of determining BOTH NFW halo parameters externally (abundance "
                 "matching for the mass, the concentration-mass relation for the "
                 "concentration), leaving only the mass-to-light ratio free -- the same "
                 "number of free parameters per galaxy as MOND with a0 held fixed"),
        "n": len(rows),
        "median_delta_chi2_per_dof": float(np.median(d)),
        "p84_delta_chi2_per_dof": float(np.percentile(d, 84)),
        "fraction_costing_less_than_1_per_dof": float(np.mean(d < 1.0)),
        "per_galaxy": rows,
    }


def ml_excluding_bound(fits_by_model, centre, scatter_dex):
    """The mass-to-light comparison with box-edge fits removed, per model.

    Referee finding B5: this was the one comparison in the paper that did not report its
    numbers twice, and the one where the bound bites most unequally -- 35 per cent of halo
    fits sit on the Upsilon bound against 17 per cent of MOND's, and since that bound is
    below the comparison band, an unequal pile-up moves the medians apart on its own.
    """
    out = {}
    for model, fits in fits_by_model.items():
        ok = [f for f in fits if f["status"] == "ok" and "Ydisk" in f["params"]]
        if not ok:
            continue
        y = np.array([f["params"]["Ydisk"] for f in ok])
        atb = np.array([bool(f["at_bound"].get("Ydisk")) for f in ok])
        keep = ~atb
        def _stats(mask):
            if mask.sum() == 0:
                return None
            d = np.log10(y[mask]) - np.log10(centre)
            return {"n": int(mask.sum()), "median_Ydisk": float(np.median(y[mask])),
                    "median_offset_dex": float(np.median(d)),
                    "fraction_within": float(np.mean(np.abs(d) <= scatter_dex))}
        out[model] = {"all": _stats(np.ones_like(atb, dtype=bool)),
                      "excluding_bound": _stats(keep),
                      "n_at_bound": int(atb.sum()),
                      "fraction_at_bound": float(atb.mean())}
    return out

if __name__ == "__main__":
    with open(os.path.join(RESULTS, "fits.json")) as fh:
        res = main(json.load(fh))
    for k, v in res["scatter"].items():
        print(f"{k:16s} n={v.get('n')} atbound={v.get('fraction_at_bound')} "
              f"scatter={v.get('scatter_dex')} excl={v.get('scatter_dex_excluding_bound')} "
              f"unc={v.get('median_uncertainty_dex_excluding_bound')}")
    c = res["cost"]["mond_a0_at_literature_value"]
    print("cost a0:", c.get("median_delta_chi2_per_dof"),
          c.get("fraction_costing_less_than_1_per_dof"))
