# METHODIK — T001, pre-registration

**Written 2026-08-20, before the first fit and before any SPARC file was opened.**
Under constitution §6.1 and brief §3/§5 this file is **not revised after data are seen.**
Corrections, if any prove necessary, are appended to `DISCREPANCIES.md` with a timestamp
and a reason; the text below stands as written.

At the time of writing, no SPARC file has been retrieved (see `ASSUMPTIONS.md` A0 and
`DISCREPANCIES.md` D0: this session has no network egress and no Python interpreter).
That does not weaken this document — a pre-registration written before the data exist is
a pre-registration in the strongest available sense. It does mean every clause below is a
*commitment*, and none of it is a report.

Where a clause depends on a fact that must be read from the catalogue or the paper
(column units, the fiducial mass-to-light ratio, the quality-flag definition), the clause
is written as a rule over that fact and the fact is left to be read. Those are listed in
`ASSUMPTIONS.md` A7. No such fact is supplied from memory here.

---

## 0. Clauses of RUBRIC that govern this file and could not be read

`docs/RUBRIC.md` is outside this session's readable directory (`ASSUMPTIONS.md` A1). I use
only the parts the brief restates verbatim:

- **§1.3** — points related by a known functional form count once; velocity points along
  one curve are correlated through the beam. Governs §5 below.
- **§1, closing discipline** — no step from parameter count to falsity. Governs §8.
- **§6 deliverable list** — framework boundary, parameter table, N under two conventions,
  P and N as ranges alongside the field's own convention, effective count. Governs §7.
- **§2 evidence tiers** — named in the brief but *not restated there*. **I have not read
  it.** Consequence: the tier label attached to each source in the draft is provisional
  and must be re-checked against §2 by whoever can open it. Flagged again in the draft.
- **§6 paper structure** — named, partially restated (advocatus diaboli; the five claim
  labels). Anything §6 requires beyond that is unmet and unknown to me.

This list is the honest extent of my compliance. I do not claim RUBRIC conformance I
cannot verify.

---

## 1. Framework boundary (RUBRIC §1, deliverable §6.1)

The boundary is stated per model as: *what is assumed and not counted* versus *what is
counted*. Getting this line in the wrong place is the commonest way a parameter count is
made to say whatever the counter wants, so it is fixed here.

**Common to all four models — assumed, not counted:**
Newtonian gravity in the weak field (or its MOND modification, per model); circular,
coplanar, axisymmetric orbits in a thin disc; the SPARC decomposition of the observed
curve into `Vgas`, `Vdisk`, `Vbul`; the SPARC distances and inclinations as catalogue
values; the quoted velocity errors as the error model. These are held identically fixed
across all four models, so they cannot shift the *comparison* — though they can shift
every model's absolute fit quality together, and §8 says so.

**Counted, per model** — see §2.

An asymmetry I record now rather than discover later: the three non-null models are being
compared on a decomposition (`Vdisk`, `Vbul`) produced under Newtonian assumptions in a
photometric pipeline. This is not neutral ground between MOND and halo models in the way
a naive reading suggests. It is not a defect of SPARC — the decomposition is photometric,
not dynamical — but it is a shared assumption, and the audit states it rather than
pretending the comparison is assumption-free.

---

## 2. Parameter vectors, stated explicitly

Notation: `Ydisk`, `Ybul` are stellar mass-to-light ratios (disc, bulge) in the 3.6 µm
band. SPARC tabulates `Vdisk` and `Vbul` at a fiducial M/L to be read from the paper
(`ASSUMPTIONS.md` A7); the fitted contribution scales as `sqrt(Y/Y_fid) * V_tab`.

| model | parameter vector (Run A) | count P per galaxy |
|---|---|---|
| (i) NFW | `Ydisk`, `Ybul`†, `V200` (or `M200`), `c` | 3 or 4† |
| (ii) Burkert | `Ydisk`, `Ybul`†, `rho0`, `r_core` | 3 or 4† |
| (iii) MOND | `Ydisk`, `Ybul`†  (+ `a0`, global) | 1 or 2† per galaxy, +1 sample-wide |
| (iv) baryons only | `Ydisk`, `Ybul`† | 1 or 2† |

† `Ybul` exists only for galaxies with a bulge, i.e. where `Vbul` is non-zero. The count
is therefore per-galaxy, not uniform, and the sample total is a sum over galaxies, not a
multiplication. The audit reports the bulge-galaxy count separately so the total can be
checked by hand.

