#!/usr/bin/env python
"""METHOD.md §7.5 -- the effective parameter count.

Brief §6.5 calls this the substantive question and says the interesting number lives
here. A nominal count says a halo fit has two halo parameters. The effective count asks
how much of that freedom survives once the independent constraints of brief §3 are
imposed. Each constraint is measured the same two ways:

  (a) the fraction of the fitted sample lying within the published scatter of the
      relation, and
  (b) the chi2 cost of imposing the relation as a prior and refitting.

If imposing a relation costs little chi2, the nominal parameters are effectively fewer,
and **that is a result in favour of halo economy**, which METHOD §7.5 requires be
reported in those words. This module is written so that outcome is as easy to reach as
its opposite; §3's supporting-evidence discipline is not satisfied by a test that can
only fail.

Every relation comes from external_constants.py and there is no default for any of them.
An analysis whose constant has not been retrieved returns status 'not reproducible' and
says which constant it wanted -- it does not silently skip.

Circularity note, carried into the draft: none of these relations is imposed in the
primary fits (METHOD §4). Imposing a relation in the fit and then reporting that the
fits obey it would be circular, and that circularity is the specific thing this section
is asking about.
"""
import os

import numpy as np
from scipy import optimize, stats

import external_constants as ext
import fitting
import models

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _blocked(name, exc):
    return {"status": "not reproducible", "needs_constant": name, "detail": str(exc)}


# --- derived halo quantities ----------------------------------------------------------
def m200_from_v200(V200, H0_km_s_kpc):
    """M200 in Msun from V200 (km/s), by the same virial definition models.v_nfw_sq uses.

    r200 = V200/(10 H0) and M200 = V200^2 r200 / G, hence M200 = V200^3/(10 G H0).
    Kept here rather than duplicated inline so the two modules cannot drift apart.
    """
    return V200**3 / (10.0 * models.G * H0_km_s_kpc)


# --- 1. NFW against the concentration-mass relation ------------------------------------
def _c_predicted(rec, logM200):
    """Evaluate the retrieved c-M relation. Its structure is read, not assumed."""
    v = rec["value"]
    for k in ("a", "b", "pivot"):
        if k not in v:
            raise ext.ConstantMissing(
                f"concentration_mass.value lacks {k!r}. This module evaluates "
                "log10 c = a + b*(log10 M200 - pivot); supply those keys, or edit this "
                "function to match the parameterisation you retrieved and say so in "
                "DISCREPANCIES.md.")
    return 10.0 ** (v["a"] + v["b"] * (logM200 - v["pivot"]))


def nfw_concentration_mass(fits, curves, galmeta, constants, fiducial):
    try:
        cm = ext.require("concentration_mass")
        H0 = ext.require("H0")["value"]
    except ext.ConstantMissing as exc:
        return _blocked("concentration_mass / H0", exc)
    scat = cm["value"].get("scatter_dex")
    if scat is None:
        return _blocked("concentration_mass.value.scatter_dex", ext.ConstantMissing(
            "the relation's scatter is required: 'within the published scatter' is the "
            "measurement, and without it there is no test"))

    rows, inside = [], 0
    for f in fits:
        if f["status"] != "ok":
            continue
        M200 = m200_from_v200(f["params"]["V200"], H0)
        cpred = _c_predicted(cm, np.log10(M200))
        dev = np.log10(f["params"]["c"]) - np.log10(cpred)
        ok = abs(dev) <= scat
        inside += ok
        rows.append({"galaxy": f["galaxy"], "M200": float(M200),
                     "c_fitted": f["params"]["c"], "c_predicted": float(cpred),
                     "deviation_dex": float(dev), "within_scatter": bool(ok),
                     "c_at_bound": f["at_bound"].get("c", False)})

    cost = _prior_cost(fits, curves, galmeta, constants, fiducial, "nfw",
                       lambda vals: (np.log10(vals["c"])
                                     - np.log10(_c_predicted(cm, np.log10(
                                         m200_from_v200(vals["V200"], H0))))) / scat)
    return {
        "status": "ok",
        "relation": {"source": cm["source"], "doi": cm.get("doi", ""),
                     "retrieved": cm["retrieved"], "tier": cm.get("tier", "TIER-UNVERIFIED"),
                     "scatter_dex": scat},
        "n": len(rows),
        "fraction_within_published_scatter": float(inside / len(rows)) if rows else None,
        "median_deviation_dex": float(np.median([r["deviation_dex"] for r in rows])) if rows else None,
        "chi2_cost_of_imposing": cost,
        "reading": ("A high fraction within the scatter, together with a small chi2 cost "
                    "of imposing the relation, means the two nominal NFW parameters carry "
                    "less than two parameters' worth of independent freedom. That is a "
                    "result in favour of halo economy."),
        "per_galaxy": rows,
    }


