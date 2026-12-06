#!/usr/bin/env python
"""Every figure in the draft. All are generated here; no image is taken from anywhere.

Colour policy, and why it is fixed rather than chosen per figure
----------------------------------------------------------------
The categorical hues are the reference palette's fixed slot order, used unchanged and
never cycled. Its published validation is the reason it is used unchanged:

  * on the *adjacent* pairlist (bars, lines, stacked marks) the slot order clears the
    hard gates in light mode -- worst adjacent CVD dE 9.1, worst adjacent normal-vision
    dE 19.6;
  * on the *all-pairs* pairlist (scatter, small multiples, anything where any two series
    can appear side by side) only the first three slots clear the floors. Past three the
    fourth slot puts yellow and orange on screen together and that pair fails.

So: bar and line figures may carry up to five model series; every scatter figure carries
at most three, and where more are needed the figure is faceted into small multiples with
one series per panel. That is the documented rule applied, not a judgement made here.

The palette validator could not be executed in the session that wrote this file, so no
new palette was invented -- inventing one and eyeballing its colourblind separation is
exactly what the method forbids. The values below are the documented, already-validated
defaults.

Three slots (magenta, yellow, aqua) sit below 3:1 contrast on the light surface, so the
relief rule applies and those series carry visible direct labels, not colour alone. Every
figure with two or more series also carries a legend, so identity is never colour-alone
for any reader.

The output is a PDF for LaTeX: light surface only, and no hover layer, because neither a
dark mode nor an interaction layer exists in print. Both are deliberate omissions of
requirements that do not apply to this medium, not oversights.
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIGDIR = os.path.join(ROOT, "results", "figures")

# Reference palette, fixed slot order. Never cycled; a sixth series folds into "other"
# or the figure is faceted.
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
# Slots below 3:1 on the light surface -> relief rule: direct labels, never colour alone.
LOW_CONTRAST_SLOTS = {2, 3, 4}
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#8a8a87"  # recessive grid/axis ink
SEQUENTIAL = "#2a78d6"  # sequential = one hue, light -> dark

MODEL_SLOT = {"baryons": 0, "nfw": 1, "burkert": 2, "piso": 3, "mond": 4}
# Readable axis labels for fitted parameters. Internal keys must not reach a figure.
PARAM_LABEL = {"Ydisk": r"$\Upsilon_{\rm disk}$", "Ybul": r"$\Upsilon_{\rm bul}$",
               "V200": r"$V_{200}$", "c": r"$c$", "rho0": r"$\rho_0$",
               "r_core": r"$r_{\rm core}$", "a0": r"$a_0$"}
MODEL_LABEL = {"baryons": "baryons only", "nfw": "NFW", "burkert": "Burkert",
               "piso": "pseudo-isothermal", "mond": "MOND"}


def _style():
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "font.family": "serif", "font.size": 8,
        "axes.edgecolor": INK_2, "axes.linewidth": 0.6,
        "axes.labelcolor": INK, "text.color": INK,
        "xtick.color": INK_2, "ytick.color": INK_2,
        "xtick.labelsize": 7, "ytick.labelsize": 7,
        "axes.grid": True, "grid.color": "#e6e5e1", "grid.linewidth": 0.5,
        "axes.axisbelow": True,
        "legend.frameon": False, "legend.fontsize": 7,
        "lines.linewidth": 1.4, "lines.markersize": 3.5,
    })


def _save(fig, name):
    os.makedirs(FIGDIR, exist_ok=True)
    path = os.path.join(FIGDIR, name)
    fig.savefig(path, bbox_inches="tight", dpi=300)
    plt.close(fig)
    return path


def _color(model):
    return SERIES[MODEL_SLOT[model]]


# --- 1. the parameter count itself ----------------------------------------------------
def fig_parameter_counts(counts, run="A"):
    """Bar: P under this audit beside P under the field's own convention.

    Two bars per model, not a dual axis -- both are counts of the same thing on one
    scale. The point of the figure is the gap and where it comes from.
    """
    _style()
    rows = [r for r in counts["table"] if r["run"] == run]
    rows.sort(key=lambda r: MODEL_SLOT.get(r["model"], 9))
    # Words, not internal identifiers: the tick used to read "MOND (per_galaxy)".
    a0words = {"fixed": "$a_0$ fixed", "shared": "$a_0$ shared", "per_galaxy": "$a_0$ per galaxy"}
    labels = [f'{MODEL_LABEL[r["model"]]}\n({a0words.get(r["a0_mode"], r["a0_mode"])})'
              if r["model"] == "mond" else MODEL_LABEL[r["model"]] for r in rows]
    mine = [r["P_total_this_audit"] for r in rows]
    field = [r["P_total_field_convention"] for r in rows]

    x = np.arange(len(rows))
    w = 0.38
    fig, ax = plt.subplots(figsize=(5.4, 2.9))
    # 2px surface gap between adjacent fills, per the mark spec.
    # Hatching as well as colour, so the two series survive greyscale and colour-blind
    # reading (WRITING.md 3); colour alone was the only distinction before.
    b1 = ax.bar(x - w / 2 - 0.01, mine, w, color=SERIES[0], label="this audit",
                linewidth=0.8, edgecolor=SURFACE)
    b2 = ax.bar(x + w / 2 + 0.01, field, w, color=SERIES[1], label="field convention",
                linewidth=0.8, edgecolor=SURFACE, hatch="////")
    # Selective direct labels: the values, which are the content of the figure.
    for bars in (b1, b2):
        for bar in bars:
            ax.annotate(f"{int(bar.get_height())}", (bar.get_x() + bar.get_width() / 2,
                                                     bar.get_height()),
                        ha="center", va="bottom", fontsize=6.5, color=INK_2)
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=7)
    ax.set_ylabel("fitted parameters, sample total")
    ax.set_ylabel("fitted parameters, sample total", fontsize=7.5)
    # Legend outside the axes: inside, it overprinted the value labels on the tallest bars.
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=2, frameon=False)
    ax.set_ylim(0, max(mine + field) * 1.15)
    return _save(fig, f"fig_parameter_counts_run{run}.pdf")


# --- 2. fit quality -------------------------------------------------------------------
def fig_chi2_cdf(summaries, per_model_fits, run="A"):
    """Cumulative distribution of reduced chi2, one line per model.

    A CDF rather than histograms: it puts all models on one axis without stacking or
    binning choices, and the pre-registered band edges (2 and 5) read straight off it.
    """
    _style()
    fig, ax = plt.subplots(figsize=(5.0, 3.0))
    for model in sorted(per_model_fits, key=lambda m: MODEL_SLOT.get(m, 9)):
        fits = [f for f in per_model_fits[model] if f["status"] == "ok"]
        if not fits:
            continue
        v = np.sort([f["chi2_reduced"] for f in fits])
        y = np.arange(1, len(v) + 1) / len(v)
        slot = MODEL_SLOT[model]
        # Dash pattern as well as colour, so the low-contrast slots are identifiable
        # without the in-axes labels that used to collide in the middle of the plot.
        ax.step(v, y, where="post", color=_color(model), linestyle=MODEL_DASH[model],
                label=MODEL_LABEL[model])
    for edge, txt in ((2.0, "acceptable below here"), (5.0, "marginal below here")):
        ax.axvline(edge, color=INK_2, linewidth=0.6, linestyle=":")
        ax.annotate(txt, (edge, 1.0), fontsize=6, color=INK_2, rotation=90,
                    ha="right", va="top", xytext=(-2, -2), textcoords="offset points")
    ax.set_xscale("log")
    ax.set_xlabel(r"reduced $\chi^2$ (no systematic error floor)")
    ax.set_ylabel("cumulative fraction of sample")
    ax.set_title(f"Fit quality, run {run}. Bands fixed before residuals were seen",
                 fontsize=8.5, loc="left", color=INK)
    ax.legend(loc="lower right")
    ax.set_ylim(0, 1)
    return _save(fig, f"fig_chi2_cdf_run{run}.pdf")


# --- 3. the bookkeeping test ----------------------------------------------------------
def fig_ml_vs_sps(ml_result, per_model_fits, component="Ydisk", bound_lo=None):
    """Small multiples, one model per panel, against the SPS band.

    Faceted rather than overlaid because this is an all-pairs comparison and more than
    three series cannot be told apart reliably. One series per panel needs no legend --
    the panel title names it.
    """
    if ml_result.get("status") == "not reproducible":
        return None
    _style()
    ref = ml_result["reference"]["value"]
    key = "disk" if component == "Ydisk" else "bulge"
    centre, scat = ref.get(key), ref.get("scatter_dex")
    modelnames = [m for m in sorted(per_model_fits, key=lambda m: MODEL_SLOT.get(m, 9))]
    fig, axes = plt.subplots(1, len(modelnames), figsize=(1.5 * len(modelnames) + 0.6, 2.6),
                             sharey=True)
    axes = np.atleast_1d(axes)
    for ax, model in zip(axes, modelnames):
        vals = [f["params"][component] for f in per_model_fits[model]
                if f["status"] == "ok" and component in f["params"]]
        if centre and scat:
            ax.axhspan(centre * 10**-scat, centre * 10**scat, color="#e6e5e1", zorder=0)
            ax.axhline(centre, color=INK_2, linewidth=0.6, linestyle="--")
        # The lower edge of the search box, drawn and labelled, as Figures 8 and 10 do.
        # Without it the accumulation of points on the frame reads as a clustering result
        # rather than as fits that ran to the edge of the permitted range, and the pile-up
        # is very unequal between models (referee finding B5).
        nb = sum(1 for f in per_model_fits[model]
                 if f["status"] == "ok" and f.get("at_bound", {}).get(component))
        if bound_lo:
            ax.axhline(bound_lo, color=INK, linewidth=0.8, linestyle=(0, (2, 2)), zorder=2)
            ax.annotate(f"{nb} at bound", (0.5, bound_lo),
                        xycoords=("axes fraction", "data"), ha="center", va="bottom",
                        fontsize=5.5, color=INK)
        if vals:
            x = np.random.default_rng(7).normal(0, 0.06, len(vals))
            ax.plot(x, vals, "o", color=_color(model), markersize=2.4, alpha=0.75,
                    markeredgecolor=SURFACE, markeredgewidth=0.3)
            # Above the panel, not on its bottom frame, where it used to sit on the axis.
            ax.annotate(f"median {np.median(vals):.2f}", (0.5, 1.005),
                        xycoords="axes fraction", ha="center", va="bottom",
                        fontsize=6, color=INK_2)
        ax.set_yscale("log"); ax.set_xticks([]); ax.set_xlim(-0.35, 0.35)
        if bound_lo:
            ax.set_ylim(bottom=bound_lo * 0.8)
        ax.set_title(MODEL_LABEL[model], fontsize=7, color=INK, pad=12)
    axes[0].set_ylabel(rf"fitted $\Upsilon_{{\rm {key}}}$ (M$_\odot$/L$_\odot$, 3.6 $\mu$m)")
    # No suptitle: it collided with the panel titles, and the caption carries the point.
    fig.tight_layout()
    return _save(fig, f"fig_ml_vs_sps_{component}.pdf")


# --- 4. external constraints ----------------------------------------------------------
def fig_relation(result, xkey, ykey, xlabel, ylabel, title, name, logx=True, logy=True,
                 relation=None, bound_line=None, bound_label=None):
    """One fitted sample against one published relation.

    `relation` draws the published relation itself, as a line with its quoted scatter as a
    band. Without it the figure shows which points are inside and which outside without
    ever showing what they are inside or outside *of*, which is the thing the reader needs
    to see. `bound_line` marks a search-box edge where fitted values pile up, so that a
    stripe of points sitting on a bound is visibly a bound and not a measurement.
    """
    if result.get("status") != "ok" or not result.get("per_galaxy"):
        return None
    _style()
    rows = result["per_galaxy"]
    fig, ax = plt.subplots(figsize=(3.4, 2.9))
    inside = [r for r in rows if r["within_scatter"]]
    outside = [r for r in rows if not r["within_scatter"]]
    # Marker shape as well as colour: the two series were separated by hue alone.
    ax.plot([r[xkey] for r in inside], [r[ykey] for r in inside], "o",
            color=SERIES[0], markersize=2.8, markeredgecolor=SURFACE, markeredgewidth=0.3,
            label="within published scatter")
    ax.plot([r[xkey] for r in outside], [r[ykey] for r in outside], "^",
            color=SERIES[1], markersize=2.8, markeredgecolor=SURFACE, markeredgewidth=0.3,
            label="outside it")
    if relation is not None:
        xs, ys, scat = relation
        ax.plot(xs, ys, "-", color=INK_2, linewidth=1.1, zorder=1,
                label="published relation")
        ax.fill_between(xs, ys * 10 ** (-scat), ys * 10 ** scat, color=INK_2, alpha=0.12,
                        linewidth=0, zorder=0,
                        label=f"published scatter ($\\pm${scat:g} dex)")
    if bound_line is not None:
        ax.axhline(bound_line, color=INK, linewidth=0.7, linestyle=(0, (2, 2)), zorder=1)
        if bound_label:
            ax.annotate(bound_label, (0.02, bound_line), xycoords=("axes fraction", "data"),
                        fontsize=6.5, color=INK, va="bottom")
    if logx:
        ax.set_xscale("log")
    if logy:
        ax.set_yscale("log")
    ax.set_xlabel(xlabel); ax.set_ylabel(ylabel)
    frac = result.get("fraction_within_published_scatter")
    sub = f"{frac:.0%} within scatter (n={result['n']})" if frac is not None else ""
    ax.set_title(f"{title}\n{sub}", fontsize=8, loc="left", color=INK)
    # Legend outside the axes: inside, it overprinted the shaded band and the subtitle.
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.16), ncol=2, fontsize=6.5,
              frameon=False)
    return _save(fig, name)


def fig_deviation_hist(result, xlabel, title, name, published_scatter=None):
    """Distribution of a fitted sample's deviation from a published constant.

    Replaces a scatter of the deviation against the quantity it was computed from, which
    lay on a line of slope one by arithmetic rather than by measurement and invited the
    reader to see structure that could not be there. A histogram states the same
    one-dimensional fact honestly, and the published scatter can be drawn on it for
    comparison.
    """
    if result.get("status") != "ok" or not result.get("per_galaxy"):
        return None
    _style()
    dev = np.array([r["deviation_dex"] for r in result["per_galaxy"]], float)
    fig, ax = plt.subplots(figsize=(4.2, 2.7))
    ax.hist(dev, bins=28, color=SERIES[0], edgecolor=SURFACE, linewidth=0.5)
    if published_scatter:
        ax.axvspan(-published_scatter, published_scatter, color=INK_2, alpha=0.13,
                   linewidth=0, zorder=0,
                   label=f"published scatter ($\\pm${published_scatter:g} dex)")
    ax.axvline(0.0, color=INK, linewidth=0.9, linestyle=(0, (2, 2)),
               label="published value")
    ax.axvline(float(np.median(dev)), color=SERIES[1], linewidth=1.1,
               label=f"sample median ({np.median(dev):+.2f} dex)")
    ax.set_xlabel(xlabel)
    ax.set_ylabel("galaxies")
    ax.set_title(title, fontsize=8, loc="left", color=INK)
    ax.legend(loc="upper right", fontsize=6.5)
    return _save(fig, name)


def fig_a0(a0_result):
    """Per-galaxy a0 against the sample-wide value. Brief §3's MOND criterion, drawn."""
    if a0_result.get("status") != "ok":
        return None
    _style()
    rows = sorted(a0_result["per_galaxy"], key=lambda r: r["a0"])
    y = np.arange(len(rows))
    a0 = np.array([r["a0"] for r in rows])
    err = np.array([r["a0_err"] if r["a0_err"] else 0.0 for r in rows])
    fig, ax = plt.subplots(figsize=(3.6, 4.2))
    ax.errorbar(a0, y, xerr=err, fmt="o", color=SERIES[0], ecolor="#b9c9e4",
                elinewidth=0.7, markersize=2.2, markeredgecolor=SURFACE,
                markeredgewidth=0.3)
    med = a0_result["median_a0"]
    ax.axvline(med, color=INK_2, linewidth=0.8, linestyle="--")
    ax.annotate(f"sample median\n{med:.2e}", (med, len(rows) * 0.02), fontsize=6,
                color=INK_2, xytext=(4, 0), textcoords="offset points")
    # The edges of the search box, drawn. Fifteen fits come to rest on them, and without
    # the lines the stack at the left frame edge reads as a measurement (referee item 2).
    box = a0_result.get("search_box") or {}
    for edge, side in ((box.get("lo"), "lower"), (box.get("hi"), "upper")):
        if edge:
            ax.axvline(edge, color=INK, linewidth=0.9, linestyle=(0, (2, 2)))
    nb = a0_result.get("n_at_bound")
    if box.get("lo") and nb:
        ax.annotate(f"search box edge:\n{nb} fits stopped here,\n"
                    "reporting the box, not the data",
                    (box["lo"], len(rows) * 0.55), fontsize=5.8, color=INK,
                    xytext=(4, 0), textcoords="offset points", va="center")
    ax.set_xscale("log")
    ax.set_xlabel(r"$a_0$ fitted per galaxy (m s$^{-2}$)")
    ax.set_ylabel("galaxies, ordered by fitted $a_0$")
    obs, unc = a0_result["scatter_dex_observed"], a0_result["median_uncertainty_dex"]
    excl = a0_result.get("scatter_dex_excluding_bound")
    sub = (f"scatter {obs:.2f} dex over all fits, {excl:.2f} dex excluding the "
           f"{a0_result.get('n_at_bound', 0)} at a box edge,\n"
           f"against a median per-galaxy uncertainty of {unc:.2f} dex"
           if None not in (obs, unc, excl) else
           (f"scatter {obs:.2f} dex vs median uncertainty {unc:.2f} dex"
            if obs is not None and unc is not None else ""))
    ax.set_title(f"MOND run M-3: $a_0$ free per galaxy\n{sub}", fontsize=8, loc="left",
                 color=INK)
    ax.set_yticks([])
    return _save(fig, "fig_a0_per_galaxy.pdf")


