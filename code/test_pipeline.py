#!/usr/bin/env python
"""Self-contained test suite. Run this FIRST, before touching the real catalogue.

    python code/test_pipeline.py

Why this file exists
--------------------
`DISCREPANCIES.md` D12 records the largest open risk in this project: no module in
`code/` has ever been executed, because the sessions that wrote it had no interpreter.
Import errors, signature mismatches between modules written in different sessions, and
ordinary logic bugs are all possible and none has been excluded. This suite exists to
convert that risk into a five-second answer.

It needs no network and no SPARC data. It fabricates a catalogue in VizieR's own TSV
format inside a temporary directory, points the pipeline's path constants at it, and
drives the whole chain: parse -> role resolution -> metadata -> fits -> counts ->
validation -> effective count -> audit -> figures -> draft.

**Nothing this file produces is physics.** The fabricated catalogue is not SPARC, the
fabricated constants are not measurements, and both are written to a temporary directory
that is deleted afterwards -- never to `data/`. Every fabricated value is stamped
SYNTHETIC in its own source field, so that if one ever escaped into a result it would be
visible immediately rather than passing as a retrieved number. This is a test of the
plumbing, not a rehearsal of the analysis.

Two classes of test
-------------------
1. **Physics identities.** Limits with known closed forms: NFW's speed at the virial
   radius must be exactly V200; both cored profiles must approach a uniform-density core;
   all three MOND interpolating functions must reduce to Newton at high acceleration and
   to sqrt(g_bar*a0) at low. These catch sign errors, unit errors and algebra errors that
   a smoke test would not.
2. **Round trips and plumbing.** Noiseless recovery: a curve generated from a model with
   known parameters, fitted by the same model, must return chi2 ~ 0. Then every module in
   sequence, to catch the signature mismatches D12 warns about.

Exit code is 0 only if every test passes.
"""
import json
import os
import shutil
import sys
import tempfile
import traceback

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)

RESULTS = []


def check(name, fn):
    try:
        detail = fn()
        RESULTS.append((True, name, detail or ""))
        print(f"  PASS  {name}" + (f"  [{detail}]" if detail else ""), flush=True)
    except Exception as exc:
        RESULTS.append((False, name, f"{type(exc).__name__}: {exc}"))
        print(f"  FAIL  {name}\n        {type(exc).__name__}: {exc}", flush=True)
        if os.environ.get("T001_TRACE"):
            traceback.print_exc()


def close(a, b, tol, what):
    a, b = float(a), float(b)
    scale = max(abs(a), abs(b), 1e-30)
    if abs(a - b) / scale > tol:
        raise AssertionError(f"{what}: {a!r} vs {b!r}, relative difference "
                             f"{abs(a - b) / scale:.3e} > {tol:.3e}")


# =====================================================================================
# 1. Physics identities
# =====================================================================================
def t_nfw_virial():
    """At r = r200 the NFW circular speed must be exactly V200, for any concentration.

    This is the definition of V200, so a failure means the profile or the virial
    convention is wrong -- and it would shift every fitted (V200, c) pair and every
    comparison against the concentration-mass relation.
    """
    import models
    H0 = 0.070  # km/s/kpc, SYNTHETIC test value; not a measurement
    for c in (2.0, 5.0, 12.0, 40.0):
        for V200 in (30.0, 120.0, 300.0):
            r200 = V200 / (10.0 * H0)
            v2 = models.v_nfw_sq(np.array([r200]), V200, c, H0)[0]
            close(np.sqrt(v2), V200, 1e-10, f"V(r200) at c={c}, V200={V200}")
    return "V(r200) == V200 for 12 (c, V200) pairs"


def t_cored_uniform_core():
    """Both cored profiles must approach a uniform-density core, at the correct rate.

    M(r) -> (4pi/3) rho0 r^3 as s = r/r_core -> 0. Asserting equality at a finite s is
    not a test of that limit: the leading correction is a known non-zero number, so a
    tight tolerance fails on correct code and a loose one passes on wrong code. What is
    testable is the *approach*, and its coefficient is fixed by the algebra:

        Burkert     M/M_core = 1 - (3/4) s   + O(s^3)
        pseudo-iso  M/M_core = 1 - (3/5) s^2 + O(s^4)

    from the series of [ln(1+s) + (1/2)ln(1+s^2) - arctan(s)] = (2/3)s^3 - (1/2)s^4
    and of [s - arctan(s)] = s^3/3 - s^5/5. Checking the coefficient and the power
    checks the closed form, the unit conversion and the G factor together, which
    equality at one radius does not.

    Rewritten in S7 after the original assertion failed on correct code
    (DISCREPANCIES.md D17).
    """
    import models
    rho0, rc = 0.05, 3.0  # Msun/pc^3, kpc  -- SYNTHETIC test values
    rho0_kpc3 = rho0 * models.MSUN_PC3_TO_MSUN_KPC3
    cases = ((models.v_burkert_sq, "burkert", 0.75, 1), (models.v_piso_sq, "piso", 0.60, 2))
    for fn, label, coeff, power in cases:
        for s in (1e-2, 1e-3):
            r = s * rc
            M = fn(np.array([r]), rho0, rc)[0] * r / models.G
            M_core = (4.0 * np.pi / 3.0) * rho0_kpc3 * r ** 3
            deficit = 1.0 - M / M_core
            close(deficit / s ** power, coeff, 2e-2,
                  f"{label} core-limit approach at s={s:g} "
                  f"(expected deficit {coeff:g}*s^{power})")
        # and the limit itself, at a radius where the deficit is negligible
        r = 1e-5 * rc
        M = fn(np.array([r]), rho0, rc)[0] * r / models.G
        close(M, (4.0 * np.pi / 3.0) * rho0_kpc3 * r ** 3, 1e-4,
              f"{label} enclosed mass in the core")
    return "M -> (4pi/3) rho0 r^3 for both cored profiles, at the predicted rate"