**Run B (field convention, pre-registered, brief §5 / `ASSUMPTIONS.md` A5):** distance `D`
and inclination `i` additionally floated under Gaussian priors set by the catalogue's own
quoted errors, for **all four models including the null**. P increases by 2 per galaxy in
every row. A parameter fitted under a prior is still fitted and is counted; the prior is
recorded in the parameter table as the source of its bound, not as grounds for omitting
it.

**`a0` is fitted three ways, all pre-registered:**
- **M-1**: `a0` fixed at the literature value, read from a retrieved source, not recalled.
- **M-2**: `a0` a single free parameter shared by the whole sample (+1 to the sample
  total, not per galaxy).
- **M-3**: `a0` free per galaxy (+1 per galaxy). This run exists solely to test the §3
  criterion "a0 fitted per galaxy is consistent with a single universal value". Its
  *scatter*, compared with the per-galaxy uncertainty on `a0`, is the measurement. M-3 is
  not offered as a MOND anyone advocates.

**The interpolating function is a discrete framework choice, not a fitted parameter, and
is counted as such** (`ASSUMPTIONS.md` A4): simple `mu(x)=x/(1+x)` primary; standard
`mu(x)=x/sqrt(1+x^2)` and the RAR form `nu(y)=1/(1-exp(-sqrt(y)))` as declared variants.
If the three give indistinguishable fits, the degree of freedom is real but inert and the
draft says exactly that; if they do not, the spread across functions is reported as part
of MOND's budget.

---

## 3. Fit statistic and error treatment

Chi-square on velocity, `chi2 = sum_j [(V_obs,j - V_mod,j)/sigma_j]^2`, with `sigma_j` the
catalogue's quoted per-point error and no added systematic floor. Minimised by bounded
least squares (`scipy.optimize.least_squares`, `trf`), with a multi-start over a
pre-registered grid of initial values (§4) to guard against local minima — NFW fits in
particular are known to have a degenerate `V200`–`c` valley, and a single start would
silently report the valley floor it happened to land in.

Uncertainties on fitted parameters from the Jacobian at the optimum, cross-checked on a
pre-registered subsample of 10 galaxies (the first ten by name, chosen by that rule now
so it cannot be chosen later) against a Markov-chain estimate. Where the two disagree by
more than a factor of two the Jacobian value is discarded and the chain value reported.

**No error floor is added, and this is a decision with a known direction.** Quoted SPARC
errors generally omit non-circular motions, so all reduced chi-squares reported here are
expected to be too large in absolute terms, for every model alike. The bands of
`ASSUMPTIONS.md` A6 (acceptable < 2, marginal 2–5, unacceptable > 5) are therefore read as a
*relative* ranking across the four models on identical data, and the draft states this
limitation rather than repairing it with a fitted nuisance term that would itself be a
parameter.

---

## 4. Bounds and priors, with the source of each bound

Every bound is recorded in the parameter table with its origin. Bounds whose source is
"convention, chosen here" are labelled that way; there are three of them and they are not
disguised as physics.

| parameter | bound / prior | source of the bound |
|---|---|---|
| `Ydisk` | [0.1, 5.0] M☉/L☉ at 3.6 µm; log-flat start grid | wide box, deliberately wider than the stellar-population range, so that the §3 test "do fitted M/L land inside the SPS range?" is a *result* and not a consequence of the bound. Convention, chosen here. |
| `Ybul` | [0.1, 5.0], same | as above |
| `V200` | [10, 500] km/s | convention, chosen here; spans dwarf to massive spiral |
| `c` (NFW) | [1, 100] | convention, chosen here; deliberately admits values far outside the cosmological concentration–mass relation, because §6.5 tests whether fits *land* inside it |
| `rho0` (Burkert) | [1e-4, 1e0] M☉/pc³ | convention, chosen here |
| `r_core` | [0.1, 100] kpc | convention, chosen here |
| `a0` (M-2, M-3) | [1e-11, 1e-9] m/s² | wide box around the literature value, to be read from a retrieved source |
| `D` (Run B) | Gaussian, catalogue value ± catalogue error | SPARC table1 |
| `i` (Run B) | Gaussian, catalogue value ± catalogue error, truncated to (0°, 90°] | SPARC table1 |