# --- 5. what the comparison can resolve -----------------------------------------------
def fig_contamination(matrix):
    """Heatmap of delta chi2 per dof. Sequential: one hue, light to dark. Never a rainbow."""
    _style()
    keys = [m for m in ("baryons", "nfw", "burkert", "mond") if m in matrix]
    M = np.full((len(keys), len(keys)), np.nan)
    for i, gen in enumerate(keys):
        for j, fit in enumerate(keys):
            v = matrix[gen].get(fit, {}).get("median_delta_chi2_per_dof")
            if v is not None:
                M[i, j] = v
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list(
        "seq", ["#fcfcfb", SEQUENTIAL])
    fig, ax = plt.subplots(figsize=(3.8, 3.2))
    im = ax.imshow(M, cmap=cmap, vmin=0, vmax=max(1.0, np.nanmax(M)))
    ax.set_xticks(range(len(keys))); ax.set_xticklabels([MODEL_LABEL[k] for k in keys],
                                                        rotation=30, ha="right", fontsize=7)
    ax.set_yticks(range(len(keys))); ax.set_yticklabels([MODEL_LABEL[k] for k in keys],
                                                        fontsize=7)
    for i in range(len(keys)):
        for j in range(len(keys)):
            if np.isfinite(M[i, j]):
                ax.annotate(f"{M[i, j]:.2f}", (j, i), ha="center", va="center", fontsize=6.5,
                            color=INK if M[i, j] < 0.5 * np.nanmax(M) else SURFACE)
    ax.set_xlabel("model fitted"); ax.set_ylabel("model that generated the data")
    ax.set_title(r"Median $\Delta\chi^2$ per d.o.f. on synthetic curves"
                 "\nsmall values: the pair is not separable at this sampling",
                 fontsize=8, loc="left", color=INK)
    ax.grid(False)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04).ax.tick_params(labelsize=6)
    return _save(fig, "fig_contamination.pdf")