# The leading correction to g_obs^2 / (g_bar a0) in the deep-MOND regime, per
# interpolating function: (coefficient, power of y). Derived from the inverse of each
# mu in ASSUMPTIONS.md A4:
#   simple    R = 1 + sqrt(y) + y/2 + ...
#   standard  R = 1 + y/2 + O(y^2)
#   rar       R = 1 + sqrt(y) + (5/12) y + ...
DEEP_MOND_APPROACH = {"simple": (1.0, 0.5), "standard": (0.5, 1.0), "rar": (1.0, 0.5)}


def t_mond_limits():
    """Every interpolating function: Newtonian at high acceleration, sqrt(g a0) at low.

    nu(y) -> 1 as y -> inf, and R(y) = g_obs^2/(g_bar a0) -> 1 as y -> 0. As with the
    cored profiles, the deep limit is approached at a rate the algebra fixes, so the
    test asserts the rate as well as the limit. A function failing the deep limit would
    not be a MOND interpolating function at all; one failing the *rate* would be the
    wrong algebraic inverse of its mu, which is the error a limit test alone misses.

    Rewritten in S7 after the original assertion failed on correct code
    (DISCREPANCIES.md D17).
    """
    import models
    a0 = 1.2e-10 * models.MS2_PER_KMS2_KPC  # SYNTHETIC; the real value is retrieved
    for name, nu in models.NU_FUNCTIONS.items():
        close(nu(np.array([1e8]))[0], 1.0, 1e-6, f"{name}: Newtonian limit")
        coeff, power = DEEP_MOND_APPROACH[name]
        for y in (1e-6, 1e-8):
            g_bar = y * a0
            g_obs = nu(np.array([y]))[0] * g_bar
            R = g_obs ** 2 / (g_bar * a0)
            close((R - 1.0) / y ** power, coeff, 2e-2,
                  f"{name}: deep-MOND approach at y={y:g} "
                  f"(expected excess {coeff:g}*y^{power})")
        y = 1e-14
        g_bar = y * a0
        g_obs = nu(np.array([y]))[0] * g_bar
        close(g_obs ** 2, g_bar * a0, 1e-6, f"{name}: deep-MOND limit")
    return (f"all {len(models.NU_FUNCTIONS)} functions: nu->1, g_obs^2->g_bar*a0, "
            "each at the predicted rate")


def t_baryon_signs():
    """A tabulated inward (negative) component must stay inward in the quadrature.

    DISCREPANCIES.md D8. Squaring blindly would flip an inward gas contribution outward;
    the V*|V| form preserves it.
    """
    import models
    curve = {"Vgas": np.array([-30.0]), "Vdisk": np.array([40.0]),
             "Vbul": np.array([0.0])}
    got = models.v_baryons_sq(curve, 0.5, 0.7, 0.5, 0.7)[0]
    close(got, -900.0 + 1600.0, 1e-12, "signed quadrature")
    if models.v_baryons_sq({"Vgas": np.array([-30.0]), "Vdisk": np.array([0.0]),
                            "Vbul": np.array([0.0])}, 0.5, 0.7, 0.5, 0.7)[0] >= 0:
        raise AssertionError("a purely inward gas contribution came out non-negative; "
                             "the sign convention has been lost")
    return "inward components stay inward"


def t_fiducial_scaling():
    """V = sqrt(Y/Y_fid) * V_tab, applied once. DISCREPANCIES.md D5."""
    import models
    curve = {"Vgas": np.array([0.0]), "Vdisk": np.array([100.0]), "Vbul": np.array([0.0])}
    yf = 0.5
    close(models.v_baryons_sq(curve, yf, 1.0, yf, 1.0)[0], 1e4, 1e-12,
          "disc contribution at Y = Y_fid must equal the tabulated value")
    close(models.v_baryons_sq(curve, 2 * yf, 1.0, yf, 1.0)[0], 2e4, 1e-12,
          "doubling Y must double V^2")
    return "Y/Y_fid applied once, linearly in V^2"


