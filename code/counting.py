#!/usr/bin/env python
"""P and N: the arithmetic that is the object of this study.

N is counted under the two conventions pre-registered in METHOD.md §5, and both are
reported everywhere a count appears. Neither is claimed to be the right one. The gap
between them is a real uncertainty in the audit, and collapsing it into a single number
would misrepresent the precision of every ratio built on it.

  N1  raw: every tabulated velocity point. The field's usual implicit convention. It
      overcounts, because adjacent points along one curve are correlated through the
      observing beam and, in the interpolated inner regions of some curves, are not
      independent measurements at all (RUBRIC §1.3).
  N2  beam-limited: thinned to one point per beam FWHM in radius, per galaxy. Where the
      catalogue carries no beam information for a galaxy, METHOD §5's declared fallback
      is one point per 2 kpc, and the substitution is logged as DISCREPANCIES.md D9 with
      the number of galaxies affected -- not silently filled with a default.

N2 is a coarse implementation of RUBRIC §1.3 and the draft says so: it treats correlation
as a step function of separation, which it is not.

P is read from fitting.param_spec, the same object the optimiser varies, so the count in
the paper cannot drift from the fit that produced the numbers.
"""
import os

import numpy as np

import fitting
import models

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

FALLBACK_THINNING_KPC = 2.0  # METHOD §5, declared in advance


def find_beam_column(meta):
    """Resolve a beam/resolution column from the VizieR header, or return None.

    Returns None rather than guessing. The caller reports how many galaxies that affects.
    """
    for c in meta["table1"]["columns"]:
        hay = (c["name"] + " " + c.get("description", "")).lower()
        if "beam" in hay or "hpbw" in hay or "fwhm" in hay or "resolution" in hay:
            return c["name"]
    return None


def thin_to_scale(R, scale):
    """Greedy thinning: keep the innermost point, then every point >= `scale` beyond the
    last kept one. Deterministic, and independent of which end you start from only up to
    the usual off-by-one of greedy selection -- which is why the convention (start at the
    innermost point) is stated here rather than left implicit."""
    R = np.asarray(R, float)
    if len(R) == 0 or not np.isfinite(scale) or scale <= 0:
        return len(R)
    order = np.argsort(R)
    kept, last = 0, -np.inf
    for r in R[order]:
        if r - last >= scale:
            kept += 1
            last = r
    return kept


def count_N(curves, galmeta, meta, beam_col=None):
    """N1 and N2 per galaxy and summed, with the fallback usage reported."""
    beam_col = beam_col if beam_col is not None else find_beam_column(meta)
    per, used_fallback, no_scale = {}, [], []
    for name, c in curves.items():
        n1 = int(len(c["R"]))
        gal = galmeta.get(name, {})
        scale = None
        if beam_col is not None and np.isfinite(gal.get("beam_kpc", np.nan)):
            scale = float(gal["beam_kpc"])
        if scale is None or scale <= 0:
            scale = FALLBACK_THINNING_KPC
            used_fallback.append(name)
        n2 = thin_to_scale(c["R"], scale)
        per[name] = {"N1": n1, "N2": int(n2), "thinning_scale_kpc": float(scale),
                     "scale_source": "fallback (2 kpc)" if name in used_fallback else "beam"}
    return {
        "beam_column_found": beam_col,
        "per_galaxy": per,
        "N1_total": int(sum(v["N1"] for v in per.values())),
        "N2_total": int(sum(v["N2"] for v in per.values())),
        "n_galaxies": len(per),
        "n_galaxies_using_fallback": len(used_fallback),
        "galaxies_using_fallback": sorted(used_fallback),
        "fallback_scale_kpc": FALLBACK_THINNING_KPC,
        "deviation_note": (
            "DISCREPANCIES.md D9: where the beam scale was unavailable the declared "
            "fallback of one point per 2 kpc was substituted. The count of affected "
            "galaxies is n_galaxies_using_fallback."
            if used_fallback else
            "Beam information available for every galaxy; no fallback used."),
        "caveat": ("N2 treats correlation as a step function of radial separation, which "
                   "it is not. It is a coarse implementation of RUBRIC §1.3, not an exact "
                   "one."),
    }