def fig_recovery(recovery):
    """Synthetic recovery: bias against scatter, per parameter, faceted by model."""
    _style()
    keys = [m for m in ("baryons", "nfw", "burkert", "mond") if m in recovery]
    fig, axes = plt.subplots(1, len(keys), figsize=(2.15 * len(keys) + 0.6, 2.7),
                             sharey=False)
    axes = np.atleast_1d(axes)
    for ax, model in zip(axes, keys):
        pars = recovery[model]["parameters"]
        names = sorted(pars)
        y = np.arange(len(names))
        bias = [pars[n]["bias_dex"] for n in names]
        scat = [pars[n]["scatter_dex"] for n in names]
        ax.errorbar(bias, y, xerr=scat, fmt="o", color=_color(model), ecolor="#c9c8c3",
                    elinewidth=1.0, markersize=3.0, markeredgecolor=SURFACE,
                    markeredgewidth=0.3)
        ax.axvline(0, color=INK_2, linewidth=0.6, linestyle="--")
        # Every row labelled, on every panel. Labelling only the first panel left V200,
        # c, rho0 and r_core as unlabelled ticks while the caption talked about c.
        ax.set_yticks(y)
        ax.set_yticklabels([PARAM_LABEL.get(n, n) for n in names], fontsize=6.5)
        ax.tick_params(axis="y", labelleft=True)
        ax.set_title(MODEL_LABEL[model], fontsize=7, color=INK)
        ax.set_xlabel("bias (dex)", fontsize=7)
        for k, n in enumerate(names):
            if pars[n]["bias_exceeds_scatter"]:
                ax.annotate("bias > scatter", (bias[k], k), fontsize=5.5, color=SERIES[1],
                            xytext=(0, 6), textcoords="offset points", ha="center")
    fig.tight_layout()
    return _save(fig, "fig_recovery.pdf")