The M/L box is the important one. Setting it to the stellar-population range would make
the §3 criterion "fitted M/L cluster inside the SPS range" true by construction. It is set
wide on purpose so that the criterion can fail.

The cosmological concentration–mass relation is **not** imposed as a prior in any primary
run. It is applied afterwards, in §7.5, as an external constraint whose bite is measured.
Imposing it in the fit and then reporting that fitted concentrations obey it would be
circular, and that circularity is the specific thing §6.5 is asking about.

---

## 5. How N is counted (RUBRIC §1.3)

Two conventions, both reported everywhere a count appears. Neither is claimed to be the
right one; the point of reporting both is that the gap between them is a real uncertainty
in the audit and hiding it inside a single number would misrepresent the precision.

- **N1, raw:** every tabulated velocity point in table2. This is the field's usual
  implicit convention and it overcounts, because adjacent points along one curve are
  correlated through the observing beam and, in the interpolated inner regions of some
  curves, are not independent measurements at all.
- **N2, beam-limited:** points thinned to one per beam FWHM in radius, per galaxy, using
  the beam/resolution information available in the catalogue. Where that information is
  absent for a galaxy, that galaxy is excluded from the N2 count and the number of
  exclusions is reported rather than filled with a default.

N2 is a coarse implementation of RUBRIC §1.3, not an exact one: it treats correlation as a
step function of separation, which it is not. The draft says so. If the beam information
turns out to be unavailable for most of the sample, N2 is replaced by a declared
fallback — thinning to one point per 2 kpc — and the substitution is logged in
`DISCREPANCIES.md` as a deviation from this pre-registration, with the reason.

The ratio N/P is reported per model under both conventions. It is reported as a ratio and
nothing is inferred from its size beyond what §8 permits.

---

## 6. Acceptable fit, defined before residuals are seen

As `ASSUMPTIONS.md` A6: per galaxy, reduced chi-square **acceptable < 2, marginal 2–5,
unacceptable > 5**. Headline statistic per model is the *fraction of the sample in each
band*, not the sample mean, because a mean is dominated by the handful of bright,
densely-sampled spirals with the smallest quoted errors.

Model comparison additionally by AIC and BIC per galaxy, summed over the sample, using the
per-galaxy P of §2 and N1 and N2 in turn. AIC/BIC are reported because they are the
field's own currency for "fit quality per parameter"; they are not treated as settling
anything, since both assume independent Gaussian errors and §3 records that the errors are
neither fully independent nor complete.

---

## 7. The audit deliverables (brief §6)

1. Framework boundary — §1 above, one paragraph per model in the draft.
2. Parameter table — symbol, role, fitted or fixed, source of every fixed value and every
   bound, per model. Nuisance parameters included in Run B rows.
3. N under N1 and N2, per galaxy and summed.
4. P and N as ranges. Alongside them, the field's own preferred count: for halo fits "two
   halo parameters plus one M/L per galaxy"; for MOND "one universal constant". My count
   and the field's are printed **side by side in the same table**, with the difference
   attributed to a named cause in each row (bulge M/L, floated nuisance parameters, the
   interpolating-function choice), so a reader can see exactly where the two conventions
   part company rather than being asked to accept one.
5. **The effective count.** For each nominally free parameter, how much freedom survives
   the external constraints of brief §3:
   - NFW `c` and `V200` against the cosmological concentration–mass relation, and `M200`
     against abundance matching / the halo-mass–stellar-mass relation. Measured as: the
     fraction of the fitted sample lying within the published scatter of each relation,
     and the change in chi-square when the relation is imposed as a prior. If imposing it
     costs little chi-square, the nominal two halo parameters are effectively fewer, and
     **that is a result in favour of halo economy** which the draft reports in those words.
   - Burkert `rho0` and `r_core` against the published central-surface-density relation
     (`rho0 * r_core` ≈ constant), measured the same way.
   - MOND `a0` under M-2 and M-3: the scatter of per-galaxy `a0` against its per-galaxy
     uncertainty, and whether that scatter correlates with luminosity, gas fraction,
     surface brightness or quality flag. A systematic correlation is pre-registered in
     brief §3 as counting *against* MOND and will be reported as such if found.
   - All four models' fitted `Ydisk`, `Ybul` against an independently-published
     stellar-population-synthesis range at 3.6 µm, from a retrieved source. **This is the
     bookkeeping test the brief names**: if MOND's smaller parameter count is bought by
     M/L values that wander outside the SPS range while the halo models' stay inside, then
     MOND's economy is partly bookkeeping, and the draft says that in those words.