def t_rescale_identities():
    """Run-B nuisance rescaling. DISCREPANCIES.md D6 and D7."""
    import fitting
    curve = {"R": np.array([1.0, 2.0, 4.0]), "Vobs": np.array([50.0, 70.0, 80.0]),
             "eV": np.array([3.0, 3.0, 3.0]), "Vgas": np.array([10.0, 20.0, 25.0]),
             "Vdisk": np.array([40.0, 55.0, 60.0]), "Vbul": np.array([0.0, 0.0, 0.0])}
    gal = {"name": "SYNTHETIC", "D": 10.0, "eD": 1.0, "inc": 60.0, "einc": 3.0}

    same = fitting.rescale_curve(curve, gal["D"], gal["inc"], gal)
    for k in curve:
        if np.max(np.abs(same[k] - curve[k])) > 1e-12:
            raise AssertionError(f"rescaling at catalogue values changed {k}; it must be "
                                 "the identity")
    f = 1.44
    s = fitting.rescale_curve(curve, gal["D"] * f, gal["inc"], gal)
    close(s["R"][1], curve["R"][1] * f, 1e-12, "R scales as D")
    close(s["Vdisk"][1], curve["Vdisk"][1] * np.sqrt(f), 1e-12, "Vbaryon scales as sqrt(D)")
    close(s["Vobs"][1], curve["Vobs"][1], 1e-12, "Vobs must NOT scale with D")

    i2 = 75.0
    m = fitting.rescale_curve(curve, gal["D"], i2, gal)
    k = np.sin(np.radians(gal["inc"])) / np.sin(np.radians(i2))
    close(m["Vobs"][1], curve["Vobs"][1] * k, 1e-12,
          "Vobs re-deprojects by sin(i_cat)/sin(i_fit), not by 1/sin(i)")
    close(m["Vgas"][1], curve["Vgas"][1], 1e-12, "baryons do not move with inclination")
    return "identity at catalogue values; D and i scalings each applied once"


# =====================================================================================
# 2. A fabricated catalogue
# =====================================================================================
GALAXIES = [
    # name,      D,   e_D, inc, e_inc, L36,  MHI, SBeff, Q, n_pts, bulge
    ("SYNTH-A",  10.0, 1.0, 60.0, 3.0, 12.0, 3.0, 800.0, 1, 14, False),
    ("SYNTH-B",  20.0, 2.5, 45.0, 5.0, 40.0, 8.0, 1500.0, 1, 20, True),
    ("SYNTH-C",   5.0, 0.5, 75.0, 2.0,  1.2, 1.5, 200.0, 2, 9, False),
    ("SYNTH-D",  35.0, 4.0, 55.0, 4.0, 90.0, 20.0, 2200.0, 1, 24, True),
    ("SYNTH-E",   8.0, 0.8, 80.0, 3.0,  0.6, 0.9, 120.0, 3, 7, False),
    ("SYNTH-F",  15.0, 1.5, 38.0, 6.0, 25.0, 6.0, 1100.0, 2, 17, False),
]