# --- 6. example curves ----------------------------------------------------------------
# Line styles carry model identity as well as colour, so every curve figure survives
# greyscale printing and colour-blind reading (WRITING.md 3).
MODEL_DASH = {"baryons": (0, (1, 1.6)), "nfw": (0, ()), "burkert": (0, (5, 1.8)),
              "piso": (0, (3, 1.2, 1, 1.2)), "mond": (0, (7, 1.6, 1.5, 1.6))}


def pick_example_galaxy(curves, galmeta, want_bulge=None):
    """The galaxy drawn in the single-object figure, chosen by a rule stated in advance.

    Rule: among galaxies in the highest rotation-curve quality class (Q = 1) with
    inclination at least 30 degrees -- SPARC's own science-sample cut -- take the one with
    the most tabulated velocity points. The rule is fixed on sampling and quality alone
    and never looks at any fit, so the panel cannot be a galaxy chosen because some model
    happened to do well on it.
    """
    best = None
    for name, c in curves.items():
        gal = galmeta.get(name)
        if gal is None or gal.get("quality") != 1 or gal.get("inc", 0) < 30:
            continue
        has_bulge = bool(np.any(np.asarray(c["Vbul"], float) != 0.0))
        if want_bulge is not None and has_bulge != want_bulge:
            continue
        if best is None or len(c["R"]) > len(curves[best]["R"]):
            best = name
    return best


