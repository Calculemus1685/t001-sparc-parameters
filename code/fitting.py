#!/usr/bin/env python
"""The fitter of METHOD.md §3-§4: bounded least squares, multi-start, Runs A and B.

This module is the single place where a parameter becomes a fitted number. Everything
the audit later counts is declared here, in `param_spec`, so that the parameter count in
the draft is read off the same object the optimiser actually varied. A count maintained
separately from the fitter would drift from it, and brief §5 is explicit that a parameter
you fit is a parameter you count whatever it is called.

Three error sources from brief §7 are handled here and nowhere else, so that each has
exactly one implementation to check:

  D5  the fiducial M/L: applied in models.v_baryons_sq as sqrt(Y/Y_fid), never sqrt(Y).
  D6  inclination: SPARC's Vobs is already inclination-corrected, so floating i in Run B
      *re-deprojects* it by sin(i_cat)/sin(i_fit). It is not divided by sin i afresh.
  D7  distance: R scales as D and the baryonic velocities as sqrt(D) (surface density
      held fixed). Vobs does not scale with D at all -- it is a measured line-of-sight
      quantity -- and scaling it is the error the entry warns about.

Fits are in log10 for every positive-definite scale parameter, linear for D and i. The
bounds of METHOD §4 are transformed with them; nothing is fitted unbounded.
"""
import itertools
import json
import os

import numpy as np
from scipy import optimize

import models

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# --- bounds, exactly as pre-registered in METHOD.md §4 ------------------------------
# 'log' marks parameters fitted in log10. 'source' is carried into the audit's parameter
# table verbatim, so that a bound whose origin is "convention, chosen here" is labelled
# that way in the paper rather than being presented as physics.
BOUNDS = {
    "Ydisk":  {"lo": 0.1,   "hi": 5.0,   "log": True,
               "source": "convention, chosen here; set deliberately wider than the "
                         "stellar-population range so that the mass-to-light comparison "
                         "can fail rather than hold by construction"},
    "Ybul":   {"lo": 0.1,   "hi": 5.0,   "log": True,
               "source": "convention, chosen here; same box as Ydisk"},
    "V200":   {"lo": 10.0,  "hi": 500.0, "log": True,
               "source": "convention, chosen here; spans dwarf to massive spiral"},
    "c":      {"lo": 1.0,   "hi": 100.0, "log": True,
               "source": "convention, chosen here; admits values far outside the "
                         "cosmological concentration-mass relation, because whether "
                         "fits land inside it is the thing being tested"},
    "rho0":   {"lo": 1e-4,  "hi": 1e0,   "log": True,
               "source": "convention, chosen here"},
    "r_core": {"lo": 0.1,   "hi": 100.0, "log": True,
               "source": "convention, chosen here"},
    "a0":     {"lo": 1e-11, "hi": 1e-9,  "log": True,
               "source": "wide box around the retrieved literature value "
                         "(data/external_constants.json)"},
}

# Pre-registered multi-start grid (METHOD §3). Fractions of the log-bound range, fixed
# here so the starts cannot be tuned per galaxy after seeing a fit.
START_FRACTIONS = (0.25, 0.5, 0.75)
MAX_STARTS = 32

ACCEPTABLE, MARGINAL = 2.0, 5.0  # ASSUMPTIONS.md A6 / METHOD §6, fixed before residuals


