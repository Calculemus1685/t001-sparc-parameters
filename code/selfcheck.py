#!/usr/bin/env python
"""Brief §7 / DISCREPANCIES.md D3-D9, as executable checks rather than assertions.

The brief names the standard error sources for this kind of work and requires that each
be worked explicitly and the result logged **whether or not it finds anything**. A search
that finds nothing is a logged entry, not an absent one, so every check below returns a
record with its own verdict and none of them is allowed to return nothing.

Most of these are invariant tests on this project's own code: if the fiducial M/L were
applied twice, or the inclination correction applied afresh to an already-corrected Vobs,
or the distance scaling applied to radius but not velocity, then a specific numerical
identity would fail. Testing the identity is stronger than reading the source and
believing it, which is what brief §7 is warning against.

Writes results/selfcheck.json. Each entry is transcribed into DISCREPANCIES.md by the
executing session, keeping its number.
"""
import json
import os

import numpy as np

import fitting
import models
import counting

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results")

TOL = 1e-9
PREMISES = os.path.join(ROOT, "data", "premises.json")


def load_premises():
    """Factual premises read out of the paper, or {} if none have been recorded.

    DISCREPANCIES.md D14: three of these checks verify that the code does what it intends
    while resting on a premise about the catalogue that the check itself cannot reach. A
    green check on a false premise is worse than no check, because it converts an open
    question into an apparently closed one. So the premise must be *recorded*, with the
    sentence it was read from and where, before the dependent check may close. This
    function is the only way a check learns that its premise has been established, and an
    absent file leaves every dependent check OPEN.
    """
    if not os.path.exists(PREMISES):
        return {}
    with open(PREMISES) as fh:
        return json.load(fh)


def _premise_ok(premises, key):
    rec = premises.get(key)
    if not isinstance(rec, dict) or not rec.get("established"):
        return False, f"premise {key!r} not recorded in data/premises.json"
    for f in ("location", "quote"):
        if not rec.get(f):
            return False, f"premise {key!r} recorded without its {f}"
    return True, {"location": rec["location"], "quote": rec["quote"],
                  "source": premises.get("source", {}).get("cite", "unstated")}


def _entry(num, title, expected, found, passed, protocol):
    return {"id": f"D{num}", "title": title, "expected": expected, "found": found,
            "status": "resolved" if passed else "OPEN -- investigate before any claim",
            "search_protocol": protocol}


def d3_counts(meta):
    """Catalogue row and galaxy counts against the counts stated in the paper."""
    c = meta["counts"]
    paper = c["paper_states"]
    unread = [k for k, v in paper.items() if v is None]
    if unread:
        return _entry(3, "catalogue counts against Lelli et al. 2016",
                      "the galaxy and curve-point counts stated in the paper",
                      {"catalogue": {k: c[k] for k in ("table1_unique_galaxies",
                                                       "table2_rows", "table2_unique_galaxies")},
                       "paper": paper,
                       "note": f"paper values not yet read for {unread}; "
                               "sparc_io.PAPER_COUNTS must be filled from the retrieved "
                               "paper before this check means anything"},
                      False,
                      "compared catalogue counts with sparc_io.PAPER_COUNTS")
    agree = all(v == "agrees" for v in c["agreement_with_paper"].values())
    return _entry(3, "catalogue counts against Lelli et al. 2016",
                  paper, c["agreement_with_paper"], agree,
                  "compared catalogue counts with the values read from the paper. "
                  "Brief §4 requires this before any fit and makes a mismatch a finding.")