def write_fake_catalogue(data):
    """Write a VizieR-format TSV pair. Not SPARC; every galaxy name says so."""
    raw = os.path.join(data, "raw")
    os.makedirs(raw, exist_ok=True)
    rng = np.random.default_rng(4242)

    t1_cols = [("Galaxy", "", "Galaxy name"), ("D", "Mpc", "Distance"),
               ("e_D", "Mpc", "Error on Distance"), ("Inc", "deg", "Inclination"),
               ("e_Inc", "deg", "Error on Inclination"),
               ("L36", "10+9solLum", "Luminosity at 3.6um"),
               ("MHI", "10+9solMass", "Total HI mass"),
               ("SBeff", "solLum/pc2", "Effective surface brightness"),
               ("Q", "", "Quality flag")]
    lines = [f"#Column {n} ({u}) {d}" for n, u, d in t1_cols]
    lines += ["#", "\t".join(n for n, _, _ in t1_cols),
              "\t".join(u for _, u, _ in t1_cols),
              "\t".join("-" * max(4, len(n)) for n, _, _ in t1_cols)]
    for (nm, D, eD, inc, einc, L, MHI, SB, Q, _, _) in GALAXIES:
        lines.append("\t".join([nm, f"{D}", f"{eD}", f"{inc}", f"{einc}", f"{L}",
                                f"{MHI}", f"{SB}", f"{Q}"]))
    with open(os.path.join(raw, "table1_vizier.tsv"), "w") as fh:
        fh.write("\n".join(lines) + "\n")

    t2_cols = [("Galaxy", "", "Galaxy name"), ("Rad", "kpc", "Galactocentric radius"),
               ("Vobs", "km/s", "Observed circular velocity"),
               ("e_Vobs", "km/s", "Error on Vobs"),
               ("Vgas", "km/s", "Gas circular velocity"),
               ("Vdisk", "km/s", "Disk circular velocity at fiducial M/L"),
               ("Vbul", "km/s", "Bulge circular velocity at fiducial M/L"),
               ("SBdisk", "solLum/pc2", "Disk surface brightness"),
               ("SBbul", "solLum/pc2", "Bulge surface brightness")]
    lines = [f"#Column {n} ({u}) {d}" for n, u, d in t2_cols]
    lines += ["#", "\t".join(n for n, _, _ in t2_cols),
              "\t".join(u for _, u, _ in t2_cols),
              "\t".join("-" * max(4, len(n)) for n, _, _ in t2_cols)]
    for (nm, D, _, _, _, L, _, _, _, npts, bulge) in GALAXIES:
        rr = np.linspace(0.5, 0.5 + 1.6 * npts, npts)
        vflat = 40.0 + 25.0 * np.log10(L + 1.0)
        vd = vflat * 0.7 * np.sqrt(rr / (rr + 1.5))
        vg = vflat * 0.30 * np.sqrt(rr / (rr + 6.0))
        vg[0] = -abs(vg[0])  # one inward gas point, to exercise the sign convention
        vb = vflat * 0.45 * np.exp(-rr / 2.0) if bulge else np.zeros_like(rr)
        vobs = np.sqrt(vd**2 + vg * np.abs(vg) + vb**2 + (0.8 * vflat) ** 2 * rr / (rr + 3.0))
        ev = np.full_like(rr, 4.0) + rng.uniform(0, 2, npts)
        sbd = 800.0 * np.exp(-rr / 2.0)
        sbb = (4000.0 * np.exp(-rr / 0.6)) if bulge else np.zeros_like(rr)
        for k in range(npts):
            lines.append("\t".join([nm, f"{rr[k]:.4f}", f"{vobs[k]:.4f}", f"{ev[k]:.4f}",
                                    f"{vg[k]:.4f}", f"{vd[k]:.4f}", f"{vb[k]:.4f}",
                                    f"{sbd[k]:.4f}", f"{sbb[k]:.4f}"]))
    with open(os.path.join(raw, "table2_vizier.tsv"), "w") as fh:
        fh.write("\n".join(lines) + "\n")

    # Fabricated gates. Every 'source' field says SYNTHETIC so that a value escaping
    # into a result would be obvious rather than passing as a retrieved number.
    with open(os.path.join(data, "fiducial.json"), "w") as fh:
        json.dump({"Ydisk_fid": 0.5, "Ybul_fid": 0.7, "band": "3.6um",
                   "source": "SYNTHETIC TEST VALUE -- not read from any paper"}, fh)
    S = "SYNTHETIC TEST VALUE -- not a measurement, not retrieved from any source"
    with open(os.path.join(data, "external_constants.json"), "w") as fh:
        json.dump({
            "a0": {"value": 1.2e-10, "unit": "m s^-2", "source": S, "retrieved": "1970-01-01"},
            "H0": {"value": 0.070, "unit": "km s^-1 kpc^-1", "source": S, "retrieved": "1970-01-01"},
            "sps_ml_36um": {"value": {"disk": 0.5, "bulge": 0.7, "scatter_dex": 0.11},
                            "unit": "Msun/Lsun", "source": S, "retrieved": "1970-01-01"},
            "concentration_mass": {"value": {"a": 0.905, "b": -0.101, "pivot": 12.0,
                                             "scatter_dex": 0.11},
                                   "unit": "dimensionless", "source": S, "retrieved": "1970-01-01"},
            "halo_stellar_mass": {"value": {"logMstar_of_logM200":
                                            {"a": 10.0, "b": 1.5, "pivot": 12.0},
                                            "scatter_dex": 0.2},
                                  "unit": "log10 Msun", "source": S, "retrieved": "1970-01-01"},
            "burkert_surface_density": {"value": {"log_sigma0": 2.15, "scatter_dex": 0.2},
                                        "unit": "log10(Msun/pc^2)", "source": S,
                                        "retrieved": "1970-01-01"},
        }, fh)
    return raw


def redirect(data, erg):
    """Point every module's path constants at the temporary directories."""
    import sparc_io, external_constants, validate, selfcheck, figures, make_draft
    sparc_io.RAW = os.path.join(data, "raw")
    sparc_io.META = os.path.join(data, "metadata.json")
    sparc_io.FIDUCIAL = os.path.join(data, "fiducial.json")
    external_constants.PATH = os.path.join(data, "external_constants.json")
    validate.OUT = erg
    validate.VALIDATION = os.path.join(erg, "validation.json")
    selfcheck.OUT = erg
    figures.FIGDIR = os.path.join(erg, "figures")
    import symmetry as _symmetry
    _symmetry.RESULTS = erg
    import nu_spread as _nu_spread
    _nu_spread.RESULTS = erg
    make_draft.RESULTS = erg
    make_draft.REPORT = os.path.join(erg, "report")
    make_draft.TEX = os.path.join(make_draft.REPORT, "draft.tex")
    os.makedirs(erg, exist_ok=True)