# --- parameter vector -----------------------------------------------------------------
def param_spec(model, has_bulge, run, fit_a0=False):
    """The parameter vector, declared once and used by both the fitter and the audit.

    `run` is 'A' (distance and inclination held at catalogue values) or 'B' (both floated
    under Gaussian priors from the catalogue's own quoted errors) -- ASSUMPTIONS.md A5.
    `fit_a0` selects METHOD §2's M-3, a0 free per galaxy.

    Returns a list of dicts in optimiser order. Each carries the role and bound source
    that the audit's parameter table prints, so the table cannot disagree with the fit.
    """
    spec = [{"name": "Ydisk", "role": "stellar mass-to-light ratio, disc", **BOUNDS["Ydisk"]}]
    if has_bulge:
        spec.append({"name": "Ybul", "role": "stellar mass-to-light ratio, bulge",
                     **BOUNDS["Ybul"]})
    for p in models.MODELS[model]["halo_params"]:
        role = {"V200": "halo virial velocity", "c": "halo concentration",
                "rho0": "halo central density", "r_core": "halo core radius"}[p]
        spec.append({"name": p, "role": role, **BOUNDS[p]})
    if fit_a0:
        if models.MODELS[model]["kind"] != "mond":
            raise ValueError("fit_a0 applies only to the MOND model")
        spec.append({"name": "a0", "role": "MOND acceleration scale, fitted per galaxy "
                                           "(run M-3: a0 free per galaxy)", **BOUNDS["a0"]})
    if run == "B":
        # Nuisance parameters. Counted, because brief §5 says a fitted parameter is a
        # counted parameter whatever it is called; the prior is recorded as the source of
        # the bound, not as grounds for omitting it from P.
        spec.append({"name": "D", "role": "distance (nuisance, Gaussian prior)",
                     "log": False, "prior": "gaussian",
                     "source": "SPARC table1 value and its quoted error"})
        spec.append({"name": "inc", "role": "inclination (nuisance, Gaussian prior)",
                     "log": False, "prior": "gaussian",
                     "source": "SPARC table1 value and its quoted error"})
    elif run != "A":
        raise ValueError(f"run must be 'A' or 'B', got {run!r}")
    return spec


def _bounds_arrays(spec, gal):
    lo, hi = [], []
    for p in spec:
        if p["name"] == "D":
            lo.append(max(1e-3, gal["D"] - 5.0 * gal["eD"])); hi.append(gal["D"] + 5.0 * gal["eD"])
        elif p["name"] == "inc":
            # Truncated to (0, 90] per METHOD §4; sin i is undefined as a correction at 0.
            lo.append(max(5.0, gal["inc"] - 5.0 * gal["einc"])); hi.append(min(90.0, gal["inc"] + 5.0 * gal["einc"]))
        else:
            lo.append(np.log10(p["lo"]) if p["log"] else p["lo"])
            hi.append(np.log10(p["hi"]) if p["log"] else p["hi"])
    return np.array(lo, float), np.array(hi, float)


def _unpack(theta, spec):
    out = {}
    for v, p in zip(theta, spec):
        out[p["name"]] = 10.0**v if p["log"] else v
    return out


def _starts(spec, gal, lo, hi):
    """Deterministic multi-start grid. Nuisance parameters start at catalogue values."""
    axes = []
    for k, p in enumerate(spec):
        if p["name"] in ("D", "inc"):
            axes.append([gal["D"] if p["name"] == "D" else gal["inc"]])
        elif p["name"] == "Ybul":
            axes.append([None])  # tied to Ydisk's start; decouples during the fit
        else:
            axes.append([lo[k] + f * (hi[k] - lo[k]) for f in START_FRACTIONS])
    grid = []
    for combo in itertools.product(*axes):
        combo = list(combo)
        for k, p in enumerate(spec):
            if p["name"] == "Ybul":
                combo[k] = combo[[q["name"] for q in spec].index("Ydisk")]
        grid.append(np.array(combo, float))
        if len(grid) >= MAX_STARTS:
            break
    return grid


# --- the curve under a trial distance and inclination ---------------------------------
def rescale_curve(curve, D_fit, inc_fit, gal):
    """Apply the Run-B nuisance parameters. DISCREPANCIES.md D6 and D7 live here.

    D7: radius scales as D, baryonic velocities as sqrt(D) at fixed surface density.
        Vobs is a measured quantity and does not scale with D.
    D6: Vobs is *already* inclination-corrected at the catalogue inclination, so trying a
        different inclination re-deprojects it by sin(i_cat)/sin(i_fit). Dividing by
        sin i again would apply the correction twice.
    """
    f = D_fit / gal["D"]
    s = np.sqrt(f)
    k = np.sin(np.radians(gal["inc"])) / np.sin(np.radians(inc_fit))
    return {
        "R": curve["R"] * f,
        "Vobs": curve["Vobs"] * k,
        "eV": curve["eV"] * k,
        "Vgas": curve["Vgas"] * s,
        "Vdisk": curve["Vdisk"] * s,
        "Vbul": curve["Vbul"] * s,
    }


