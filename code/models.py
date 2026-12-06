#!/usr/bin/env python
"""The four rotation-curve models of brief §1, and the unit system they share.

Models, exactly as pre-registered in METHOD.md §2:

  (iv) baryons  -- Vbar alone; the null baseline that is expected to fail
  (i)  nfw      -- NFW halo + baryons
  (ii) burkert  -- Burkert cored halo + baryons  (ASSUMPTIONS.md A3)
       piso     -- pseudo-isothermal, the declared robustness variant of (ii)
  (iii) mond    -- MOND with a declared interpolating function (ASSUMPTIONS.md A4)

Two rules govern this file and are the reason it can be written before the data are
seen:

1. **No literature value is hard-coded.** a0 and H0 are arguments, supplied by
   `external_constants.py` from a retrieved source. There is no default. A model that
   needs a constant and is not given one raises.
2. **No fiducial mass-to-light ratio is hard-coded.** The baryonic components are
   rescaled as V = sqrt(Y / Y_fid) * V_tab, with Y_fid read from data/fiducial.json
   via sparc_io.require_fiducial(). Using sqrt(Y) instead is the double-application
   error logged as DISCREPANCIES.md D5, and the signature here makes it impossible to
   omit Y_fid by accident.

Unit system, fixed here and used everywhere downstream:
  radius            kpc
  velocity          km/s
  density           Msun / pc^3
  acceleration      (km/s)^2 / kpc   [a0 is supplied in m/s^2 and converted once, here]
  mass              Msun

The conversion constants are computed from astropy.constants rather than typed, so a
unit slip is a failure of astropy rather than of memory (DISCREPANCIES.md D4).
"""
import numpy as np
from astropy import constants as const
from astropy import units as u

# --- unit system ---------------------------------------------------------------------
# G in (km/s)^2 * kpc / Msun.
G = float((const.G * u.Msun / u.kpc).to(u.km**2 / u.s**2).value)
# One m/s^2 expressed in (km/s)^2 / kpc, for converting a0 exactly once.
MS2_PER_KMS2_KPC = float((1.0 * u.m / u.s**2).to(u.km**2 / u.s**2 / u.kpc).value)
# Msun/pc^3 expressed in Msun/kpc^3.
MSUN_PC3_TO_MSUN_KPC3 = float((1.0 * u.Msun / u.pc**3).to(u.Msun / u.kpc**3).value)


def a0_to_internal(a0_ms2):
    """Convert a0 from m/s^2 to (km/s)^2/kpc. The only place a0 changes units."""
    return float(a0_ms2) * MS2_PER_KMS2_KPC


# --- baryons -------------------------------------------------------------------------
def v_baryons_sq(curve, Ydisk, Ybul, Ydisk_fid, Ybul_fid):
    """Squared baryonic circular speed, in (km/s)^2.

    SPARC tabulates Vgas, Vdisk, Vbul as circular-speed contributions, and tabulates
    them signed: a negative entry means the component's contribution to the centripetal
    acceleration is inward, which happens for gas in the inner regions of some galaxies.
    Squaring blindly turns that inward contribution outward. The V*|V| form preserves
    the sign of the contribution while giving V^2 in magnitude, and is the convention
    stated by Lelli et al. (2016) -- to be verified against the paper by the executing
    session and logged as DISCREPANCIES.md D8, not taken on trust from this comment.

    Vdisk and Vbul are tabulated at fiducial mass-to-light ratios; the contribution at
    ratio Y scales as (Y/Y_fid) in the *square*, i.e. sqrt(Y/Y_fid) in velocity.
    """
    vg = np.asarray(curve["Vgas"], dtype=float)
    vd = np.asarray(curve["Vdisk"], dtype=float)
    vb = np.asarray(curve["Vbul"], dtype=float)
    return (
        vg * np.abs(vg)
        + (Ydisk / Ydisk_fid) * vd * np.abs(vd)
        + (Ybul / Ybul_fid) * vb * np.abs(vb)
    )


# --- halo profiles -------------------------------------------------------------------
def v_nfw_sq(r, V200, c, H0):
    """NFW halo contribution, (km/s)^2.

    rho(r) = rho_s / [(r/rs)(1+r/rs)^2];  c = r200/rs.
    M(r) = 4 pi rho_s rs^3 [ln(1+r/rs) - (r/rs)/(1+r/rs)], V^2 = G M(r)/r.

    r200 follows from V200 by the definition of the virial radius, r200 = V200/(10 H0),
    which is where H0 enters. H0 is an argument in km/s/kpc; there is no default,
    because the choice of H0 is a cosmological input to a halo fit and hiding it as a
    literal here would put an unlogged parameter into the count (brief §6.2).
    """
    r = np.asarray(r, dtype=float)
    r200 = V200 / (10.0 * H0)
    x = np.clip(r / r200, 1e-12, None)
    cx = c * x
    mu_c = np.log1p(c) - c / (1.0 + c)
    return V200**2 * (np.log1p(cx) - cx / (1.0 + cx)) / (x * mu_c)


def v_burkert_sq(r, rho0, r_core):
    """Burkert (1995) cored halo, (km/s)^2. rho0 in Msun/pc^3, r_core in kpc.

    rho(r) = rho0 r0^3 / [(r + r0)(r^2 + r0^2)]
    M(r)   = 2 pi rho0 r0^3 [ ln(1 + r/r0) + (1/2) ln(1 + (r/r0)^2) - arctan(r/r0) ]
    """
    r = np.asarray(r, dtype=float)
    rho0_kpc3 = rho0 * MSUN_PC3_TO_MSUN_KPC3
    s = np.clip(r / r_core, 1e-12, None)
    M = (
        2.0
        * np.pi
        * rho0_kpc3
        * r_core**3
        * (np.log1p(s) + 0.5 * np.log1p(s**2) - np.arctan(s))
    )
    return G * M / np.clip(r, 1e-12, None)