# =====================================================================================
# 3. The pipeline, end to end
# =====================================================================================
STATE = {}


def t_parse_and_roles():
    """Parse the fabricated catalogue and check that column roles resolve correctly.

    Role resolution is by description matching and returns the FIRST match, so a
    catalogue that lists e_Vobs before Vobs would silently bind the wrong column. This
    asserts the binding rather than trusting it -- if it fails against the real catalogue,
    that is the finding, and the fix is one `find(...)` call.
    """
    import sparc_io
    t1, t2, meta = sparc_io.load_tables()
    curves, role = sparc_io.galaxy_curves(t2, meta)
    for want, got in (("Rad", role["R"]), ("Vobs", role["Vobs"]), ("e_Vobs", role["eV"]),
                      ("Vgas", role["Vgas"]), ("Vdisk", role["Vdisk"]), ("Vbul", role["Vbul"]),
                      ("SBdisk", role["SBdisk"]), ("SBbul", role["SBbul"])):
        if got != want:
            raise AssertionError(f"role resolution bound {want!r} to column {got!r}")
    if len(curves) != len(GALAXIES):
        raise AssertionError(f"{len(curves)} curves parsed, expected {len(GALAXIES)}")
    STATE.update(t1=t1, t2=t2, meta=meta, curves=curves)
    return f"{len(curves)} curves, all 6 roles bound correctly"


def t_galmeta():
    import run_all
    galmeta, dropped, _roles = run_all.build_galmeta(STATE["t1"], STATE["meta"])
    if len(galmeta) != len(GALAXIES):
        raise AssertionError(f"{len(galmeta)} galaxies with metadata, {dropped}")
    g = galmeta["SYNTH-B"]
    for k, v in (("D", 20.0), ("eD", 2.5), ("inc", 45.0), ("einc", 5.0)):
        close(g[k], v, 1e-12, f"SYNTH-B {k}")
    for k in ("L36", "quality", "surface_brightness", "gas_fraction"):
        if k not in g:
            raise AssertionError(f"build_galmeta did not resolve {k!r}; the pre-registered "
                                 "correlation tests of METHOD 7.5 need it")
    STATE["galmeta"] = galmeta
    return "6 galaxies, all nuisance and correlation fields resolved"


def t_gates_refuse():
    """The gates must refuse when their input is absent. A gate that silently passes is
    worse than no gate, because the pre-registration then exists only on paper."""
    import external_constants as ext, sparc_io, validate
    saved = ext.PATH
    ext.PATH = os.path.join(tempfile.gettempdir(), "t001-absent-nothing-here.json")
    try:
        ext.require("a0")
        raise AssertionError("external_constants.require returned a value with no file")
    except ext.ConstantMissing:
        pass
    finally:
        ext.PATH = saved

    saved_f = sparc_io.FIDUCIAL
    sparc_io.FIDUCIAL = os.path.join(tempfile.gettempdir(), "t001-absent-fiducial.json")
    try:
        sparc_io.require_fiducial()
        raise AssertionError("require_fiducial returned a value with no file")
    except RuntimeError:
        pass
    finally:
        sparc_io.FIDUCIAL = saved_f

    saved_v = validate.VALIDATION
    validate.VALIDATION = os.path.join(tempfile.gettempdir(), "t001-absent-validation.json")
    try:
        validate.require_validation()
        raise AssertionError("require_validation passed with no validation on disk")
    except validate.ValidationMissing:
        pass
    finally:
        validate.VALIDATION = saved_v
    return "all three gates refuse when their input is absent"


def t_constants():
    import external_constants as ext, models, sparc_io
    fiducial = sparc_io.require_fiducial()
    STATE["fiducial"] = fiducial
    STATE["constants"] = {"H0_km_s_kpc": ext.require("H0")["value"],
                          "a0_internal": models.a0_to_internal(ext.require("a0")["value"]),
                          "nu_name": "simple"}
    if not all(ext.available().values()):
        raise AssertionError(f"not every constant loaded: {ext.available()}")
    return "6 constants loaded, fiducial loaded"


