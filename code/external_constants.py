#!/usr/bin/env python
"""Every number that comes from outside this project, and the gate that guards it.

Design rule 2 of ASSUMPTIONS.md A8: no literature value is hard-coded anywhere in this
pipeline. They are read from data/external_constants.json, which the executing session
fills from sources it actually retrieved. This module is the only reader of that file.

There is deliberately no default for anything. A constant that has not been read is a
RuntimeError naming the constant, what it is for, and which analysis refuses to run
without it -- not a plausible literal that would silently propagate into the draft.
Brief §9 names numbers recalled rather than read as the worst error available here, and
a default value in a source file is exactly that error in a form nobody notices.

Each entry must carry:
  value(s)   -- the number(s)
  unit       -- stated explicitly, because unit confusion is DISCREPANCIES.md D4
  source     -- citation with DOI or arXiv id
  retrieved  -- ISO date on which it was actually opened
  tier       -- RUBRIC §2 evidence tier; emitted as TIER-UNVERIFIED while D1 is open

`python external_constants.py --template` writes a skeleton with every field null and
every docstring inline, so the executing session fills a form rather than inventing a
schema. The skeleton is written to a *different* filename than the one the loader reads,
so a half-filled template can never be mistaken for retrieved values.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PATH = os.path.join(ROOT, "data", "external_constants.json")
TEMPLATE_PATH = os.path.join(ROOT, "data", "external_constants.TEMPLATE.json")

# name -> (what it is for, which analysis refuses to run without it)
REQUIRED = {
    "a0": (
        "MOND acceleration scale, m/s^2. Run M-1 holds a0 at this value; the runs that "
        "fit a0 use it only as the centre of the search box.",
        "every MOND fit",
    ),
    "H0": (
        "Hubble constant, km/s/kpc. Enters the NFW fit only, through r200 = V200/(10 H0). "
        "It is a cosmological input to a halo fit and is listed as such in the "
        "parameter table rather than left as a literal in the code.",
        "every NFW fit",
    ),
    "sps_ml_36um": (
        "Stellar-population-synthesis mass-to-light ratio at 3.6 um: the independently "
        "predicted range for disc and bulge, with its scatter. This is the yardstick for "
        "the bookkeeping test -- whether MOND's smaller parameter count is bought by "
        "M/L values that wander outside what population synthesis predicts.",
        "the mass-to-light comparison, for all four models",
    ),
    "concentration_mass": (
        "Cosmological concentration-mass relation c(M200) and its scatter in dex. Used "
        "only after fitting, as the external constraint whose bite is measured; imposing "
        "it as a prior and then reporting that the fits obey it would be circular.",
        "the NFW effective-count analysis",
    ),
    "halo_stellar_mass": (
        "Abundance-matching halo-mass--stellar-mass relation and its scatter. Second "
        "external constraint on NFW, independent of the concentration-mass relation.",
        "the NFW effective-count analysis",
    ),
    "burkert_surface_density": (
        "Published central-surface-density relation for cored halos, rho0 * r_core "
        "= constant, with its scatter. Burkert was chosen over the pseudo-isothermal "
        "profile precisely because this relation exists to be tested.",
        "the Burkert effective-count analysis",
    ),
}

_FIELDS = ("value", "unit", "source", "doi", "retrieved", "tier")


class ConstantMissing(RuntimeError):
    """Raised when an analysis needs a constant that has not been read from a source."""


def _load_raw():
    if not os.path.exists(PATH):
        raise ConstantMissing(
            f"{os.path.relpath(PATH, ROOT)} is absent, so no external constant is "
            "available and every analysis that needs one refuses to run.\n"
            "Write it from sources you actually retrieved; "
            "`python code/external_constants.py --template` emits the skeleton.\n"
            "ASSUMPTIONS.md A8 rule 2 and METHOD §10 forbid supplying any of these from "
            "memory."
        )
    with open(PATH) as fh:
        return json.load(fh)


def require(name):
    """Return one constant's full record, or refuse with an instruction.

    Returns the whole record, not the bare value, so that callers write the source and
    the retrieval date into their outputs alongside the number. A number that reaches
    results/ without its provenance cannot be checked later.
    """
    if name not in REQUIRED:
        raise KeyError(f"{name!r} is not a declared external constant; declared: {sorted(REQUIRED)}")
    raw = _load_raw()
    purpose, blocks = REQUIRED[name]
    if name not in raw or raw[name] is None:
        raise ConstantMissing(
            f"external constant {name!r} has not been read.\n"
            f"  what it is: {purpose}\n"
            f"  what refuses to run without it: {blocks}\n"
            f"  where it goes: {os.path.relpath(PATH, ROOT)}"
        )
    rec = raw[name]
    missing = [f for f in ("value", "unit", "source", "retrieved") if not rec.get(f)]
    if missing:
        raise ConstantMissing(
            f"external constant {name!r} is present but incomplete: missing {missing}.\n"
            "A value without its unit, source and retrieval date is not a retrieved "
            "number, and the pipeline treats it as absent."
        )
    rec = dict(rec)
    rec.setdefault("tier", "TIER-UNVERIFIED")  # DISCREPANCIES.md D1
    rec["_name"] = name
    return rec


def available():
    """Which declared constants are usable, without raising. For run_all's gate report."""
    out = {}
    for name in REQUIRED:
        try:
            require(name)
            out[name] = True
        except (ConstantMissing, KeyError):
            out[name] = False
    return out


def provenance():
    """Every retrieved constant with its source, for the draft's constants table."""
    out = {}
    for name in REQUIRED:
        try:
            rec = require(name)
        except ConstantMissing:
            out[name] = {"status": "not retrieved", "purpose": REQUIRED[name][0]}
            continue
        out[name] = {
            "status": "retrieved",
            "value": rec["value"],
            "unit": rec["unit"],
            "source": rec["source"],
            "doi": rec.get("doi", ""),
            "retrieved": rec["retrieved"],
            "tier": rec.get("tier", "TIER-UNVERIFIED"),
            "purpose": REQUIRED[name][0],
        }
    return out


def write_template():
    skeleton = {}
    for name, (purpose, blocks) in REQUIRED.items():
        skeleton[name] = {
            "_what_this_is": purpose,
            "_blocks_if_absent": blocks,
            "value": None,
            "unit": None,
            "source": None,
            "doi": None,
            "retrieved": None,
            "tier": None,
        }
    skeleton["_instructions"] = (
        "Fill every field from a source you actually opened, then save this file as "
        "external_constants.json (without .TEMPLATE). 'value' may be a number or an "
        "object where the constant has structure -- e.g. sps_ml_36um as "
        "{'disk': ..., 'bulge': ..., 'scatter_dex': ...}, concentration_mass as the "
        "coefficients of log10 c = a + b*(log10 M200 - pivot) with 'scatter_dex' and "
        "'pivot'. Whatever structure you use, the analysis modules read it by key and "
        "will name the key they wanted if it is absent."
    )
    os.makedirs(os.path.dirname(TEMPLATE_PATH), exist_ok=True)
    with open(TEMPLATE_PATH, "w") as fh:
        json.dump(skeleton, fh, indent=2)
    return TEMPLATE_PATH


if __name__ == "__main__":
    if "--template" in sys.argv:
        print(f"written: {write_template()}")
    else:
        print(json.dumps(provenance(), indent=2))