def d4_units(meta, used_columns=None, premises=None):
    """Units: recorded from the VizieR header, never assumed.

    The requirement is that every column *this analysis reads as a physical quantity*
    carries a declared unit -- not that every column in the catalogue does. Sixteen do
    not, and all sixteen are identifiers, flags, counts or CDS-added text (the ReadMe
    entry for each is recorded in data/premises.json under 'dimensionless_columns').
    Demanding a unit for a quality flag would leave this check permanently OPEN for a
    reason that is not an error, which would train its reader to ignore it.
    """
    premises = premises or {}
    found = {}
    for t in ("table1", "table2"):
        for col in meta[t]["columns"]:
            found[f'{t}.{col["name"]}'] = col.get("unit_from_header", "")
    missing = sorted(k for k, v in found.items() if not v)

    declared = (premises.get("dimensionless_columns") or {})
    declared_ok = bool(declared.get("established")) and bool(declared.get("columns"))
    dimensionless = set(declared.get("columns", {}))

    used = sorted({c for c in (used_columns or []) if c})
    # A used column legitimately has no unit when it is one of the declared identifiers,
    # flags or counts: "Name" and "Qual" are read by this analysis and are not physical
    # quantities. Excluding them is the difference between a check that means something
    # and one that is permanently OPEN for a reason that is not an error.
    used_missing = sorted(k for k in missing
                          if k.split(".", 1)[1] in {u.split(".", 1)[-1] for u in used}
                          and k.split(".", 1)[1] not in dimensionless)
    unexplained = sorted(k for k in missing if k.split(".", 1)[1] not in dimensionless)

    ok = declared_ok and not used_missing and not unexplained
    return _entry(4, "column units taken from the header, not assumed",
                  "every column read as a physical quantity carries a declared unit, and "
                  "every unitless column is a recorded identifier, flag, count or text",
                  {"columns_used_by_this_analysis": used,
                   "columns_without_a_declared_unit": missing,
                   "used_columns_without_a_unit": used_missing,
                   "unitless_columns_not_declared_dimensionless": unexplained,
                   "dimensionless_declaration": (declared.get("location")
                                                 if declared_ok else
                                                 "NOT RECORDED in data/premises.json"),
                   "units": found},
                  ok,
                  "read every unit out of the VizieR header into data/metadata.json, "
                  "then checked the columns this pipeline actually binds to a role "
                  "against that list, and checked every remaining unitless column "
                  "against the dimensionless declaration in data/premises.json.")


def d5_fiducial_ml(curve, gal, fiducial):
    """The fiducial M/L applied once, not twice.

    Invariant: with Ydisk = Y_fid the disc contribution must equal the tabulated Vdisk
    exactly, and doubling Y/Y_fid must scale the disc's V^2 by exactly 2. The double
    application (using sqrt(Y) instead of sqrt(Y/Y_fid)) fails the first identity by the
    factor Y_fid.
    """
    yf, ybf = fiducial["Ydisk_fid"], fiducial["Ybul_fid"]
    zero = {"R": curve["R"], "Vgas": np.zeros_like(curve["Vgas"]),
            "Vdisk": curve["Vdisk"], "Vbul": np.zeros_like(curve["Vbul"])}
    at_fid = models.v_baryons_sq(zero, yf, ybf, yf, ybf)
    tab = curve["Vdisk"] * np.abs(curve["Vdisk"])
    id1 = float(np.max(np.abs(at_fid - tab)))
    doubled = models.v_baryons_sq(zero, 2 * yf, ybf, yf, ybf)
    id2 = float(np.max(np.abs(doubled - 2 * tab)))
    ok = id1 < TOL * max(1.0, np.max(np.abs(tab))) and id2 < TOL * max(1.0, np.max(np.abs(2 * tab)))
    return _entry(5, "fiducial M/L applied once",
                  "V_disk(Ydisk=Y_fid) == tabulated Vdisk, and V^2 scales linearly in Y",
                  {"max_abs_residual_identity_1": id1, "max_abs_residual_identity_2": id2,
                   "Ydisk_fid": yf, "Ybul_fid": ybf, "fiducial_source": fiducial["source"]},
                  ok,
                  "evaluated models.v_baryons_sq at Y = Y_fid and at Y = 2 Y_fid on a real "
                  "curve with gas and bulge zeroed, and compared with the tabulated column. "
                  "A double application would fail identity 1 by the factor Y_fid.")