def t_param_spec():
    """P must equal what the audit claims, for every model and both runs."""
    import fitting
    expect = {  # (model, has_bulge, run) -> P
        ("baryons", False, "A"): 1, ("baryons", True, "A"): 2,
        ("nfw", False, "A"): 3, ("nfw", True, "A"): 4,
        ("burkert", False, "A"): 3, ("burkert", True, "A"): 4,
        ("mond", False, "A"): 1, ("mond", True, "A"): 2,
        ("nfw", False, "B"): 5, ("mond", True, "B"): 4,
    }
    for (model, bulge, run), want in expect.items():
        got = len(fitting.param_spec(model, bulge, run))
        if got != want:
            raise AssertionError(f"P({model}, bulge={bulge}, run {run}) = {got}, want {want}")
    if len(fitting.param_spec("mond", False, "A", fit_a0=True)) != 2:
        raise AssertionError("MOND run M-3 must add exactly one parameter")
    for p in fitting.param_spec("nfw", True, "B"):
        if "source" not in p or not p["source"]:
            raise AssertionError(f"parameter {p['name']} carries no bound source; the "
                                 "audit's parameter table requires one for every row")
    return "P correct for 11 (model, bulge, run) combinations; every bound has a source"


def t_noiseless_roundtrip():
    """The strongest test here: generate noiseless data from a model, fit with the same
    model, and require chi2 ~ 0.

    A perfect fit exists by construction, so a large chi2 means the fitter cannot reach
    its own generating model -- a bug in the model, the parameterisation, the bounds or
    the multi-start. NFW is checked on chi2 only and not on parameter recovery, because
    its V200-c valley is genuinely degenerate and the pre-registration says so.
    """
    import fitting
    curves, galmeta = STATE["curves"], STATE["galmeta"]
    constants, fiducial = STATE["constants"], STATE["fiducial"]
    name = "SYNTH-A"
    curve, gal = dict(curves[name]), galmeta[name]

    truths = {
        "burkert": {"Ydisk": 0.62, "rho0": 0.043, "r_core": 4.1},
        "nfw": {"Ydisk": 0.55, "V200": 95.0, "c": 9.5},
        "mond": {"Ydisk": 0.71},
        "baryons": {"Ydisk": 0.88},
    }
    worst = 0.0
    for model, truth in truths.items():
        vmod, _, _ = fitting.predict(model, curve, gal, truth, constants, fiducial)
        synth = dict(curve, Vobs=vmod, eV=np.full_like(vmod, 2.0))
        fit = fitting.fit_galaxy(model, synth, gal, constants, fiducial, run="A")
        if fit["status"] != "ok":
            raise AssertionError(f"{model}: fit failed: {fit.get('reason')}")
        if fit["chi2_reduced"] > 0.05:
            raise AssertionError(f"{model}: reduced chi2 = {fit['chi2_reduced']:.4g} on "
                                 "noiseless data generated by this same model; a perfect "
                                 "fit exists and the fitter did not find it")
        worst = max(worst, fit["chi2_reduced"])
        if model in ("burkert", "mond", "baryons"):
            for k, v in truth.items():
                if abs(np.log10(fit["params"][k]) - np.log10(v)) > 0.05:
                    raise AssertionError(
                        f"{model}: recovered {k} = {fit['params'][k]:.4g}, true {v:.4g}")
    return f"4 models recovered from noiseless data; worst reduced chi2 {worst:.2e}"


def t_counting():
    import counting
    curves, galmeta, meta = STATE["curves"], STATE["galmeta"], STATE["meta"]
    N = counting.count_N(curves, galmeta, meta)
    expected_N1 = sum(g[9] for g in GALAXIES)
    if N["N1_total"] != expected_N1:
        raise AssertionError(f"N1 = {N['N1_total']}, expected {expected_N1}")
    if not 0 < N["N2_total"] <= N["N1_total"]:
        raise AssertionError(f"N2 = {N['N2_total']} is not in (0, N1]")
    P = counting.count_P("nfw", curves, galmeta, run="A")
    n_bulge = sum(1 for g in GALAXIES if g[10])
    want = 3 * len(GALAXIES) + n_bulge
    if P["P_total"] != want:
        raise AssertionError(f"P(nfw) = {P['P_total']}, expected {want}")
    if counting.count_P("mond", curves, galmeta, a0_mode="shared")["P_shared_sample_wide"] != 1:
        raise AssertionError("shared a0 must add exactly 1 to the sample total")
    f = counting.field_convention_count("mond", len(GALAXIES), n_bulge)
    if f["P_total"] != 1 or not f["differences_from_this_audit"]:
        raise AssertionError("the field-convention row must be 1 with named differences")
    return f"N1={N['N1_total']}, N2={N['N2_total']}, P(nfw)={P['P_total']}"


def t_validate():
    import validate, selfcheck
    val = validate.main(STATE["curves"], STATE["galmeta"], STATE["constants"],
                        STATE["fiducial"], n_recovery=6, n_contamination=3)
    for key in ("recovery", "contamination_matrix", "separability", "failure_condition"):
        if key not in val:
            raise AssertionError(f"validation output lacks {key!r}")
    if not os.path.exists(validate.VALIDATION):
        raise AssertionError("validation.json was not written; the gate cannot open")
    validate.require_validation()
    STATE["validation"] = val
    sc = selfcheck.main(STATE["meta"], STATE["curves"], STATE["galmeta"],
                        STATE["fiducial"], validation=val)
    ids = [e["id"] for e in sc["entries"]]
    for want in ("D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10"):
        if want not in ids:
            raise AssertionError(f"selfcheck did not report {want}")
    for e in sc["entries"]:
        if e["id"] in ("D5", "D6", "D7") and e["status"].startswith("OPEN"):
            raise AssertionError(f"{e['id']} failed its invariant: {e['found']}")
    STATE["selfcheck"] = sc
    return f"validation written; {len(ids)} self-checks, D5/D6/D7 pass"