def bulge_light_fraction(curve):
    """Fraction of the 3.6um light in the bulge, from the tabulated SB profiles.

    table1 quotes only the TOTAL 3.6um luminosity, so a stellar mass built as
    Ydisk * L36_total is wrong for the galaxies that have a bulge, and adding a separate
    bulge term on top of it would double-count the same light. The split has to come
    from table2's surface-brightness profiles:

        f_bul = Int SBbul R dR / (Int SBbul R dR + Int SBdisk R dR)

    by the trapezium rule over the tabulated radii. Then
        M_* = [ Ydisk (1 - f_bul) + Ybul f_bul ] * L36_total,
    which reduces to Ydisk * L36_total when there is no bulge.

    This is an approximation in one respect and the draft says so: SPARC extrapolates the
    disc profile to infinity when computing Vdisk (Lelli et al. 2016, Sect. 3.3), while
    this integral stops at the last tabulated radius. It therefore slightly overstates the
    bulge share. It is used only for the abundance-matching comparison, never in a fit.

    Added S7; the original code read a table1 column 'L36_bulge' that does not exist in
    the catalogue, so the bulge term was silently never applied (DISCREPANCIES.md D19).
    """
    R = np.asarray(curve["R"], float)
    sd = np.abs(np.asarray(curve.get("SBdisk", np.zeros_like(R)), float))
    sb = np.abs(np.asarray(curve.get("SBbul", np.zeros_like(R)), float))
    if len(R) < 2:
        return 0.0
    Ld = float(np.trapezoid(sd * R, R))
    Lb = float(np.trapezoid(sb * R, R))
    tot = Ld + Lb
    return float(Lb / tot) if tot > 0 else 0.0


def _moster_logMstar(logM200, v):
    """log10 m_* from Moster, Naab & White (2013) Eq. 2, evaluated at z = 0.

        m/M = 2 N [ (M/M1)^-beta + (M/M1)^gamma ]^-1

    Their M is M200 with respect to the critical density (their Sect. 2.1), the same mass
    definition models.v_nfw_sq uses, so no mass-definition conversion is applied.
    """
    x = 10.0 ** (np.asarray(logM200, float) - v["log10_M1"])
    ratio = 2.0 * v["N"] / (x ** (-v["beta"]) + x ** v["gamma"])
    return np.log10(ratio) + np.asarray(logM200, float)


def nfw_halo_stellar_mass(fits, galmeta, fiducial, curves=None):
    """M200 against abundance matching. Second, independent external constraint."""
    try:
        rel = ext.require("halo_stellar_mass")
        H0 = ext.require("H0")["value"]
    except ext.ConstantMissing as exc:
        return _blocked("halo_stellar_mass / H0", exc)
    v = rel["value"]
    scat = v.get("scatter_dex")
    # The retrieved relation is a double power law, not the linear log-log form the
    # original template assumed. Both are accepted; the form is named in the data file so
    # that the reader of external_constants.json can see which one was evaluated.
    form = v.get("form", "linear")
    if scat is None:
        return _blocked("halo_stellar_mass.value.scatter_dex", ext.ConstantMissing(
            "the relation was supplied without its scatter, so 'within the published "
            "scatter' has no meaning and the comparison refuses to run"))
    if form == "moster2013":
        for k in ("log10_M1", "N", "beta", "gamma"):
            if k not in v:
                return _blocked("halo_stellar_mass.value", ext.ConstantMissing(
                    f"form 'moster2013' needs {k!r}"))
        predict = lambda lm: float(_moster_logMstar(lm, v))
    elif "logMstar_of_logM200" in v:
        p = v["logMstar_of_logM200"]
        predict = lambda lm: p["a"] + p["b"] * (lm - p["pivot"])
    else:
        return _blocked("halo_stellar_mass.value", ext.ConstantMissing(
            "expected either form='moster2013' with {log10_M1, N, beta, gamma}, or "
            "{'logMstar_of_logM200': {'a','b','pivot'}}; supply one or adapt this "
            "function and log the edit"))

    curves = curves or {}
    rows, inside, no_lum = [], 0, []
    for f in fits:
        if f["status"] != "ok":
            continue
        gal = galmeta.get(f["galaxy"], {})
        L36 = gal.get("L36")  # 3.6um luminosity, from table1; units recorded in metadata
        if L36 is None or not np.isfinite(L36) or L36 <= 0:
            no_lum.append(f["galaxy"])
            continue
        fbul = bulge_light_fraction(curves[f["galaxy"]]) if f["galaxy"] in curves else 0.0
        if not f.get("has_bulge"):
            fbul = 0.0
        Ydisk = f["params"]["Ydisk"]
        Ybul = f["params"].get("Ybul", Ydisk)
        Mstar = (Ydisk * (1.0 - fbul) + Ybul * fbul) * L36
        logM200 = float(np.log10(m200_from_v200(f["params"]["V200"], H0)))
        pred = predict(logM200)
        dev = float(np.log10(Mstar) - pred)
        ok = abs(dev) <= scat
        inside += ok
        rows.append({"galaxy": f["galaxy"], "logM200": logM200,
                     "bulge_light_fraction": float(fbul),
                     "logMstar_fitted": float(np.log10(Mstar)),
                     "logMstar_predicted": float(pred),
                     "deviation_dex": dev, "within_scatter": bool(ok)})
    return {
        "status": "ok",
        "relation": {"source": rel["source"], "doi": rel.get("doi", ""),
                     "retrieved": rel["retrieved"], "scatter_dex": scat, "form": form},
        "n": len(rows),
        "fraction_within_published_scatter": float(inside / len(rows)) if rows else None,
        "median_deviation_dex": (float(np.median([r["deviation_dex"] for r in rows]))
                                 if rows else None),
        "n_excluded_no_luminosity": len(no_lum),
        "note": ("Galaxies without a usable 3.6um luminosity in table1 are excluded and "
                 "the count reflects that; none is filled with a default. The stellar "
                 "mass uses the disc/bulge light split of bulge_light_fraction()."),
        "per_galaxy": rows,
    }