def fig_example_curve(curves, galmeta, fits_by_model, constants, fiducial, name,
                      models_shown=("baryons", "nfw", "burkert", "mond")):
    """One named galaxy: the measurements with their errors, and every model over them.

    This is the figure that lets a reader see what the fitting is actually doing, so it
    gets a full-width panel of its own rather than a cell in a grid. Five series are drawn
    (four models plus the data), which the palette's adjacent-pairlist rule permits for
    line figures; each also carries a distinct dash pattern, so identity never rests on
    colour.
    """
    import fitting as _f
    _style()
    c, gal = curves[name], galmeta[name]
    fig, ax = plt.subplots(figsize=(6.0, 3.6))

    ax.errorbar(c["R"], c["Vobs"], yerr=c["eV"], fmt="o", color=INK,
                ecolor="#b8b7b2", markersize=3.0, elinewidth=0.8, capsize=1.5,
                zorder=5, linestyle="none", label="measured (with $1\\sigma$ errors)")

    for model in models_shown:
        f = next((q for q in fits_by_model.get(model, [])
                  if q["galaxy"] == name and q["status"] == "ok"), None)
        if f is None:
            continue
        vmod, cu, _ = _f.predict(model, c, gal, f["params"], constants, fiducial)
        chi2r = f.get("chi2_reduced")
        lab = MODEL_LABEL[model] + (f"  ($\\chi^2_\\nu$ = {chi2r:.2f})"
                                    if chi2r is not None else "")
        ax.plot(cu["R"], vmod, color=_color(model), linestyle=MODEL_DASH[model],
                linewidth=1.5, zorder=4 if model != "baryons" else 3, label=lab)

    ax.set_xlabel("radius from galaxy centre, $R$  (kpc)")
    ax.set_ylabel("circular rotation speed, $V$  (km s$^{-1}$)")
    q = gal.get("quality")
    ax.set_title(f"{name}  --  {len(c['R'])} measured points, quality class "
                 f"{int(q) if q else '?'}, distance {gal['D']:.1f} Mpc, "
                 f"inclination {gal['inc']:.0f}$^\\circ$",
                 fontsize=8, color=INK, loc="left")
    ax.legend(loc="lower right", fontsize=7, ncol=1)
    ax.set_ylim(bottom=0)
    ax.set_xlim(left=0)
    return _save(fig, "fig_example_curve.pdf")