def v_piso_sq(r, rho0, r_core):
    """Pseudo-isothermal sphere, (km/s)^2. The declared variant of ASSUMPTIONS.md A3.

    rho(r) = rho0 / [1 + (r/rc)^2];  V^2 = 4 pi G rho0 rc^2 [1 - (rc/r) arctan(r/rc)].

    Note for the audit: the enclosed mass diverges as r -> inf, so any *total* halo mass
    quoted for this profile depends on a truncation radius that is not fitted here and
    would be an undeclared parameter if one were quoted. None is quoted.
    """
    r = np.asarray(r, dtype=float)
    rho0_kpc3 = rho0 * MSUN_PC3_TO_MSUN_KPC3
    s = np.clip(r / r_core, 1e-12, None)
    return 4.0 * np.pi * G * rho0_kpc3 * r_core**2 * (1.0 - np.arctan(s) / s)


# --- MOND ----------------------------------------------------------------------------
# nu(y) is the inverse-form interpolating function: g_obs = nu(g_bar/a0) * g_bar.
# Each is the exact algebraic inverse of the mu given in ASSUMPTIONS.md A4, except "rar",
# which is defined directly in nu form in the literature it comes from.
def _nu_simple(y):
    """Inverse of mu(x) = x/(1+x)."""
    y = np.clip(y, 1e-30, None)
    return 0.5 * (1.0 + np.sqrt(1.0 + 4.0 / y))


def _nu_standard(y):
    """Inverse of mu(x) = x/sqrt(1+x^2)."""
    y = np.clip(y, 1e-30, None)
    return np.sqrt(0.5 * (1.0 + np.sqrt(1.0 + 4.0 / y**2)))


def _nu_rar(y):
    """nu(y) = 1/(1 - exp(-sqrt(y))), the form used in the RAR literature."""
    y = np.clip(y, 1e-30, None)
    return 1.0 / (1.0 - np.exp(-np.sqrt(y)))


NU_FUNCTIONS = {"simple": _nu_simple, "standard": _nu_standard, "rar": _nu_rar}


def v_mond_sq(r, vbar_sq, a0_internal, nu_name):
    """MOND circular speed squared, (km/s)^2.

    g_bar = Vbar^2 / r ; g_obs = nu(g_bar/a0) g_bar ; V^2 = g_obs r.

    vbar_sq may be negative at small radii where the tabulated gas contribution is
    inward. g_bar is then negative and the interpolating function is undefined. Those
    points are returned as the Newtonian value, and the count of such points is the
    caller's business to report -- see fitting.py, which records it per galaxy so that
    it appears in the audit rather than being silently swallowed here.
    """
    r = np.clip(np.asarray(r, dtype=float), 1e-12, None)
    nu = NU_FUNCTIONS[nu_name]
    g_bar = vbar_sq / r
    out = np.array(vbar_sq, dtype=float, copy=True)
    pos = g_bar > 0
    out[pos] = nu(g_bar[pos] / a0_internal) * g_bar[pos] * r[pos]
    return out


def n_nonpositive_gbar(r, vbar_sq):
    """Points where g_bar <= 0, i.e. where MOND is applied Newtonian-ly. Reported."""
    r = np.clip(np.asarray(r, dtype=float), 1e-12, None)
    return int(np.sum((vbar_sq / r) <= 0))


# --- model registry ------------------------------------------------------------------
# Each entry declares its *halo* parameters only; Ydisk (and Ybul where a bulge is
# present) are added per galaxy by fitting.py, because whether Ybul exists is a property
# of the galaxy and not of the model (METHOD.md §2, footnote dagger).
MODELS = {
    "baryons": {"halo_params": [], "kind": "newtonian"},
    "nfw": {"halo_params": ["V200", "c"], "kind": "halo"},
    "burkert": {"halo_params": ["rho0", "r_core"], "kind": "halo"},
    "piso": {"halo_params": ["rho0", "r_core"], "kind": "halo"},
    "mond": {"halo_params": [], "kind": "mond"},
}


def v_model_sq(model, r, vbar_sq, halo_values, constants):
    """Total predicted V^2 for `model`. `halo_values` maps the names in MODELS.

    `constants` must carry 'H0_km_s_kpc' for nfw, and 'a0_internal' plus 'nu_name' for
    mond. A missing constant raises rather than defaulting (rule 1 of the module
    docstring).
    """
    if model == "baryons":
        return vbar_sq
    if model == "nfw":
        if "H0_km_s_kpc" not in constants:
            raise RuntimeError(
                "NFW needs H0 (km/s/kpc). Supply it from data/external_constants.json; "
                "there is no default (ASSUMPTIONS.md A8, rule 1)."
            )
        return vbar_sq + v_nfw_sq(r, halo_values["V200"], halo_values["c"],
                                  constants["H0_km_s_kpc"])
    if model == "burkert":
        return vbar_sq + v_burkert_sq(r, halo_values["rho0"], halo_values["r_core"])
    if model == "piso":
        return vbar_sq + v_piso_sq(r, halo_values["rho0"], halo_values["r_core"])
    if model == "mond":
        for k in ("a0_internal", "nu_name"):
            if k not in constants:
                raise RuntimeError(
                    f"MOND needs {k!r}. a0 comes from a retrieved source via "
                    "data/external_constants.json; there is no default "
                    "(ASSUMPTIONS.md A8, rule 1)."
                )
        return v_mond_sq(r, vbar_sq, constants["a0_internal"], constants["nu_name"])
    raise KeyError(f"unknown model {model!r}; known: {sorted(MODELS)}")