# --- 2. Burkert against the central-surface-density relation ---------------------------
def burkert_surface_density(fits, curves, galmeta, constants, fiducial):
    """rho0 * r_core ~ constant. ASSUMPTIONS.md A3 chose Burkert because this exists to test."""
    try:
        rel = ext.require("burkert_surface_density")
    except ext.ConstantMissing as exc:
        return _blocked("burkert_surface_density", exc)
    v = rel["value"]
    const_val, scat = v.get("log_sigma0"), v.get("scatter_dex")
    if const_val is None or scat is None:
        return _blocked("burkert_surface_density.value", ext.ConstantMissing(
            "expected value = {'log_sigma0': log10(rho0*r_core in Msun/pc^2), "
            "'scatter_dex': ..}"))

    rows, inside = [], 0
    for f in fits:
        if f["status"] != "ok":
            continue
        # rho0 in Msun/pc^3, r_core in kpc -> surface density in Msun/pc^2 needs the
        # kpc->pc factor, applied here once and nowhere else.
        sigma0 = f["params"]["rho0"] * f["params"]["r_core"] * 1.0e3
        dev = np.log10(sigma0) - const_val
        ok = abs(dev) <= scat
        inside += ok
        rows.append({"galaxy": f["galaxy"], "log_sigma0": float(np.log10(sigma0)),
                     "deviation_dex": float(dev), "within_scatter": bool(ok),
                     "at_bound": bool(f["at_bound"].get("rho0") or f["at_bound"].get("r_core"))})

    cost = _prior_cost(fits, curves, galmeta, constants, fiducial, "burkert",
                       lambda vals: (np.log10(vals["rho0"] * vals["r_core"] * 1.0e3)
                                     - const_val) / scat)
    return {
        "status": "ok",
        "relation": {"source": rel["source"], "doi": rel.get("doi", ""),
                     "retrieved": rel["retrieved"], "log_sigma0": const_val,
                     "scatter_dex": scat},
        "n": len(rows),
        "fraction_within_published_scatter": float(inside / len(rows)) if rows else None,
        "median_deviation_dex": float(np.median([r["deviation_dex"] for r in rows])) if rows else None,
        "chi2_cost_of_imposing": cost,
        "reading": ("If the relation holds in the fits at little chi2 cost, the Burkert "
                    "halo's two parameters carry nearer one parameter's worth of freedom, "
                    "and the audit reports the cored halo as more economical than its "
                    "nominal count."),
        "per_galaxy": rows,
    }