def predict(model, curve, gal, values, constants, fiducial):
    """Predicted V (km/s) and the diagnostics the audit reports rather than swallows."""
    if "D" in values or "inc" in values:
        c = rescale_curve(curve, values.get("D", gal["D"]), values.get("inc", gal["inc"]), gal)
    else:
        c = curve
    vbar_sq = models.v_baryons_sq(c, values["Ydisk"], values.get("Ybul", 0.0),
                                  fiducial["Ydisk_fid"], fiducial["Ybul_fid"])
    consts = dict(constants)
    if "a0" in values:  # M-3: a0 fitted per galaxy, in m/s^2, converted once
        consts["a0_internal"] = models.a0_to_internal(values["a0"])
    halo = {p: values[p] for p in models.MODELS[model]["halo_params"]}
    vsq = models.v_model_sq(model, c["R"], vbar_sq, halo, consts)
    n_neg = int(np.sum(vsq < 0))
    return np.sqrt(np.clip(vsq, 0.0, None)), c, n_neg


def _residuals(theta, spec, model, curve, gal, constants, fiducial):
    vals = _unpack(theta, spec)
    vmod, c, _ = predict(model, curve, gal, vals, constants, fiducial)
    res = [(c["Vobs"] - vmod) / c["eV"]]
    # Prior terms enter the residual vector, so chi2 is the sum of squares throughout and
    # the Jacobian covariance below includes the priors' curvature.
    if "D" in vals and gal["eD"] > 0:
        res.append(np.array([(vals["D"] - gal["D"]) / gal["eD"]]))
    if "inc" in vals and gal["einc"] > 0:
        res.append(np.array([(vals["inc"] - gal["inc"]) / gal["einc"]]))
    return np.concatenate(res)


# --- one galaxy -----------------------------------------------------------------------
def fit_galaxy(model, curve, gal, constants, fiducial, run="A", fit_a0=False):
    """Fit one model to one galaxy. Returns fitted values, uncertainties and diagnostics.

    Multi-start is not decoration: METHOD §3 records that the NFW V200-c valley is
    degenerate and that a single start silently reports whichever point on the valley
    floor it happened to reach. `n_starts_better_than_first` measures how often that
    would have happened, and the synthetic validation reports it.
    """
    has_bulge = bool(np.any(np.asarray(curve["Vbul"], float) != 0.0))
    spec = param_spec(model, has_bulge, run, fit_a0=fit_a0)
    lo, hi = _bounds_arrays(spec, gal)

    best, first_cost, n_better = None, None, 0
    for x0 in _starts(spec, gal, lo, hi):
        x0 = np.clip(x0, lo, hi)
        try:
            sol = optimize.least_squares(
                _residuals, x0, bounds=(lo, hi), method="trf",
                args=(spec, model, curve, gal, constants, fiducial),
                max_nfev=4000,
            )
        except Exception:
            continue
        if first_cost is None:
            first_cost = sol.cost
        elif sol.cost < first_cost - 1e-9:
            n_better += 1
        if best is None or sol.cost < best.cost:
            best = sol
    if best is None:
        return {"galaxy": gal["name"], "model": model, "run": run, "status": "failed",
                "reason": "every start raised in least_squares"}

    vals = _unpack(best.x, spec)
    n_data = int(len(curve["R"]))
    P = len(spec)
    chi2 = float(2.0 * best.cost)
    dof = max(n_data - P, 1)
    red = chi2 / dof

    # Parameter uncertainties from the Jacobian at the optimum (METHOD §3). Reported as
    # None where the Jacobian is singular, rather than as a number from a pseudo-inverse
    # that would look like a measurement.
    try:
        JTJ = best.jac.T @ best.jac
        cov = np.linalg.inv(JTJ)
        sig = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        sig = np.full(P, np.nan)
    errs = {}
    for k, p in enumerate(spec):
        if not np.isfinite(sig[k]):
            errs[p["name"]] = None
        elif p["log"]:
            errs[p["name"]] = float(vals[p["name"]] * np.log(10.0) * sig[k])  # delta method
        else:
            errs[p["name"]] = float(sig[k])

    at_bound = {}
    for k, p in enumerate(spec):
        span = hi[k] - lo[k]
        at_bound[p["name"]] = bool(span > 0 and (best.x[k] - lo[k] < 1e-4 * span
                                                 or hi[k] - best.x[k] < 1e-4 * span))

    vmod, c_used, n_neg = predict(model, curve, gal, vals, constants, fiducial)
    vbar_sq = models.v_baryons_sq(c_used, vals["Ydisk"], vals.get("Ybul", 0.0),
                                  fiducial["Ydisk_fid"], fiducial["Ybul_fid"])

    return {
        "galaxy": gal["name"], "model": model, "run": run, "status": "ok",
        "fit_a0_per_galaxy": bool(fit_a0),
        "has_bulge": has_bulge,
        "params": {p["name"]: float(vals[p["name"]]) for p in spec},
        "errors": errs,
        "at_bound": at_bound,
        "P": P,
        "n_data": n_data,
        "chi2": chi2,
        "chi2_reduced": float(red),
        "band": ("acceptable" if red < ACCEPTABLE else
                 "marginal" if red <= MARGINAL else "unacceptable"),
        # AIC/BIC with the Gaussian-likelihood constant dropped; only differences between
        # models on the same galaxy are used, and the constant cancels there.
        "AIC": float(chi2 + 2 * P),
        "BIC": float(chi2 + P * np.log(n_data)),
        "n_starts_better_than_first": int(n_better),
        "n_points_negative_vsq": int(n_neg),
        "n_points_nonpositive_gbar": int(models.n_nonpositive_gbar(c_used["R"], vbar_sq)),
        "optimality": float(best.optimality),
    }