def fig_example_curves(curves, galmeta, fits_by_model, constants, fiducial, names,
                       models_shown=("baryons", "nfw", "burkert", "mond")):
    """The same overlay for three galaxies spanning the sample, as small multiples.

    One series per model per panel, a shared legend, and no direct annotations: the
    colliding in-axes labels of the earlier version made two of the three panels
    unreadable, and a single legend serves the same purpose without overlap.
    """
    import fitting as _f
    _style()
    n = len(names)
    fig, axes = plt.subplots(1, n, figsize=(2.5 * n + 0.6, 2.7), sharey=False)
    axes = np.atleast_1d(axes)
    handles = None
    for ax, name in zip(axes, names):
        c, gal = curves[name], galmeta[name]
        ax.errorbar(c["R"], c["Vobs"], yerr=c["eV"], fmt="o", color=INK,
                    ecolor="#b8b7b2", markersize=2.4, elinewidth=0.6, zorder=5,
                    linestyle="none", label="measured")
        for model in models_shown:
            f = next((q for q in fits_by_model.get(model, [])
                      if q["galaxy"] == name and q["status"] == "ok"), None)
            if f is None:
                continue
            vmod, cu, _ = _f.predict(model, c, gal, f["params"], constants, fiducial)
            ax.plot(cu["R"], vmod, color=_color(model), linestyle=MODEL_DASH[model],
                    linewidth=1.3, zorder=4, label=MODEL_LABEL[model])
        ax.set_title(name, fontsize=8, color=INK)
        ax.set_xlabel("$R$ (kpc)", fontsize=7.5)
        # Every panel carries the y label: the three vertical scales differ by factors of
        # several, so a single label on the left panel invites the reader to compare
        # heights across panels that are not on the same scale.
        ax.set_ylabel("$V$ (km s$^{-1}$)", fontsize=7.5)
        ax.set_ylim(bottom=0)
        ax.set_xlim(left=0)
        if handles is None:
            handles, labels = ax.get_legend_handles_labels()
    # Reserve a strip at the bottom for the shared legend before placing it, otherwise it
    # lands on top of the x-axis labels.
    fig.tight_layout(rect=(0, 0.13, 1, 1))
    if handles:
        fig.legend(handles, labels, loc="lower center", ncol=5, fontsize=7,
                   bbox_to_anchor=(0.5, 0.0))
    return _save(fig, "fig_example_curves.pdf")