# --- the chi2 cost of imposing a relation ---------------------------------------------
def _prior_cost(fits, curves, galmeta, constants, fiducial, model, penalty, max_galaxies=None):
    """Refit with the relation as an extra prior residual; report the chi2 it costs.

    This is measurement (b). The relation is *not* in the primary fit; it is added here
    and the increase in chi2 is the price of obeying it. A small price means the freedom
    was not being used, i.e. the effective count is below the nominal one.
    """
    fits_ok = [f for f in fits if f["status"] == "ok"]
    if max_galaxies:
        fits_ok = fits_ok[:max_galaxies]
    deltas, rows = [], []
    for f in fits_ok:
        name = f["galaxy"]
        if name not in curves or name not in galmeta:
            continue
        curve, gal = curves[name], galmeta[name]
        spec = fitting.param_spec(model, f["has_bulge"], f["run"])
        lo, hi = fitting._bounds_arrays(spec, gal)

        def resid(theta):
            base = fitting._residuals(theta, spec, model, curve, gal, constants, fiducial)
            vals = fitting._unpack(theta, spec)
            try:
                extra = float(penalty(vals))
            except Exception:
                extra = 0.0
            return np.concatenate([base, [extra]])

        x0 = np.clip(np.array([np.log10(f["params"][p["name"]]) if p["log"]
                               else f["params"][p["name"]] for p in spec]), lo, hi)
        try:
            sol = optimize.least_squares(resid, x0, bounds=(lo, hi), method="trf",
                                         max_nfev=4000)
        except Exception:
            continue
        vals = fitting._unpack(sol.x, spec)
        # Report the *data* chi2 under the constrained fit, not the penalised objective:
        # the question is how much worse the curve is fitted, not the penalty's own value.
        data_chi2 = float(np.sum(fitting._residuals(sol.x, spec, model, curve, gal,
                                                    constants, fiducial) ** 2))
        d = data_chi2 - f["chi2"]
        deltas.append(d / max(f["n_data"] - f["P"], 1))
        rows.append({"galaxy": name, "delta_chi2": float(d),
                     "delta_chi2_per_dof": float(deltas[-1])})
    return {
        "n": len(deltas),
        "median_delta_chi2_per_dof": float(np.median(deltas)) if deltas else None,
        "p84_delta_chi2_per_dof": float(np.percentile(deltas, 84)) if deltas else None,
        "fraction_costing_less_than_1_per_dof": float(np.mean(np.array(deltas) < 1.0)) if deltas else None,
        "per_galaxy": rows,
        "meaning": ("delta chi2 per degree of freedom incurred by forcing the fit onto "
                    "the published relation. Small values mean the nominal freedom was "
                    "not being used and the effective parameter count is lower."),
    }


# --- 3. MOND's a0 ----------------------------------------------------------------------
def mond_a0_universality(fits_per_galaxy, shared_result, galmeta):
    """Brief §3's MOND criterion: is a0 consistent with one universal value?

    Measured as the scatter of the per-galaxy a0 (run M-3) against its own per-galaxy
    uncertainty, plus the pre-registered check for systematic variation with galaxy
    properties. Brief §3 lists a systematic correlation as counting *against* MOND, and
    it is reported as such if found -- and reported as absent if not.
    """
    rows = []
    for f in fits_per_galaxy:
        if f["status"] != "ok" or "a0" not in f["params"]:
            continue
        rows.append({"galaxy": f["galaxy"], "a0": f["params"]["a0"],
                     "a0_err": f["errors"].get("a0"),
                     "at_bound": f["at_bound"].get("a0", False)})
    if not rows:
        return {"status": "no per-galaxy a0 fits available"}

    a0 = np.array([r["a0"] for r in rows])
    la0 = np.log10(a0)
    errs = np.array([r["a0_err"] if r["a0_err"] else np.nan for r in rows])
    # Uncertainty in dex, by the delta method, for comparison with the scatter in dex.
    ldex = errs / (a0 * np.log(10.0))

    obs_scatter = float(np.std(la0, ddof=1)) if len(la0) > 1 else None
    med_unc = float(np.nanmedian(ldex)) if np.any(np.isfinite(ldex)) else None

    # Pre-registered correlation tests (METHOD §7.5). Spearman, because none of these
    # relations is expected to be linear and rank correlation does not assume it.
    corr = {}
    for prop in ("L36", "gas_fraction", "surface_brightness", "quality"):
        x, y = [], []
        for r, l in zip(rows, la0):
            v = galmeta.get(r["galaxy"], {}).get(prop)
            if v is not None and np.isfinite(v):
                x.append(float(v)); y.append(float(l))
        if len(x) >= 10:
            rho, p = stats.spearmanr(x, y)
            corr[prop] = {"n": len(x), "spearman_rho": float(rho), "p_value": float(p)}
        else:
            corr[prop] = {"n": len(x), "status": "too few galaxies with this property "
                                                 "recorded in table1; not tested"}
    return {
        "status": "ok",
        "n": len(rows),
        "median_a0": float(np.median(a0)),
        "scatter_dex_observed": obs_scatter,
        "median_uncertainty_dex": med_unc,
        "scatter_exceeds_uncertainty": (None if (obs_scatter is None or med_unc is None)
                                        else bool(obs_scatter > med_unc)),
        "fraction_at_bound": float(np.mean([r["at_bound"] for r in rows])),
        "n_at_bound": int(sum(1 for r in rows if r["at_bound"])),
        # The box itself, so that the figure can draw its edges and the appendix can state
        # it. Fifteen fits come to rest on an edge, and a bound reported as a measurement
        # is exactly the defect this audit criticises elsewhere (referee item 2).
        "search_box": {"lo": fitting.BOUNDS["a0"]["lo"], "hi": fitting.BOUNDS["a0"]["hi"],
                       "unit": "m s^-2",
                       "source": fitting.BOUNDS["a0"]["source"],
                       "n_at_lower_edge": int(sum(
                           1 for r in rows
                           if r["a0"] <= fitting.BOUNDS["a0"]["lo"] * 1.001)),
                       "n_at_upper_edge": int(sum(
                           1 for r in rows
                           if r["a0"] >= fitting.BOUNDS["a0"]["hi"] * 0.999))},
        "scatter_dex_excluding_bound": (
            float(np.std(np.log10([r["a0"] for r in rows if not r["at_bound"]]), ddof=1))
            if sum(1 for r in rows if not r["at_bound"]) > 1 else None),
        "median_a0_excluding_bound": (
            float(np.median([r["a0"] for r in rows if not r["at_bound"]]))
            if any(not r["at_bound"] for r in rows) else None),
        "shared_a0_fit": shared_result,
        "correlations_with_galaxy_properties": corr,
        "reading": ("Brief §3: a0 consistent with a single universal value, with scatter "
                    "compatible with the measurement errors, supports MOND's economy. "
                    "Scatter materially exceeding the uncertainties, or a systematic "
                    "correlation with a galaxy property, counts against it. Both outcomes "
                    "are reported in those words."),
        "per_galaxy": rows,
    }