---

## 8. What this analysis may not conclude (constitution §4, RUBRIC §1)

Fixed before any result, so that no result can loosen it:

- No sentence may argue from a parameter count, or from any notion of complexity, to the
  falsity or improbability of a model. Not in the abstract, not in the conclusion, not by
  implication, not by juxtaposition.
- No sentence may state or suggest that dark matter does not exist (brief §2).
- No sentence may endorse MOND. A finding that MOND uses fewer fitted numbers is a
  statement about fitted numbers and nothing else.
- A model fitting badly here is evidence about *this model on this dataset under these
  assumptions*, not about its framework in general.
- The shared assumptions of §1 — in particular the Newtonian photometric decomposition —
  are restated in the conclusion, not only in the methods, because they bound every
  number in the paper.

Permitted conclusions are exactly: arithmetic (counts, ratios, chi-squares), the data
(where fitted values fall relative to independently published ranges), and documented
convention (what the field counts and what it does not).

---

## 9. Validation before any result (brief §5, mandatory)

No statement about SPARC data is admissible until the following has been run and its
numbers are in `results/`. If it has not been run, the draft says so and makes no
claim about the real data — this is a gate, not a checklist item.

For each of the four models: generate ≥200 synthetic rotation curves from known parameter
values drawn over the bounds of §4, sampled at radii and with per-point errors copied from
real SPARC galaxies (so the sampling pathologies of the real curves are inherited),
Gaussian noise added. Run the identical fitter. Report per parameter: bias
(median fitted − true), scatter (16th–84th percentile), the fraction of runs where the
fitter hit a bound, and the fraction where multi-start found a better optimum than a
single start would have.

Pre-registered failure condition: if for any parameter the bias exceeds its scatter, that
parameter's fitted values are reported for the real data **with the measured bias attached
in every table**, and no conclusion in §7.5 rests on it alone.

Cross-model contamination check, also pre-registered: fit each model to synthetic data
generated by *each other* model. This measures how distinguishable the four are at SPARC's
actual sampling and noise, which sets the ceiling on what any of the model-comparison
numbers in §6 can mean. If NFW and Burkert curves are mutually fittable at
delta-chi-square below the noise, then their comparison is uninformative at this
resolution and the draft reports that as the finding rather than reporting a preference.

---

## 10. Pre-registered stopping rules

- If the retrieved catalogue's row or galaxy counts disagree with the paper, stop and
  write `DISCREPANCIES.md` before any fit (brief §4).
- If the fiducial M/L of `Vdisk`/`Vbul` cannot be established from a retrieved source, the
  M/L results are labelled `not reproducible` and §7.5's SPS comparison is not performed.
  It is not performed with a guessed fiducial.
- If synthetic validation (§9) is not run, no number from the real data enters the draft.
- Every deviation from the published SPARC values is treated as my error first, worked
  against the brief §7 list — unit confusion, fiducial M/L double-applied, inclination
  corrected twice, distance scaling applied to radius but not velocity or vice versa,
  bulge quadrature sign — and the search is logged in `DISCREPANCIES.md` whether or not it
  finds the cause.

---

## 11. Abandoned before starting

Recorded so the worklog shows the roads not taken, per constitution §12:

- **Bayesian evidence (nested sampling) as the headline comparison.** Rejected: the
  evidence depends on the prior volumes of §4, several of which are "convention, chosen
  here". A headline number whose value is set by my own arbitrary box widths would look
  more authoritative than it is. Nested sampling is retained only as the uncertainty
  cross-check in §3, where prior volume matters much less.
- **Fitting the full SPARC sample without quality cuts as the primary run.** Rejected in
  favour of stating the quality-flag meaning first (`ASSUMPTIONS.md` A7) and reporting the
  audit on both the full sample and the flag-restricted subsample, since a cut chosen
  after seeing fit quality would be undeclared selection (constitution §4).
- **Adding an external-field-effect term to MOND.** Rejected: it introduces a per-galaxy
  environmental parameter, which changes the count that is the object of this study. Noted
  as a limitation, not implemented.