def make_all(audit_obj, validation, per_model_fits, curves, galmeta, constants, fiducial):
    """Every figure, with the ones whose inputs are missing recorded as absent."""
    made = {}
    made["parameter_counts_A"] = fig_parameter_counts(audit_obj["deliverable_3_and_4_counts"], "A")
    made["parameter_counts_B"] = fig_parameter_counts(audit_obj["deliverable_3_and_4_counts"], "B")
    made["chi2_cdf"] = fig_chi2_cdf(audit_obj["fit_quality"], per_model_fits, "A")
    made["contamination"] = fig_contamination(validation["contamination_matrix"])
    made["recovery"] = fig_recovery(validation["recovery"])

    eff = audit_obj["deliverable_5_effective_count"]
    try:
        import fitting as _fitting
        _ylo = _fitting.BOUNDS["Ydisk"]["lo"]
    except Exception:
        _ylo = None
    made["ml_vs_sps"] = fig_ml_vs_sps(eff.get("ml_against_sps", {}), per_model_fits,
                                      bound_lo=_ylo)
    cm = eff.get("nfw_concentration_mass", {})
    cm_rel = None
    try:
        import external_constants as _ext
        v = _ext.require("concentration_mass")["value"]
        xs = np.logspace(7.5, 14.0, 60)
        cm_rel = (xs, 10.0 ** (v["a"] + v["b"] * (np.log10(xs) - v["pivot"])),
                  float(v["scatter_dex"]))
    except Exception:
        cm_rel = None
    made["cm_relation"] = fig_relation(
        cm, "M200", "c_fitted",
        r"halo mass $M_{200}$ (M$_\odot$)", "fitted concentration $c$",
        "NFW fits against the concentration-mass relation", "fig_cm_relation.pdf",
        relation=cm_rel, bound_line=1.0,
        bound_label="lower edge of the search box ($c=1$)")
    bsr = eff.get("burkert_surface_density", {})
    made["burkert_sigma"] = fig_deviation_hist(
        bsr,
        r"deviation of $\log_{10}(\rho_0 r_{\rm core})$ from the published value (dex)",
        "Cored halos against the constant-central-surface-density relation",
        "fig_burkert_sigma0.pdf",
        published_scatter=(bsr.get("relation") or {}).get("scatter_dex"))
    made["a0"] = fig_a0(eff.get("mond_a0_universality", {}))

    # The single-object figure, and a three-galaxy contrast set. Both pick their galaxies
    # by rules fixed on sampling and quality alone, never on how any model fitted them.
    primary = pick_example_galaxy(curves, galmeta)
    if primary and per_model_fits:
        made["example_curve"] = fig_example_curve(curves, galmeta, per_model_fits,
                                                  constants, fiducial, primary)
        # Contrast set: the best-sampled bulgeless disc (the primary), the best-sampled
        # galaxy that has a bulge, and the best-sampled dwarf -- "dwarf" meaning the
        # lowest-luminosity galaxy with at least 15 points, so the panel is not a curve of
        # four points. Chosen this way so the three panels span the sample rather than its
        # alphabet: the earlier version showed CamB, D512-2 and D564-8, which are simply
        # the first three names and are all small dwarfs.
        with_bulge = pick_example_galaxy(curves, galmeta, want_bulge=True)
        eligible = [n for n in sorted(set(curves) & set(galmeta))
                    if len(curves[n]["R"]) >= 15 and galmeta[n].get("L36")]
        dwarf = min(eligible, key=lambda n: galmeta[n]["L36"]) if eligible else None
        names = [n for n in (primary, with_bulge, dwarf) if n]
        seen, ordered = set(), []
        for n in names:
            if n not in seen:
                seen.add(n); ordered.append(n)
        if ordered:
            made["example_curves"] = fig_example_curves(curves, galmeta, per_model_fits,
                                                        constants, fiducial, ordered)
    return {k: (os.path.relpath(v, ROOT) if v else None) for k, v in made.items()}