# --- 4. The bookkeeping test: M/L against stellar population synthesis ------------------
def ml_against_sps(fits_by_model):
    """METHOD §7.5's named bookkeeping test, applied identically to all four models.

    If MOND's smaller parameter count is bought by M/L values that wander outside the SPS
    range while the halo models' stay inside, then MOND's economy is partly bookkeeping,
    and the draft says that in those words (brief §2). The test is symmetric: the same
    numbers are computed for the halo models, and the reverse finding is equally
    reportable.
    """
    try:
        sps = ext.require("sps_ml_36um")
    except ext.ConstantMissing as exc:
        return _blocked("sps_ml_36um", exc)
    v = sps["value"]
    out = {"reference": {"source": sps["source"], "doi": sps.get("doi", ""),
                         "retrieved": sps["retrieved"], "value": v,
                         "tier": sps.get("tier", "TIER-UNVERIFIED")},
           "models": {}}
    for model, fits in fits_by_model.items():
        entry = {}
        for comp, key in (("Ydisk", "disk"), ("Ybul", "bulge")):
            if key not in v:
                entry[comp] = {"status": f"sps_ml_36um.value lacks {key!r}"}
                continue
            centre = v[key]
            scat = v.get("scatter_dex")
            if scat is None:
                entry[comp] = {"status": "sps_ml_36um.value lacks 'scatter_dex'"}
                continue
            vals = [f["params"][comp] for f in fits
                    if f["status"] == "ok" and comp in f["params"]]
            if not vals:
                entry[comp] = {"status": "no fitted values"}
                continue
            d = np.log10(np.array(vals)) - np.log10(centre)
            entry[comp] = {
                "n": len(vals),
                "median_fitted": float(np.median(vals)),
                "sps_centre": float(centre),
                "sps_scatter_dex": float(scat),
                "median_offset_dex": float(np.median(d)),
                "scatter_dex": float(np.std(d, ddof=1)) if len(d) > 1 else None,
                "fraction_within_sps_range": float(np.mean(np.abs(d) <= scat)),
                "fraction_at_bound": float(np.mean([f["at_bound"].get(comp, False)
                                                    for f in fits if f["status"] == "ok"])),
            }
        out["models"][model] = entry
    out["reading"] = (
        "The comparison that matters is between models, not against an absolute "
        "threshold: whether one framework's fitted M/L stay inside the independently "
        "predicted range while another's do not. A high fraction_at_bound is itself a "
        "finding -- it means the M/L box of METHOD §4, not the data, is setting the "
        "value, and the fitted number is a bound rather than a measurement.")
    return out