def d6_inclination(curve, gal):
    """The inclination correction not applied twice.

    Invariant: rescale_curve at the catalogue inclination must be the identity on Vobs.
    SPARC's Vobs is already inclination-corrected; re-dividing by sin i is the error.
    """
    same = fitting.rescale_curve(curve, gal["D"], gal["inc"], gal)
    dv = float(np.max(np.abs(same["Vobs"] - curve["Vobs"])))
    # And a trial inclination must re-deproject by exactly sin(i_cat)/sin(i_new).
    i2 = min(89.0, gal["inc"] + 5.0)
    moved = fitting.rescale_curve(curve, gal["D"], i2, gal)
    k = np.sin(np.radians(gal["inc"])) / np.sin(np.radians(i2))
    dk = float(np.max(np.abs(moved["Vobs"] - curve["Vobs"] * k)))
    scale = max(1.0, float(np.max(np.abs(curve["Vobs"]))))
    ok = dv < TOL * scale and dk < TOL * scale
    return _entry(6, "inclination correction applied once",
                  "rescale_curve(i = i_catalogue) is the identity on Vobs; a trial "
                  "inclination rescales it by sin(i_cat)/sin(i_trial) and by nothing else",
                  {"max_abs_change_at_catalogue_inclination": dv,
                   "max_abs_deviation_from_expected_rescaling": dk,
                   "catalogue_inclination_deg": gal["inc"]},
                  ok,
                  "called fitting.rescale_curve at the catalogue inclination and at "
                  "i_cat + 5 deg and compared against the expected factor.")


def d7_distance(curve, gal):
    """Distance scaling: R as D, baryonic V as sqrt(D), Vobs not at all."""
    f = 1.44  # arbitrary, chosen so sqrt(f) = 1.2 is exact in binary-friendly terms
    s = fitting.rescale_curve(curve, gal["D"] * f, gal["inc"], gal)
    dR = float(np.max(np.abs(s["R"] - curve["R"] * f)))
    dV = float(np.max(np.abs(s["Vdisk"] - curve["Vdisk"] * np.sqrt(f))))
    dObs = float(np.max(np.abs(s["Vobs"] - curve["Vobs"])))
    scale = max(1.0, float(np.max(np.abs(curve["Vobs"]))))
    ok = dR < TOL * max(1.0, float(np.max(curve["R"]))) and dV < TOL * scale and dObs < TOL * scale
    return _entry(7, "distance scaling applied to radius and baryonic velocity, not to Vobs",
                  "R -> R*f, Vbaryonic -> V*sqrt(f), Vobs unchanged",
                  {"max_abs_error_R": dR, "max_abs_error_Vdisk": dV,
                   "max_abs_change_Vobs": dObs, "factor_tested": f},
                  ok,
                  "called fitting.rescale_curve with D scaled by 1.44 and compared each "
                  "column against its expected scaling. Scaling Vobs with D, or scaling "
                  "radius without velocity, fails here.")


def d8_gas_sign(curves, meta, premises=None):
    """Quadrature of the baryonic components and the sign convention for Vgas.

    This one cannot be settled by an invariant test: it is a question about what the
    catalogue means, and it is answered by the paper. What the code can do is *quantify*
    it -- how many points carry a negative component, and how much the choice changes the
    baryonic curve -- so that the question is sized rather than asserted.
    """
    neg_gas = neg_disk = neg_bul = total = 0
    worst = 0.0
    neg_gas_galaxies = 0
    for c in curves.values():
        vg = np.asarray(c["Vgas"], float)
        neg_gas += int(np.sum(vg < 0)); total += len(vg)
        neg_gas_galaxies += int(bool(np.any(vg < 0)))
        neg_disk += int(np.sum(np.asarray(c["Vdisk"], float) < 0))
        neg_bul += int(np.sum(np.asarray(c["Vbul"], float) < 0))
        if np.any(vg < 0):
            signed = vg * np.abs(vg)
            blind = vg**2
            worst = max(worst, float(np.max(np.abs(signed - blind))))
    premise_ok, premise_detail = _premise_ok(premises or {}, "gas_sign_convention")
    return _entry(8, "sign convention in the baryonic quadrature",
                  "V_bar^2 = Vgas|Vgas| + (Yd/Yd_fid) Vdisk|Vdisk| + (Yb/Yb_fid) Vbul|Vbul|, "
                  "so that a tabulated inward contribution stays inward",
                  {"points_with_negative_Vgas": neg_gas,
                   "galaxies_with_negative_Vgas": neg_gas_galaxies,
                   "n_galaxies": len(curves),
                   "points_with_negative_Vdisk": neg_disk,
                   "points_with_negative_Vbul": neg_bul,
                   "points_total": total,
                   "max_abs_difference_signed_vs_blind_square": worst,
                   "verdict": ("no negative components in this catalogue copy, so the two "
                               "conventions coincide and the choice is inert here"
                               if neg_gas + neg_disk + neg_bul == 0 else
                               "negative components are present, so the convention "
                               "matters; it must be confirmed against Lelli et al. 2016 "
                               "before the fits are trusted"),
                   "paper_premise": premise_detail},
                  neg_gas + neg_disk + neg_bul == 0 or premise_ok,
                  "counted negative entries in every baryonic column and measured the "
                  "largest difference the two conventions would make. Where the count is "
                  "non-zero this check does not settle the question and the paper must; "
                  "the paper's own statement is then read from data/premises.json "
                  "(DISCREPANCIES.md D14).")