def t_fits_and_audit():
    import audit as audit_mod, effective, external_constants as ext, fitting
    curves, galmeta = STATE["curves"], STATE["galmeta"]
    constants, fiducial = STATE["constants"], STATE["fiducial"]
    gal_list = sorted(set(curves) & set(galmeta))

    results, per_model = {}, {}
    for model in ("baryons", "nfw", "burkert", "piso", "mond"):
        for run in ("A", "B"):
            results[f"{model}|{run}"] = fitting.fit_sample(
                model, curves, galmeta, constants, fiducial, run=run, galaxies=gal_list)
        per_model[model] = results[f"{model}|A"]["fits"]

    m3 = fitting.fit_sample("mond", curves, galmeta, constants, fiducial,
                            run="A", fit_a0=True, galaxies=gal_list)
    grid = np.logspace(-11, -9, 5)
    shared = fitting.profile_a0(curves, galmeta, constants, fiducial, grid, galaxies=gal_list)
    if shared["best_a0"] is None:
        raise AssertionError("profile_a0 returned no best value")

    counts = audit_mod.counts_block(
        curves, galmeta, STATE["meta"],
        [("baryons", "fixed"), ("nfw", "fixed"), ("burkert", "fixed"),
         ("mond", "fixed"), ("mond", "shared"), ("mond", "per_galaxy")])
    summaries = [audit_mod.fit_summary(r) for r in results.values()]

    # The symmetric cross-tests write results/symmetry.json, which make_draft gates on.
    import symmetry
    sym = symmetry.main({"runs": results, "mond_shared_a0": shared,
                         "mond_per_galaxy_a0": m3})
    for key in ("mond_a0", "nfw_c", "burkert_sigma0"):
        if sym["scatter"].get(key, {}).get("status") != "ok":
            raise AssertionError(f"symmetry.scatter[{key}] did not compute")
    if sym["cost"]["mond_a0_at_literature_value"].get("status") != "ok":
        raise AssertionError("symmetry.cost for a0 did not compute")

    # MOND under all three declared interpolating functions (METHOD 2).
    import nu_spread
    nu = nu_spread.run(curves, galmeta, constants, fiducial, galaxies=gal_list)
    if set(nu["functions"]) != {"simple", "standard", "rar"}:
        raise AssertionError(f"nu_spread ran {sorted(nu['functions'])}, expected three")

    eff = {
        "nfw_concentration_mass": effective.nfw_concentration_mass(
            per_model["nfw"], curves, galmeta, constants, fiducial),
        "nfw_halo_stellar_mass": effective.nfw_halo_stellar_mass(
            per_model["nfw"], galmeta, fiducial, curves=curves),
        "burkert_surface_density": effective.burkert_surface_density(
            per_model["burkert"], curves, galmeta, constants, fiducial),
        "mond_a0_universality": effective.mond_a0_universality(m3["fits"], shared, galmeta),
        "ml_against_sps": effective.ml_against_sps(per_model),
    }
    for k, v in eff.items():
        if v.get("status") not in ("ok", None) and "models" not in v:
            raise AssertionError(f"effective.{k} returned status {v.get('status')}: "
                                 f"{v.get('detail', '')}")
    obj = audit_mod.assemble(counts, summaries, eff, STATE["validation"], ext.provenance())
    for d in ("deliverable_1_framework_boundary", "deliverable_2_parameter_tables",
              "deliverable_3_and_4_counts", "deliverable_5_effective_count"):
        if d not in obj:
            raise AssertionError(f"audit lacks {d}")
    # The MOND parameter table must carry an a0 row -- the silent failure logged as D12.
    mond_tables = [k for k in obj["deliverable_2_parameter_tables"] if k.startswith("mond|")]
    if not mond_tables:
        raise AssertionError("no MOND parameter table was emitted")
    for key in mond_tables:
        if not any(r["symbol"] == "a0" for r in obj["deliverable_2_parameter_tables"][key]):
            raise AssertionError(f"MOND parameter table {key} has no a0 row")
    json.dump(obj, open(os.path.join(STATE["erg"], "audit.json"), "w"), indent=2)
    STATE.update(audit=obj, per_model=per_model, gal_list=gal_list)
    return f"10 model/run fits, audit assembled, {len(mond_tables)} MOND tables with a0"