def count_P(model, curves, galmeta, run="A", a0_mode="fixed", galaxies=None):
    """Total fitted parameters for one model over the sample.

    a0_mode is METHOD §2's three MOND runs:
      'fixed'      M-1, a0 held at the retrieved literature value: contributes 0.
      'shared'     M-2, one a0 for the whole sample: contributes +1 to the sample total.
      'per_galaxy' M-3, a0 free per galaxy: contributes +1 per galaxy.

    The per-galaxy count is *summed*, not multiplied by the sample size, because whether
    Ybul exists is a property of the galaxy (METHOD §2, footnote dagger).
    """
    names = galaxies if galaxies is not None else sorted(set(curves) & set(galmeta))
    per, n_bulge = {}, 0
    fit_a0 = (model == "mond" and a0_mode == "per_galaxy")
    for name in names:
        has_bulge = bool(np.any(np.asarray(curves[name]["Vbul"], float) != 0.0))
        n_bulge += has_bulge
        spec = fitting.param_spec(model, has_bulge, run, fit_a0=fit_a0)
        per[name] = {"P": len(spec), "has_bulge": has_bulge,
                     "names": [p["name"] for p in spec]}
    total = int(sum(v["P"] for v in per.values()))
    shared = 1 if (model == "mond" and a0_mode == "shared") else 0
    return {
        "model": model, "run": run, "a0_mode": a0_mode,
        "n_galaxies": len(names),
        "n_galaxies_with_bulge": int(n_bulge),
        "P_per_galaxy_total": total,
        "P_shared_sample_wide": shared,
        "P_total": total + shared,
        "P_per_galaxy_range": [int(min(v["P"] for v in per.values())) if per else 0,
                               int(max(v["P"] for v in per.values())) if per else 0],
        "per_galaxy": per,
    }


def field_convention_count(model, n_galaxies, n_bulge):
    """The field's own preferred count, reported beside mine (brief §6.4).

    The brief states the field's conventions: for halo fits "two halo parameters plus one
    M/L per galaxy"; for MOND "one universal constant". Both are reproduced here as the
    field states them, and the difference from my count is attributed to a named cause in
    each row so a reader can see exactly where the two conventions part company.
    """
    if model in ("nfw", "burkert", "piso"):
        return {"P_total": 3 * n_galaxies,
                "statement": "two halo parameters plus one M/L per galaxy",
                "differences_from_this_audit": [
                    f"bulge M/L: {n_bulge} galaxies carry a second, independently fitted "
                    "M/L that the field's phrase does not mention",
                    "Run B nuisance parameters: distance and inclination are fitted under "
                    "priors in the published fits this convention describes, and brief §5 "
                    "counts a fitted parameter whatever it is called",
                ]}
    if model == "mond":
        return {"P_total": 1,
                "statement": "one universal constant",
                "differences_from_this_audit": [
                    f"one M/L per galaxy is fitted in every published MOND fit of this "
                    f"sample, adding {n_galaxies} parameters the phrase does not mention",
                    f"bulge M/L adds a further {n_bulge}",
                    "the interpolating function is an unfixed choice inside MOND "
                    "(ASSUMPTIONS.md A4), counted here as a discrete framework degree of "
                    "freedom rather than as a continuous parameter",
                    "Run B nuisance parameters, as for the halo models",
                ]}
    if model == "baryons":
        return {"P_total": n_galaxies,
                "statement": "one M/L per galaxy; no halo and no interpolating function",
                "differences_from_this_audit": [
                    f"bulge M/L adds {n_bulge}",
                    "Run B nuisance parameters, as for the halo models",
                ]}
    raise KeyError(model)


def ratios(P, N):
    """N/P, reported as a ratio. Nothing is inferred from its size beyond METHOD §8."""
    return None if not P else float(N) / float(P)