def fit_sample(model, curves, galmeta, constants, fiducial, run="A", fit_a0=False,
               galaxies=None):
    """Fit one model to every galaxy. Galaxies lacking metadata are skipped, not defaulted."""
    out, skipped = [], []
    for name in (galaxies if galaxies is not None else sorted(curves)):
        if name not in galmeta:
            skipped.append({"galaxy": name, "reason": "absent from table1"})
            continue
        gal = galmeta[name]
        if run == "B" and not (gal.get("eD", 0) > 0 and gal.get("einc", 0) > 0):
            # ASSUMPTIONS.md A5: Run B is restricted to the subsample with quoted errors,
            # and the restriction is reported rather than papered over with a default.
            skipped.append({"galaxy": name, "reason": "no quoted distance/inclination error"})
            continue
        out.append(fit_galaxy(model, curves[name], gal, constants, fiducial,
                              run=run, fit_a0=fit_a0))
    return {"model": model, "run": run, "fit_a0_per_galaxy": bool(fit_a0),
            "fits": out, "skipped": skipped}


def profile_a0(curves, galmeta, constants, fiducial, a0_grid, run="A", galaxies=None):
    """METHOD §2 run M-2: one a0 shared by the whole sample.

    Implemented as a profile rather than a joint optimisation over ~200 galaxies at once:
    at each trial a0 every galaxy is fitted with a0 held fixed, and the total chi2 is
    summed. The minimum over the grid is the shared-a0 solution. This is transparent and
    its resolution is the grid spacing, which is reported with the result.
    """
    scan = []
    for a0 in a0_grid:
        consts = dict(constants, a0_internal=models.a0_to_internal(a0))
        res = fit_sample("mond", curves, galmeta, consts, fiducial, run=run, galaxies=galaxies)
        ok = [f for f in res["fits"] if f["status"] == "ok"]
        scan.append({"a0": float(a0),
                     "chi2_total": float(sum(f["chi2"] for f in ok)),
                     "n_galaxies": len(ok)})
    best = min(scan, key=lambda s: s["chi2_total"])
    return {"scan": scan, "best_a0": best["a0"], "chi2_total": best["chi2_total"],
            "grid_resolution_dex": float(np.log10(a0_grid[1] / a0_grid[0])) if len(a0_grid) > 1 else None,
            "note": "a0 shared sample-wide: +1 parameter to the sample total, not per galaxy"}