def t_figures():
    import figures
    made = figures.make_all(STATE["audit"], STATE["validation"], STATE["per_model"],
                            STATE["curves"], STATE["galmeta"], STATE["constants"],
                            STATE["fiducial"])
    absent = [k for k, v in made.items() if v is None]
    if absent:
        raise AssertionError(f"figures not produced: {absent}")
    return f"{len(made)} figures written"


def t_draft():
    import make_draft
    json.dump(STATE["selfcheck"], open(os.path.join(STATE["erg"], "selfcheck.json"), "w"))
    data = STATE["data"]
    json.dump({"entries": [{"file": "SYNTHETIC", "url": "none", "bytes": 0,
                            "sha256": "0" * 64}]},
              open(os.path.join(data, "download_log.json"), "w"))
    saved = make_draft.ROOT
    make_draft.ROOT = os.path.dirname(data)
    try:
        # data/ is read from make_draft.ROOT, so point it at the temp tree.
        os.makedirs(os.path.join(make_draft.ROOT, "data"), exist_ok=True)
        tex = make_draft.build(write_pdf=False)
    finally:
        make_draft.ROOT = saved
    body = open(tex).read()
    if r"\claim{" not in body:
        raise AssertionError("no claim label in the draft; brief 7 requires one per "
                             "headline claim")
    # Section headings are ordinary English (WRITING.md 2), so they are checked by their
    # \label, which is stable, rather than by their wording, which is not.
    required = [r"\label{sec:counts}", r"\label{sec:effective}", r"\label{sec:resolve}",
                r"\label{sec:symmetry}", r"\label{sec:one}", r"\label{sec:cannot}",
                r"\section*{Summary in plain language}", r"\section*{References}"]
    absent = [k for k in required if k not in body]
    if absent:
        raise AssertionError(f"the draft is missing core section(s): {absent}")
    # MISSING markers are counted and reported, not treated as a failure: on a six-galaxy
    # fabricated set a genuinely absent number (a singular Jacobian, an empty subsample)
    # is expected, and failing here would drown the signal this suite exists to give.
    # On the REAL run, every marker is a number the pipeline did not produce and must be
    # chased down before the draft is shown to anyone.
    # The definition line is "\newcommand{\missing}[1]{...}" -- it contains "\missing}",
    # not "\missing{", so it is not counted and must not be subtracted. Subtracting it
    # produced a negative marker count, i.e. it could hide one genuine marker (S7,
    # DISCREPANCIES.md D17).
    n_missing = body.count(r"\missing{")
    return (f"draft.tex generated, {len(body)} chars, {n_missing} MISSING marker(s) "
            "(expected on a toy set; chase every one on the real run)")


# =====================================================================================
def main():
    print("T001 pipeline self-test. Nothing here is physics; the catalogue is fabricated.\n")

    print("Physics identities:")
    for name, fn in (("NFW: V(r200) == V200", t_nfw_virial),
                     ("cored profiles: uniform-density core", t_cored_uniform_core),
                     ("MOND: Newtonian and deep limits", t_mond_limits),
                     ("baryons: inward components stay inward", t_baryon_signs),
                     ("fiducial M/L applied once", t_fiducial_scaling),
                     ("distance and inclination rescaling", t_rescale_identities)):
        check(name, fn)

    tmp = tempfile.mkdtemp(prefix="t001-selftest-")
    try:
        data, erg = os.path.join(tmp, "data"), os.path.join(tmp, "results")
        os.makedirs(data, exist_ok=True)
        write_fake_catalogue(data)
        redirect(data, erg)
        STATE.update(data=data, erg=erg)

        print("\nPipeline, on a fabricated catalogue:")
        for name, fn in (("parse and resolve column roles", t_parse_and_roles),
                         ("build galaxy metadata", t_galmeta),
                         ("gates refuse when input is absent", t_gates_refuse),
                         ("load constants and fiducial", t_constants),
                         ("parameter vectors and P", t_param_spec),
                         ("noiseless round trip, 4 models", t_noiseless_roundtrip),
                         ("N and P counting", t_counting),
                         ("validation and self-checks", t_validate),
                         ("fits, effective count, audit", t_fits_and_audit),
                         ("figures", t_figures),
                         ("draft generation", t_draft)):
            check(name, fn)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    n_fail = sum(1 for ok, _, _ in RESULTS if not ok)
    print(f"\n{len(RESULTS) - n_fail}/{len(RESULTS)} passed.")
    if n_fail:
        print("\nFailures:")
        for ok, name, detail in RESULTS:
            if not ok:
                print(f"  {name}: {detail}")
        print("\nSet T001_TRACE=1 for tracebacks.")
        print("DISCREPANCIES.md D12 predicted this: the pipeline was written without an "
              "interpreter. Fix, rerun, and log what was wrong.")
    else:
        print("The plumbing works on fabricated data. That is NOT a result about SPARC, "
              "and it does not retire D12 -- a bug this suite does not probe is still a "
              "bug. Proceed to the real catalogue.")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