def d9_beam(curves, galmeta, meta):
    """Beam information for the N2 count, and the declared fallback if it is absent."""
    N = counting.count_N(curves, galmeta, meta)
    used = N["n_galaxies_using_fallback"]
    return _entry(9, "beam information for the beam-limited observation count",
                  "a beam or resolution column in table1, giving one thinning scale per "
                  "galaxy",
                  {"beam_column_found": N["beam_column_found"],
                   "n_galaxies": N["n_galaxies"],
                   "n_galaxies_using_fallback": used,
                   "fallback_scale_kpc": N["fallback_scale_kpc"],
                   "N1_total": N["N1_total"], "N2_total": N["N2_total"]},
                  used == 0,
                  "resolved a beam column from the VizieR header by description. Where "
                  "absent, METHOD §5's declared fallback of one point per 2 kpc was "
                  "substituted; this is a logged deviation from the pre-registration, not "
                  "a silent default.")


def d10_recovery(validation):
    """Any fitted parameter whose synthetic-recovery bias exceeds its scatter."""
    trig = validation["failure_condition"]["triggered"]
    bad = {m: p for m, p in trig.items() if p}
    return _entry(10, "synthetic-recovery bias against scatter (METHOD §9)",
                  "|bias| <= scatter for every fitted parameter of every model",
                  {"parameters_failing": bad or "none"},
                  not bad,
                  "read results/validation.json. Where a parameter fails, METHOD §9 "
                  "requires its measured bias be attached in every table reporting it and "
                  "forbids any §7.5 conclusion resting on it alone.")


def main(meta, curves, galmeta, fiducial, validation=None, used_columns=None):
    os.makedirs(OUT, exist_ok=True)
    names = sorted(set(curves) & set(galmeta))
    if not names:
        raise RuntimeError("no galaxy has both a curve and table1 metadata")
    probe = names[0]
    curve, gal = curves[probe], galmeta[probe]

    premises = load_premises()
    entries = [
        d3_counts(meta),
        d4_units(meta, used_columns=used_columns, premises=premises),
        d5_fiducial_ml(curve, gal, fiducial),
        d6_inclination(curve, gal),
        d7_distance(curve, gal),
        d8_gas_sign(curves, meta, premises=premises),
        d9_beam(curves, galmeta, meta),
    ]
    if validation is not None:
        entries.append(d10_recovery(validation))

    out = {
        "probe_galaxy": probe,
        "premises_source": premises.get("source", "data/premises.json absent: every "
                                        "check that rests on a premise stays OPEN"),
        "note": ("Every check is logged whether or not it found anything (brief §7). "
                 "Entries with status OPEN must be resolved, or explicitly carried as "
                 "limitations, before the affected claim enters the draft."),
        "entries": entries,
        "n_open": sum(1 for e in entries if e["status"].startswith("OPEN")),
    }
    path = os.path.join(OUT, "selfcheck.json")
    with open(path, "w") as fh:
        json.dump(out, fh, indent=2)
    return out
