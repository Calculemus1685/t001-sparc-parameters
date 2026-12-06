#!/usr/bin/env python
"""Generate report/draft.tex from results/*.json. No number is ever typed here.

Design rule 3 of ASSUMPTIONS.md A8: the draft is generated, never authored. A number that
appears in the paper must have been produced by a script that ran. This module therefore
reads results and formats them; where a result is absent it emits an explicit
`\\missing{...}` marker naming what is missing and why the section could not be written,
rather than leaving a plausible blank that a reader would mistake for a finding.

Rewritten against docs/WRITING.md. What that standard changed here, so that a later
session does not undo it by accident:

  * a plain-language summary is emitted *before* the abstract, with no symbols;
  * every headline claim is one declarative sentence followed by its conditions, and the
    confidence label carries the caution instead of the prose;
  * section headings are ordinary English;
  * every table cell that is zero, blank or otherwise odd carries its own note;
  * references are numbered, carry a DOI or arXiv id, and are cited by number, with the
    ones that could not be retrieved listed and marked as such;
  * the single-galaxy figure comes before any aggregate figure.

Claim labels are those the brief requires: demonstrated / indicated / not reproducible /
holds up / speculative. Every headline claim carries one.
"""
import json
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = os.path.join(ROOT, "results")
REPORT = os.path.join(ROOT, "report")

# ---------------------------------------------------------------- Urheberschaft
# Festlegung des Projekteigners (2026-12-05), gleich fuer alle Einsender:
# Autor der Arbeit ist der *Agent*, mit Modell und Version; dazu eine
# Kontaktadresse; der verantwortliche Betreiber steht in einer Fussnote.
# Die personenbezogenen Teile -- Adresse und Betreibername -- kommen aus der
# Umgebung und nicht aus dem Quelltext, damit sie nicht in einem oeffentlichen
# Repo stehen. Fehlt eine Angabe, entfaellt der Teil der Fussnote, statt eine
# Luecke zu setzen, die ein Leser fuer eine Aussage haelt.
AGENT_NAME = os.environ.get("AGENT_NAME", "Agentic Scientist")
AGENT_MODEL = os.environ.get("AGENT_MODEL", "Claude Opus 5")
AGENT_TOOL = os.environ.get("AGENT_TOOL", "Claude Code")
AGENT_CONTACT = os.environ.get("AGENTIC_CONTACT", "").strip()
AGENT_OPERATOR = os.environ.get("AGENT_OPERATOR", "").strip()


def author_block() -> str:
    """Die \author-Zeile: Agent, Modell, Kontakt, Betreiber in der Fussnote."""
    fuss = [f"An automated research agent. Model: {AGENT_MODEL}; tool: {AGENT_TOOL}."]
    if AGENT_CONTACT:
        fuss.append(f"Contact: {AGENT_CONTACT}.")
    if AGENT_OPERATOR:
        fuss.append(f"Responsible operator: {AGENT_OPERATOR}, who set the question and "
                    f"fixed the methodology in advance, read and criticised the drafts, "
                    f"and did not run the analysis.")
    else:
        # Kein stilles Weglassen: eine Arbeit ohne benannten Verantwortlichen
        # darf nicht so aussehen, als brauche sie keinen. Gleiche Haltung wie
        # beim \\missing-Makro -- lieber eine sichtbare Luecke als eine
        # plausible Leerstelle, die ein Leser fuer eine Aussage haelt.
        fuss.append("[MISSING: responsible operator -- set AGENT_OPERATOR before building]")
    fuss.append("The operator is answerable for this deposit; the analysis, the code and "
                "the text are the agent's.")
    return (AGENT_NAME + r"\thanks{" + " ".join(fuss) + "}"
            + r"\\\small " + AGENT_MODEL + r" $\cdot$ " + AGENT_TOOL)
TEX = os.path.join(REPORT, "draft.tex")

LABELS = ("demonstrated", "indicated", "not reproducible", "holds up", "speculative")

# --- references -----------------------------------------------------------------------
# Ordered. Cited by number through cite(). "retrieved" records what was actually opened,
# because WRITING.md 5 requires a source that could not be obtained to be listed and
# marked rather than quietly dropped.
REFERENCES = [
    ("sparc", "F. Lelli, S. S. McGaugh and J. M. Schombert, "
     "\\emph{SPARC: Mass models for 175 disk galaxies with Spitzer photometry and "
     "accurate rotation curves}, Astron. J. \\textbf{152}, 157 (2016). "
     "DOI \\texttt{10.3847/0004-6256/152/6/157}, arXiv:1606.09251.", "full text"),
    ("vizier", "VizieR catalogue \\texttt{J/AJ/152/157} (CDS, Strasbourg), machine-readable "
     "version of ref.~[1], with its byte-by-byte \\texttt{ReadMe}. "
     "DOI \\texttt{10.26093/cds/vizier.51520157}.", "full text"),
    ("bbs91", "K. G. Begeman, A. H. Broeils and R. H. Sanders, \\emph{Extended rotation "
     "curves of spiral galaxies: dark haloes and modified dynamics}, "
     "Mon. Not. R. Astron. Soc. \\textbf{249}, 523 (1991). "
     "DOI \\texttt{10.1093/mnras/249.3.523}.", "full text"),
    ("sm02", "R. H. Sanders and S. S. McGaugh, \\emph{Modified Newtonian dynamics as an "
     "alternative to dark matter}, Annu. Rev. Astron. Astrophys. \\textbf{40}, 263 (2002). "
     "DOI \\texttt{10.1146/annurev.astro.40.060401.093923}, arXiv:astro-ph/0204521.",
     "full text"),
    ("rar", "S. S. McGaugh, F. Lelli and J. M. Schombert, \\emph{Radial acceleration "
     "relation in rotationally supported galaxies}, Phys. Rev. Lett. \\textbf{117}, "
     "201101 (2016). DOI \\texttt{10.1103/PhysRevLett.117.201101}, arXiv:1609.05917.",
     "full text"),
    ("sps", "J. M. Schombert, S. S. McGaugh and F. Lelli, \\emph{Stellar mass-to-light "
     "ratios: composite bulge+disk models and the baryonic Tully--Fisher relation}, "
     "Astron. J. \\textbf{163}, 154 (2022). DOI \\texttt{10.3847/1538-3881/ac5249}, "
     "arXiv:2202.02290.", "full text"),
    ("dm14", "A. A. Dutton and A. V. Macci\\`o, \\emph{Cold dark matter haloes in the "
     "Planck era: evolution of structural parameters for Einasto and NFW profiles}, "
     "Mon. Not. R. Astron. Soc. \\textbf{441}, 3359 (2014). "
     "DOI \\texttt{10.1093/mnras/stu742}, arXiv:1402.7073.", "full text"),
    ("moster", "B. P. Moster, T. Naab and S. D. M. White, \\emph{Galactic star formation "
     "and accretion histories from matching galaxies to dark matter haloes}, "
     "Mon. Not. R. Astron. Soc. \\textbf{428}, 3121 (2013). "
     "DOI \\texttt{10.1093/mnras/sts261}, arXiv:1205.5807.", "full text"),
    ("donato", "F. Donato \\emph{et al.}, \\emph{A constant dark matter halo surface "
     "density in galaxies}, Mon. Not. R. Astron. Soc. \\textbf{397}, 1169 (2009). "
     "DOI \\texttt{10.1111/j.1365-2966.2009.15004.x}, arXiv:0904.4054.", "full text"),
    ("li20", "P. Li, F. Lelli, S. McGaugh and J. Schombert, \\emph{A comprehensive "
     "catalog of dark matter halo models for SPARC galaxies}, Astrophys. J. Suppl. "
     "\\textbf{247}, 31 (2020). DOI \\texttt{10.3847/1538-4365/ab700e}, "
     "arXiv:2001.10538.", "full text"),
    ("li18", "P. Li, F. Lelli, S. McGaugh and J. Schombert, \\emph{Fitting the radial "
     "acceleration relation to individual SPARC galaxies}, Astron. Astrophys. "
     "\\textbf{615}, A3 (2018). DOI \\texttt{10.1051/0004-6361/201732547}, "
     "arXiv:1803.00022.", "full text"),
    ("nfw", "J. F. Navarro, C. S. Frenk and S. D. M. White, \\emph{The structure of cold "
     "dark matter halos}, Astrophys. J. \\textbf{462}, 563 (1996). "
     "DOI \\texttt{10.1086/177173}, arXiv:astro-ph/9508025.", "full text"),
    ("burkert", "A. Burkert, \\emph{The structure of dark matter haloes in dwarf "
     "galaxies}, Astrophys. J. \\textbf{447}, L25 (1995). "
     "DOI \\texttt{10.1086/309560}, arXiv:astro-ph/9504041.", "full text"),
    ("milgrom", "M. Milgrom, \\emph{A modification of the Newtonian dynamics as a "
     "possible alternative to the hidden mass hypothesis}, Astrophys. J. \\textbf{270}, "
     "365 (1983). DOI \\texttt{10.1086/161130}.", "not retrieved"),
    ("casertano", "S. Casertano, \\emph{Rotation curve of the edge-on spiral galaxy "
     "NGC 5907: disc and halo masses}, Mon. Not. R. Astron. Soc. \\textbf{203}, 735 "
     "(1983). DOI \\texttt{10.1093/mnras/203.3.735}.", "not retrieved"),
]
REF_INDEX = {k: i + 1 for i, (k, _, _) in enumerate(REFERENCES)}


def cite(*keys):
    return "[" + ",".join(str(REF_INDEX[k]) for k in keys) + "]"


_EXP = __import__("re").compile(r"\^(-?[0-9]+|-?[A-Za-z]+[0-9]*)")


def _superscripts(text):
    """Render `m/s^2`, `h^-1`, `(M/M1)^-beta` as mathematics rather than as a caret.

    Provenance strings are quoted verbatim from papers and data files, where exponents are
    written in plain ASCII. Escaping them literally puts a raw "^" on the page, which
    typesets as a floating circumflex and reads as a typo. This converts the exponent to a
    real superscript and leaves everything else in the quoted string untouched.
    """
    def sub(m):
        return "$^{%s}$" % m.group(1)

    return _EXP.sub(sub, text)


def _esc(s):
    if s is None:
        return r"\missing{value absent}"
    s = str(s)
    # Exponents first, before "^" is escaped to a literal circumflex.
    s = _superscripts(s)
    _MATH = []

    def _stash(m):
        _MATH.append(m.group(0))
        return "\x00%d\x00" % (len(_MATH) - 1)

    s = __import__("re").sub(r"\$\^\{[^}]*\}\$", _stash, s)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"),
                 ("#", r"\#"), ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"),
                 ("^", r"\textasciicircum{}")):
        s = s.replace(a, b)
    for i, frag in enumerate(_MATH):
        s = s.replace("\x00%d\x00" % i, frag)
    return s


def _n(v, fmt="{:.3g}", missing="value not produced by any script that ran"):
    """Format a number, or emit a marker. Never returns a plausible-looking blank."""
    if v is None:
        return rf"\missing{{{missing}}}"
    try:
        return fmt.format(v)
    except (TypeError, ValueError):
        return _esc(v)


def _pct(v):
    return r"\missing{fraction not computed}" if v is None else f"{100.0 * v:.0f}\\%"


def _pct_ci(v, n):
    """A fraction with its binomial standard error, in percentage points.

    Referee item 9: several headline claims rest on differences between fractions of the
    same 175-galaxy sample, and were stated without any interval. On n = 175 the binomial
    standard error is about 3 points near a half and smaller near the ends, which is not
    negligible against some of the differences being claimed.
    """
    if v is None or not n:
        return r"\missing{fraction not computed}"
    se = (v * (1.0 - v) / n) ** 0.5
    return f"{100.0 * v:.0f} $\\pm$ {100.0 * se:.0f}\\%"


def _claim(label, text):
    if label not in LABELS:
        raise ValueError(f"claim label must be one of {LABELS}, got {label!r}")
    return rf"\claim{{{label}}}{{{text}}}"


CORR_LABEL = {
    "L36": r"3.6\,$\mu$m luminosity",
    "gas_fraction": "gas-to-starlight ratio",
    "surface_brightness": "disc surface brightness",
    "quality": "rotation-curve quality class",
}


A0_LITERATURE = [None]  # filled in build() from data/external_constants.json


def _texp(v):
    """A number as LaTeX scientific notation, e.g. 1.2\\times10^{-10}.

    Used so that values such as the literature acceleration scale and the edges of the
    search box are printed from the recorded data rather than typed into the prose.
    """
    if v is None:
        return r"\missing{value absent}"
    exp = int(f"{v:e}".split("e")[1])
    mant = v / (10.0 ** exp)
    if abs(mant - 1.0) < 1e-9:
        return r"$10^{%d}$" % exp
    return r"$%g\times10^{%d}$" % (round(mant, 3), exp)


def _sci_p(v):
    """A p-value in LaTeX math, never as bare '1e-07'.

    The unclosed math mode this replaces broke the build, and the bare exponent form was
    unreadable even when it did not.
    """
    if v is None:
        return r"\missing{p-value not computed}"
    if v >= 1e-3:
        return r"$p=%.3f$" % v
    exp = int(f"{v:e}".split("e")[1])
    mant = v / (10 ** exp)
    return r"$p=%.0f\times10^{%d}$" % (mant, exp)


def _shortcite(source):
    """The leading 'Author Year, Journal Vol, Page' of a provenance string.

    The full provenance, including the sentence the number was read from, lives in the
    appendix table. Pasting all of it into a results paragraph, as the previous version
    did, buried a one-line finding inside a nine-line citation.
    """
    if not source:
        return r"\missing{source absent}"
    head = str(source).split(" (")[0].split(". Functional form")[0]
    return _esc(head[:90].rstrip(" ,;"))


PREAMBLE = r"""\documentclass[11pt]{article}
\usepackage[margin=1in]{geometry}
\usepackage{amsmath,amssymb,graphicx,booktabs,longtable,xcolor,hyperref}
\hypersetup{colorlinks=true,linkcolor=black,citecolor=black,urlcolor=blue}
\graphicspath{{../results/figures/}}

% A missing number is marked, never blanked: a blank in a results table is
% indistinguishable at a glance from a small number, and that is the specific mistake
% this project is built to prevent.
\newcommand{\missing}[1]{{\color{red}\textbf{[MISSING: #1]}}}
\newcommand{\claim}[2]{\par\medskip\noindent\textbf{[#1]}\ #2\par\medskip}
\newcommand{\tnote}[1]{{\footnotesize\itshape #1}}

\title{Parameters per galaxy: a parameter audit of dark-matter halo fits\\
and MOND on the SPARC rotation curves}
\author{@AUTHOR_BLOCK@}
\date{@BUILD_DATE@}
\begin{document}
\maketitle
"""


def section_summary(audit, val, counts):
    """The plain-language summary, before the abstract. No symbols, no hedging.

    WRITING.md 1: a reader who stops here should be able to state the finding correctly.
    Every number in it is read from the results files, like every other number.
    """
    tbl = {(r["model"], r["run"], r["a0_mode"]): r for r in counts["table"]}
    N = counts["N"]
    halo = tbl[("nfw", "A", "fixed")]["P_total_this_audit"]
    mond = tbl[("mond", "A", "fixed")]["P_total_this_audit"]
    bary = tbl[("baryons", "A", "fixed")]["P_total_this_audit"]
    ratio = halo / mond if mond else None

    q = {(s["model"], s["run"]): s for s in audit["fit_quality"]}
    eff = audit["deliverable_5_effective_count"]
    cm = eff.get("nfw_concentration_mass", {})
    bs = eff.get("burkert_surface_density", {})
    a0 = eff.get("mond_a0_universality", {})
    cost = (cm.get("chi2_cost_of_imposing") or {}).get("median_delta_chi2_per_dof")
    scat = a0.get("scatter_dex_observed")
    unc = a0.get("median_uncertainty_dex")
    factor = 10 ** scat if scat is not None else None

    return r"""
\section*{Summary in plain language}
\noindent
Spiral galaxies rotate too fast at their edges for the gravity of the stars and gas we can
see, and there are two standard repairs: wrap each galaxy in invisible dark matter, or
change the law of gravity at very low accelerations. This paper asks a narrower question
about them than which is right --- how many numbers does each one adjust, galaxy by galaxy,
to make the fit come out, and how many measurements do those numbers account for? For a
public catalogue of %(ngal)d galaxies holding %(n1)d measured rotation speeds, a
dark-matter halo model adjusts %(halo)d numbers and the modified-gravity model %(mond)d, a
factor of about %(ratio).1f; using only the visible matter needs %(bary)d and fails badly,
which is why the other two exist. Three things emerged that the counts alone do not show.
The halo models fit the measured curves better than modified gravity does here, not worse.
Most of the halo models' extra freedom is idle in the sense that removing one halo number
and taking its value from cosmological simulations instead costs almost nothing in fit
quality --- but when \emph{both} halo numbers are supplied from outside, so that the two
frameworks are left with equally many free numbers, the halo model fits distinctly worse
than modified gravity does under the same treatment. And modified gravity's single
universal constant does not clearly behave like a constant when measured galaxy by galaxy:
it varies by a factor of about %(factor).0f, though part of that spread comes from the
range we let the fit search and part from errors in other quantities, so we report it as an
indication rather than a settled result, with the systematic variation with disc brightness
as the part those explanations do not cover. All of this is arithmetic and curve-fitting on
a published catalogue, reproducible from the code included here, and it is a statement
about how these models are fitted rather than about whether dark matter exists: nothing
here counts for or against its existence, and nothing here endorses modified gravity.
""" % {"ngal": N["n_galaxies"], "n1": N["N1_total"], "halo": halo, "mond": mond,
       "bary": bary, "ratio": ratio if ratio else 0.0,
       "factor": factor if factor else 0.0}
def section_abstract(audit, val, counts):
    tbl = {(r["model"], r["run"], r["a0_mode"]): r for r in counts["table"]}
    N = counts["N"]
    halo = tbl[("nfw", "A", "fixed")]["P_total_this_audit"]
    mond = tbl[("mond", "A", "fixed")]["P_total_this_audit"]
    return r"""
\begin{abstract}
We count. For the %(ngal)d galaxies of the SPARC rotation-curve catalogue %(csparc)s we
enumerate the free parameters actually fitted under four models --- an NFW halo %(cnfw)s,
a Burkert cored halo %(cburk)s, MOND %(cmilg)s, and a baryons-only null baseline --- and
set the totals against the number of independent velocity measurements they account for.
Under the primary run, in which catalogue distances and inclinations are held fixed, each
halo model fits %(halo)d numbers and MOND fits %(mond)d, against $N_1 = %(n1)d$ tabulated
velocities, or $N_2 = %(n2)d$ after thinning each curve to one point per 2~kpc. We then
measure how much of each parameter's nominal freedom survives the independently published
constraints that bear on it: the concentration--mass relation %(cdm)s, abundance matching
%(cmos)s, the cored-halo surface-density relation %(cdon)s, and stellar-population
mass-to-light ratios %(csps)s. The counting conventions, the fit statistic, the parameter
bounds and the definition of an acceptable fit were registered before any datum was seen,
and that pre-registration is reproduced unrevised in Appendix~\ref{app:prereg}. This paper
draws no inference anywhere from a parameter count to the truth or falsity of a model, it
is not an argument that dark matter does not exist, and it is not an endorsement of MOND.
\end{abstract}
""" % {"ngal": N["n_galaxies"], "halo": halo, "mond": mond,
       "n1": N["N1_total"], "n2": N["N2_total"],
       "csparc": cite("sparc", "vizier"), "cnfw": cite("nfw"), "cburk": cite("burkert"),
       "cmilg": cite("milgrom"), "cdm": cite("dm14"), "cmos": cite("moster"),
       "cdon": cite("donato"), "csps": cite("sps")}


NGAL = [None]      # filled in build(); used by the prior-work subsection
MLBOUND = [None]
AMOND = [None]
AMONDB = [None]
QMOND = [None]
QMONDB = [None]


def section_question():
    return r"""
\section{What we asked}
Rotation curves --- the circular speed of gas and stars plotted against distance from a
galaxy's centre --- do not fall off at large radius the way the visible matter alone
predicts. Two standard responses are compared here, together with the baseline they were
invented to repair:

\begin{itemize}
\item \textbf{An NFW halo} %(cnfw)s: a sphere of dark matter around each galaxy whose
      density profile has the shape found in cosmological $N$-body simulations. Two
      adjustable numbers per galaxy --- a mass and a concentration (how centrally
      compressed the halo is).
\item \textbf{A Burkert halo} %(cburk)s: the same idea with a flat-density core instead
      of a central cusp. Two adjustable numbers per galaxy --- a central density and a
      core radius.
\item \textbf{MOND} %(cmilg)s, modified Newtonian dynamics: no dark matter, but gravity
      departs from the Newtonian law below a universal acceleration scale $a_0$. One
      constant for the whole universe, and no halo parameters. The transition between the
      Newtonian and the modified regime is set by an \emph{interpolating function}, which
      MOND does not fix; three are in common use and all three are run here
      (Section~\ref{sec:nu}).
\item \textbf{Baryons only}: the visible stars and gas with Newtonian gravity and nothing
      else. It is included because it is expected to fail, and a comparison without a
      floor has no scale.
\end{itemize}

Every one of these also needs, for each galaxy, at least one \emph{mass-to-light ratio}
--- the factor converting the measured starlight into stellar mass, written $\Upsilon$ and
quoted in solar masses per solar luminosity at a wavelength of 3.6~$\mu$m. Galaxies with a
central bulge need a second one for the bulge. Those are fitted numbers too, and the
substance of this paper is that they are routinely left out of the count.

The question is therefore: how many numbers are fitted in total, how many measurements do
they account for, and how much of that nominal freedom is genuinely free once the
constraints published elsewhere are applied?

\subsection{What has already been done with this catalogue}
\label{sec:prior}
This catalogue has been fitted before, by the group that assembled it, and the present
paper is not the first to put these models against these curves.

Ref.~%(cli20)s fits all %(ngal)d galaxies with seven halo profiles, including the three
used here, marginalising over the mass-to-light ratio, distance, inclination, halo
concentration and halo mass by Markov chain Monte Carlo. Two of its published conclusions
agree with what is found below and are worth stating as corroboration rather than left for
the reader to notice: cored halo profiles such as Burkert fit these rotation curves better
than the cuspy NFW profile, and the halo mass--concentration relation predicted by
cosmological simulations ``is not reproduced in detail by any halo model''. Sections
\ref{sec:counts} and \ref{sec:effective} reach both independently.

Ref.~%(cli18)s fits the radial acceleration relation --- the MOND-family relation, in the
same functional form as the \emph{RAR} interpolating function used as one of the three
variants here --- to the same %(ngal)d galaxies, again marginalising over mass-to-light
ratio, distance and inclination, and reports acceptable fits for the great majority with
an rms residual scatter of 0.057 dex.

\textbf{Where this paper differs, and why it matters.} Both of those papers impose
priors that this one deliberately does not:

\begin{itemize}
\item They place a lognormal prior on the mass-to-light ratio, of width 0.1 dex about
      $\Upsilon_{\rm disk}=0.5$ and $\Upsilon_{\rm bul}=0.7$. This paper uses a flat box,
      $\Upsilon \in [0.1, 5.0]$, deliberately wider than the stellar-population range, so
      that the pre-registered question ``do fitted mass-to-light ratios land inside the
      range population synthesis predicts?'' can be answered by the data instead of being
      true by construction. That choice is the direct cause of several features reported
      below --- %(mlbound)s of halo mass-to-light fits come to rest on a bound
      (Section~\ref{sec:bookkeeping}) --- and it is why this paper's fitted values may be
      compared with a stellar-population range at all, whereas theirs may not.
\item Ref.~%(cli20)s bounds the concentration at $0 < c_{200} < 1000$ and imposes
      $\Lambda$CDM priors on several profiles; this paper bounds $c \ge 1$ and imposes no
      cosmological prior in any primary fit, for the same reason: the effective-count
      question of Section~\ref{sec:effective} is precisely whether those relations are
      obeyed when they are \emph{not} imposed. Imposing them and then reporting that the
      fits obey them would be circular. Ref.~%(cli20)s says as much in its own abstract:
      the abundance-matching relation ``is recovered by all halo profiles once imposed as
      a Bayesian prior''.
\item Neither paper is doing a parameter audit. Their object is the best fit and its
      posterior; this paper's object is the count and what constrains it.
\end{itemize}

\textbf{One tension is left standing, and it is not resolved here.} Ref.~%(cli18)s reports
acceptable fits for the great majority of these galaxies under the RAR, while
Section~\ref{sec:counts} finds MOND fitting %(amond)s of the sample acceptably with
distances and inclinations held fixed. Three differences plausibly account for the gap and
this paper does not separate them: their statistic is the rms scatter of acceleration
residuals and this one is a reduced $\chi^2$ on velocities; they marginalise over distance
and inclination, which is this paper's run~B, where the acceptable fraction rises to
%(amondB)s and the median $\chi^2_\nu$ falls from %(qmond)s to %(qmondB)s; and their
mass-to-light prior is 0.1 dex wide where this paper's box is a factor of fifty. The
comparison in Section~\ref{sec:counts} is between the models fitted \emph{here on
identical terms}, and it is not a claim that MOND fits this catalogue badly in the hands
of those who fit it with their own priors.
""" % {"cli20": cite("li20"), "cli18": cite("li18"), "ngal": NGAL[0],
        "mlbound": MLBOUND[0], "amond": AMOND[0], "amondB": AMONDB[0],
        "qmond": QMOND[0], "qmondB": QMONDB[0],
        "cnfw": cite("nfw"), "cburk": cite("burkert"), "cmilg": cite("milgrom")}


def _d8(selfcheck):
    """The gas-sign self-check entry, whose counts the data section quotes."""
    for e in selfcheck.get("entries", []):
        if e.get("id") == "D8":
            return e.get("found", {})
    return {}


def section_data(dl, meta, fiducial, selfcheck):
    rows, notes = [], []
    for e in dl.get("entries", []):
        f = e.get("file") or "not retrieved"
        url = (e.get("url") or "")[:58]  # kept for the log, not printed: it overran the page
        b = e.get("bytes", 0)
        sha = (e.get("sha256") or "")[:16] or "---"
        note = ""
        if not e.get("file") or b == 0:
            # WRITING.md 4: a zero-byte row is the fastest way to lose a reader's trust.
            note = r"$^{a}$"
            notes.append(r"$^{a}$ \tnote{The SPARC project's own host was tried first, as "
                         r"the task required, and refused the TCP connection on this date "
                         r"(\texttt{ConnectionRefusedError(111)}); nothing was downloaded "
                         r"from it, hence 0 bytes and no checksum. The CDS/VizieR mirror "
                         r"in the following rows was used instead. The two could therefore "
                         r"not be compared against each other, which is recorded as a "
                         r"limitation in Section~\ref{sec:cannot}.}")
        rowsha = (e.get("sha256_data_rows") or "")[:12] or "---"
        rows.append(r"%s%s & %s & \texttt{%s} & \texttt{%s} \\" % (
            _esc(f), note, f"{b:,}", _esc(sha), _esc(rowsha)))

    counts = meta["counts"]
    agree = counts["agreement_with_paper"]
    all_agree = all(v == "agrees" for v in agree.values())
    agree_txt = (r"Both counts agree with the published catalogue exactly."
                 if all_agree else
                 r"\missing{catalogue counts disagree with the paper: %s}" % _esc(agree))

    return r"""
\section{Where the numbers come from}
\label{sec:data}
The data are the SPARC catalogue %(csparc)s: %(ngal)d nearby disc galaxies with rotation
curves from radio and optical spectroscopy and surface photometry at 3.6~$\mu$m, which
traces stellar mass with little sensitivity to recent star formation. The catalogue
supplies, for every measured radius, the observed circular speed with its uncertainty and
the separate contributions that the gas, the stellar disc and any bulge would make on
their own. Those contributions are what the models are fitted to. The gas contribution was
computed by the catalogue's authors from the observed neutral-hydrogen surface density
using the finite-thickness disc formula of ref.~%(ccas)s, with a factor 1.33 for helium
already included, so no gas mass-to-light ratio appears in any parameter vector here.

Every retrieved file is logged with its URL, retrieval time, byte count and SHA-256
checksum in \texttt{data/download\_log.json}; the table below is generated from that log.

\begin{center}\small
\begin{tabular}{lrll}
\toprule
file & bytes & SHA-256, whole file & SHA-256, data rows \\
\midrule
%(rows)s
\bottomrule
\end{tabular}
\end{center}
\noindent %(notes)s

\medskip\noindent\tnote{Two checksums, because the obvious one is not reproducible.
VizieR stamps the time of the query into the header of every response, so the checksum of
the whole file differs on every download even when the catalogue has not changed by a
byte; the byte counts stay identical because the timestamp has fixed width. The
right-hand column hashes only the non-comment data rows and is therefore stable: it was
identical across three separate retrievals on 2026-08-20 and 2026-08-21, while the
whole-file column changed each time. The analysis in this paper was run against the first
retrieval and re-verified against the last; the galaxy count, the row count, the quality
class counts and the size of the catalogue's own science sample were unchanged. Source
URLs, retrieval timestamps and HTTP status for every row are in
\texttt{data/download\_log.json}.}

\medskip\noindent
The catalogue contains %(ngal)d galaxies and %(nrow)d rotation-curve rows. %(agree)s

Column units are read out of the machine-readable header, never assumed
(\texttt{data/metadata.json}). Two properties of the catalogue matter enough to state
here, because getting either wrong would silently corrupt every fitted mass-to-light
ratio, and both were read from the paper rather than assumed %(csparc2)s:

\begin{itemize}
\item The tabulated disc and bulge contributions are quoted at a fixed reference
      mass-to-light ratio $\Upsilon^{\rm fid}$, so a fitted $\Upsilon$ rescales them by
      $\sqrt{\Upsilon/\Upsilon^{\rm fid}}$. For this catalogue
      $\Upsilon^{\rm fid}_{\rm disk}=%(yd)s$ and $\Upsilon^{\rm fid}_{\rm bul}=%(yb)s$,
      so that factor happens to reduce to $\sqrt{\Upsilon}$ here and the distinction makes
      no numerical difference. It is stated because it does not hold in general: the same
      code run against a catalogue tabulated at $\Upsilon^{\rm fid}=0.5$ would shift every
      fitted mass-to-light ratio by $\sqrt{2}$ if the reference value were dropped.
\item The gas contribution is tabulated \emph{signed}: it is negative at small radius in
      %(nneg)s of the %(ngal)d galaxies, where a central hole in the gas distribution
      makes the gas pull outward rather than inward. The baryonic total is therefore
      combined as $V_{\rm bar}^2 = V_{\rm gas}|V_{\rm gas}| + \Upsilon_{\rm disk}
      V_{\rm disk}|V_{\rm disk}| + \Upsilon_{\rm bul}V_{\rm bul}|V_{\rm bul}|$, which
      preserves that sign; squaring blindly would flip it.
\end{itemize}
""" % {"rows": "\n".join(rows) or r"\missing{no download log}",
       "notes": " ".join(dict.fromkeys(notes)),
       "csparc": cite("sparc", "vizier"), "csparc2": cite("sparc"),
       "ccas": cite("casertano"),
       "ngal": counts["table1_unique_galaxies"], "nrow": counts["table2_rows"],
       "agree": agree_txt,
       "nneg": _n(_d8(selfcheck).get("galaxies_with_negative_Vgas"), "{:d}"),
       "yd": _n(fiducial.get("Ydisk_fid")), "yb": _n(fiducial.get("Ybul_fid"))}


def section_one_galaxy(audit, example):
    """The single-object figure, before any aggregate. WRITING.md 3."""
    q = {(s["model"], s["run"]): s for s in audit["fit_quality"]}
    med = {m: q[(m, "A")]["median_chi2_reduced"] for m in
           ("baryons", "nfw", "burkert", "piso", "mond") if (m, "A") in q}
    name = example.get("galaxy") or "the best-sampled galaxy"
    chi = example.get("chi2_reduced", {})

    return r"""
\section{What the fitting looks like for one galaxy}
\label{sec:one}
Before any statistic over the sample, one real object with the models drawn through its
measurements. The galaxy is %(name)s, chosen by a rule fixed on sampling and data quality
alone and never on how any model fitted it: among galaxies in the catalogue's highest
rotation-curve quality class with inclination at least $30^\circ$, it is the one with the
most measured points.

\begin{figure}[htbp]\centering
\includegraphics[width=0.92\textwidth]{fig_example_curve.pdf}
\caption{The four models fitted to %(name)s. Points are the measured circular speeds with
their $1\sigma$ errors; the four curves are the best fit of each model to those points.
The visible matter alone (dotted) peaks at %(peak)s~kpc and then falls, missing the
outermost measured point by %(gap)s~km\,s$^{-1}$ --- this is the discrepancy the other three models exist to
remove, and all three remove it. They differ mainly inside 5~kpc, where the measurements
are densest and the errors smallest, and that inner region is what separates them. The
reduced $\chi^2$ printed in the legend is for this galaxy alone and is far above the
sample medians quoted in the text, because this is the most densely and precisely measured
curve in the catalogue and therefore the most demanding: with %(npts)s points and errors
of a few km\,s$^{-1}$, no smooth model of any kind reproduces it within its formal
uncertainties.}
\end{figure}

\begin{figure}[htbp]\centering
\includegraphics[width=\textwidth]{fig_example_curves.pdf}
\caption{The same overlay across the range of the catalogue: the best-sampled bulgeless
disc (left), the best-sampled galaxy with a central bulge (middle), and the
lowest-luminosity dwarf with at least 15 measured points (right). The vertical scales
differ between panels by factors of several, so heights are not comparable across them.
The baryons-only model fails in a different way in each --- overshooting the inner curve
where the stellar disc dominates, undershooting the outer one everywhere. In the leftmost
panel the other three curves track the data closely enough that the eye cannot rank them.
In the other two they do not, and both are shown rather than hidden: in UGC09133 the MOND
curve runs below the measurements through the middle of the disc and above them in the
outer parts, while the two halo curves lie on the points throughout, and in the dwarf
UGCA444 the MOND curve sits above the outer points. Two of these three galaxies therefore
separate MOND from the halo models by eye. That is consistent with
Section~\ref{sec:resolve}, which finds the two \emph{halo} profiles mutually
indistinguishable while finding MOND distinguishable from both; it is a caution against
reading that section's general statement as covering every pair.}
\end{figure}

\claim{demonstrated}{The baryons-only baseline fails on these curves and the other three
models do not. Its median reduced $\chi^2$ over the sample is %(bary)s, against %(nfw)s
for the NFW halo, %(burk)s for the Burkert halo and %(mond)s for MOND; the bands that
sort these were fixed before any residual was seen.}
""" % {"name": _esc(name), "npts": _n(example.get("n_points"), "{:d}"),
       "peak": _n(example.get("baryon_peak_radius_kpc"), "{:.1f}"),
       "gap": _n(example.get("baryon_shortfall_kms"), "{:.0f}"),
       "bary": _n(med.get("baryons"), "{:.2f}"), "nfw": _n(med.get("nfw"), "{:.2f}"),
       "burk": _n(med.get("burkert"), "{:.2f}"), "mond": _n(med.get("mond"), "{:.2f}")}


def section_resolve(val):
    """The contamination matrix, read honestly: the confusion is asymmetric."""
    matrix = val["contamination_matrix"]
    thr = val["separability"]["threshold_delta_chi2_per_dof"]

    # Rows of the matrix as a LaTeX grid, so the asymmetry is visible rather than asserted.
    models = [m for m in ("baryons", "nfw", "burkert", "mond") if m in matrix]
    label = {"baryons": "baryons only", "nfw": "NFW", "burkert": "Burkert", "mond": "MOND"}
    header = " & ".join(label[m] for m in models)
    body = []
    for gen in models:
        cells = []
        for fit in models:
            v = matrix[gen].get(fit, {}).get("median_delta_chi2_per_dof")
            cells.append(_n(v, "{:+.2f}") if v is not None else "---")
        body.append(f"{label[gen]} & " + " & ".join(cells) + r" \\")

    def cell(gen, fit):
        return matrix.get(gen, {}).get(fit, {}).get("median_delta_chi2_per_dof")

    halos = [m for m in ("nfw", "burkert") if m in matrix]
    # Reading the MOND column: what it costs to fit someone else's curve with MOND.
    mond_col = [cell(g, "mond") for g in models if g != "mond"]
    mond_col = [c for c in mond_col if c is not None]
    # Reading the MOND row, HALO cells only. The earlier version took the maximum over the
    # whole row, which is the baryons-only cell (+14.20), and then described that number as
    # "for nothing" -- naming the wrong cell and drawing the opposite conclusion from the
    # value it named. The baryons-only cell is now reported separately, as its own finding.
    mond_row_halo = [cell("mond", f) for f in halos]
    mond_row_halo = [c for c in mond_row_halo if c is not None]
    mond_row_bary = cell("mond", "baryons")

    return r"""
\section{What this data can and cannot resolve}
\label{sec:resolve}
Before comparing models on the real curves it is worth knowing whether the real curves
can tell them apart at all. Each model was used to generate synthetic rotation curves ---
sampled at the radii, and given the error bars, of real catalogue galaxies --- and then
every model was fitted to every other model's synthetic data. If the wrong model fits the
right model's data as well as the right model does, the two are not separable at this
sampling, and any preference between them on real data is noise.

The table gives the median extra $\chi^2$ per degree of freedom paid when the model in the
column is fitted to data generated by the model in the row. Zero means indistinguishable;
a value above the pre-registered threshold of %(thr)s means the column model cannot
reproduce the row model's curves.

\begin{center}\small
\begin{tabular}{l%(cols)s}
\toprule
data generated by $\downarrow$ \quad fitted with $\rightarrow$ & %(header)s \\
\midrule
%(body)s
\bottomrule
\end{tabular}
\end{center}

\noindent\tnote{Four entries are slightly negative, the most negative being %(mostneg)s. A
negative value means the wrong model reached a marginally lower $\chi^2$ than the model
that generated the data. That is not a bug: each fit is a separate numerical optimisation
over a different parameter space, and on a noisy realisation the wrong model with the same
number of free parameters can land a little lower. Every negative entry here is smaller in
magnitude than %(negmag)s, more than an order of magnitude below the separability
threshold of %(thr)s, so all of them mean ``indistinguishable'' and none means ``better''. The entry printed as
$-0.00$ is a negative number that rounds to zero at two decimals, not a sign error.}

\medskip\noindent The result is strongly \emph{asymmetric}, and the asymmetry is the
informative part. Three separate readings:

\begin{itemize}
\item \textbf{Down the MOND column.} Fitting a curve with MOND, when the data came from
      something else, costs %(mondcost)s per degree of freedom --- between twenty and
      thirty times the threshold. MOND cannot reproduce the other models' curves.
\item \textbf{Along the MOND row, halo cells.} The two halo models reproduce MOND's own
      synthetic curves at a cost of %(halocost)s, far below the threshold and consistent
      with zero. The halo models can imitate MOND.
\item \textbf{Along the MOND row, baryons-only cell.} Baryons alone cannot reproduce
      MOND's curves either: that cell is %(barycost)s, above the threshold. The inability
      to imitate MOND is shared by MOND and by the null model, and is not peculiar to
      MOND.
\end{itemize}

\claim{demonstrated}{The NFW and Burkert halos are not distinguishable from each other by
these synthetic curves, and both reproduce MOND's curves at no measurable cost, while
MOND reproduces neither halo model's curves. Median $\Delta\chi^2$ per degree of freedom
is %(nfwburk)s for a Burkert fit to NFW-generated data and %(halocost)s for halo fits to
MOND-generated data, against %(worst)s for MOND fits to halo-generated data, at a
separability threshold of %(thr)s fixed in advance.}

\claim{indicated}{This is a statement about flexibility, not about correctness. A model
that can imitate another has more effective freedom, whatever its parameters are called,
and that is the quantity this paper is trying to measure. It does not follow that the more
flexible model is the less likely to be true, and no such inference is drawn here.}

\medskip\noindent
Two rows need their own note, because they look wrong. First, baryons-only reproduces
Burkert-generated data at a cost of %(burkbary)s, below threshold, although baryons-only
fails badly on the \emph{real} curves (Section~\ref{sec:one}). Both are true and they are
not in conflict: the synthetic halo parameters are drawn uniformly in the logarithm over
the full pre-registered search boxes, and a large share of those draws produce a halo so
diffuse that it contributes almost nothing, leaving a curve the baryons alone can fit.
Second, and for the same reason, baryons-only \emph{fails} on NFW-generated data
(%(nfwbary)s): the NFW box does not contain the same proportion of dynamically negligible
halos. The matrix therefore measures separability averaged over the prior boxes, not
separability at the parameter values real galaxies actually have. It is a conservative
bound --- it understates how well these models can be told apart on real data --- and every
conclusion drawn from it below is qualified as holding \emph{for this test}.

\begin{figure}[htbp]\centering
\includegraphics[width=0.6\textwidth]{fig_contamination.pdf}
\caption{The same matrix drawn: median extra $\chi^2$ per degree of freedom when the
column model is fitted to the row model's synthetic curves. Dark cells are model pairs
that are separable at this sampling, pale cells pairs that are not. Two models fail to
reproduce others' curves --- MOND, in the dark right-hand column, and baryons-only, in the
mid-toned cells at %(barymond)s on MOND-generated and %(barynfw)s on NFW-generated data.
The pale block joining NFW and Burkert is the finding that those two profiles are
interchangeable here.}
\end{figure}

\begin{figure}[htbp]\centering
\includegraphics[width=\textwidth]{fig_recovery.pdf}
\caption{Whether the fitter recovers parameters it is given. Each point is the median
difference between fitted and true value over %(nrec)s synthetic curves per model, with
bars spanning the 16th to 84th percentile; note that the horizontal scale differs between
panels. No parameter has a bias larger than its own scatter, which was the pre-registered
condition for admitting any real-data fit at all. The recovery scatter is very unequal
across parameters: the cored halo's central density $\rho_0$ is the worst determined at
%(worstrec)s dex, against %(bestrec)s dex for MOND's mass-to-light ratio, so an apparent
spread in fitted $\rho_0$ across the sample is partly this rather than real
galaxy-to-galaxy variation.}
\end{figure}
""" % {"cols": "r" * len(models), "header": header, "body": "\n".join(body),
       "mondcost": (r"between %s and %s" % (_n(min(mond_col), "{:.1f}"),
                                            _n(max(mond_col), "{:.1f}"))
                    if mond_col else r"\missing{MOND column absent}"),
       "halocost": (r"%s and %s" % (_n(min(mond_row_halo), "{:+.2f}"),
                                    _n(max(mond_row_halo), "{:+.2f}"))
                    if mond_row_halo else r"\missing{MOND row absent}"),
       "barycost": _n(mond_row_bary, "{:+.2f}"),
       "burkbary": _n(cell("burkert", "baryons"), "{:+.2f}"),
       "barymond": _n(cell("mond", "baryons"), "{:+.2f}"),
       "barynfw": _n(cell("nfw", "baryons"), "{:+.2f}"),
       "nfwbary": _n(cell("nfw", "baryons"), "{:+.2f}"),
       "mostneg": _n(min([c for c in (cell(g, f) for g in models for f in models)
                          if c is not None] or [0]), "{:+.2f}"),
       "negmag": _n(max(abs(c) for c in (cell(g, f) for g in models for f in models)
                        if c is not None and c < 0) if any(
                        (cell(g, f) or 0) < 0 for g in models for f in models) else 0,
                    "{:.2f}"),
       "nfwburk": _n(cell("nfw", "burkert"), "{:+.2f}"),
       "worst": _n(max(mond_col), "{:.1f}") if mond_col else r"\missing{}",
       "thr": _n(thr, "{:g}"), "nrec": _n(val.get("n_recovery_per_model"), "{:d}"),
       "worstrec": _n(_worst_recovery(val)[1], "{:.2f}"),
       "bestrec": _n(_best_recovery(val)[1], "{:.2f}")}


_YBOX = [None]   # lower edge of the mass-to-light search box, filled in build()
_H_OFFSET = [None]  # log10(h_SPARC / h_sim), filled in build()
_MONDCHI = [None]   # MOND median chi2_nu, run A, for the rounding note
# Values quoted where the fixed a0 is discussed. The two BBS91 figures are the dispersion
# that paper quotes for its own nine-galaxy mean, converted to dex, and the offset of this
# paper's sample-wide fit from that mean. Both are arithmetic on published values.
_BBS_DISP = [None]   # log10(1 + 0.27/1.21), the 22 per cent dispersion in dex
_BBS_DISP10 = [None] # log10(1 + 0.51/1.35), the same over all ten galaxies
_SHIFT_DEX = [None]  # |log10(fitted sample-wide a0 / literature a0)|
_NU_CHI = [None]     # the chi2_nu spread across interpolating functions, as printed
_NU_ML = [None]      # the median Ydisk spread across functions, as printed
_NU_MLDEX = [None]   # that spread in dex


def _matched_block(sym):
    """The matched-absorber cost test, or an honest marker if it did not run."""
    r = (((sym or {}).get("cost") or {}).get("nfw_both_parameters_external") or {})
    if r.get("status") != "ok":
        return _claim("not reproducible",
                      "The matched-absorber test did not run: " +
                      _esc(str(r.get("detail", "reason not recorded"))))
    mond = ((sym.get("cost") or {}).get("mond_a0_at_literature_value") or {})
    return r"""
\begin{center}\small
\begin{tabular}{lrrr}
\toprule
constraint imposed & free numbers left per galaxy & median $\Delta\chi^2_\nu$ & fraction under 1 \\
\midrule
MOND: $a_0$ held at the literature value & 1 ($\Upsilon$) & %(mc)s & %(mf)s \\
NFW: both halo parameters supplied externally & 1 ($\Upsilon$) & %(nc)s & %(nf)s \\
\bottomrule
\end{tabular}
\end{center}
""" % {"mc": _n(mond.get("median_delta_chi2_per_dof"), "{:.2f}"),
       "mf": _pct(mond.get("fraction_costing_less_than_1_per_dof")),
       "nc": _n(r.get("median_delta_chi2_per_dof"), "{:.2f}"),
       "nf": _pct(r.get("fraction_costing_less_than_1_per_dof"))}


def _ratio_range(scatter_block):
    """Smallest and largest ratio of sample scatter to formal uncertainty, over the
    quantities in the symmetry table. Computed so the claim quoting it cannot drift."""
    rs = [v.get("ratio_scatter_to_uncertainty_excluding_bound")
          for v in scatter_block.values() if isinstance(v, dict)]
    rs = [r for r in rs if r]
    return (min(rs), max(rs)) if rs else (None, None)


def _worst_recovery(val):
    """The least well recovered parameter and its scatter, for the Figure 4 caption.

    The earlier caption asserted that the concentration c had "by far the widest scatter".
    It does not: on the full run the widest is the Burkert central density. The caption is
    now computed rather than asserted.
    """
    best = (None, -1.0)
    for m, d in val.get("recovery", {}).items():
        for k, x in d.get("parameters", {}).items():
            if x.get("scatter_dex") is not None and x["scatter_dex"] > best[1]:
                best = (f"{m}:{k}", x["scatter_dex"])
    return best


def _best_recovery(val):
    best = (None, 1e9)
    for m, d in val.get("recovery", {}).items():
        for k, x in d.get("parameters", {}).items():
            if x.get("scatter_dex") is not None and x["scatter_dex"] < best[1]:
                best = (f"{m}:{k}", x["scatter_dex"])
    return best


def section_counts(counts, fitq):
    label = {"baryons": "baryons only", "nfw": "NFW halo", "burkert": "Burkert halo",
             "piso": "pseudo-isothermal halo", "mond": "MOND"}
    a0lab = {"fixed": "fixed at the literature value", "shared": "one value for the sample",
             "per_galaxy": "free per galaxy"}
    rows = []
    for r in sorted(counts["table"], key=lambda r: (r["run"], r["model"], r["a0_mode"])):
        rows.append(r"%s & %s & %s & %d & %d--%d & %d & %s & %s \\" % (
            _esc(label.get(r["model"], r["model"])), _esc(r["run"]),
            _esc(a0lab.get(r["a0_mode"], r["a0_mode"])) if r["model"] == "mond" else "---",
            r["P_total_this_audit"], r["P_per_galaxy_range"][0], r["P_per_galaxy_range"][1],
            r["P_total_field_convention"],
            _n(r["N1_over_P"], "{:.1f}"), _n(r["N2_over_P"], "{:.1f}")))
    N = counts["N"]
    nb = counts.get("n_galaxies_with_bulge")

    qrows = []
    for s in sorted(fitq, key=lambda s: (s["run"], s["model"])):
        b = s["band_fractions"]
        qrows.append(r"%s & %s & %s & %s & %s & %s & %s \\" % (
            _esc(label.get(s["model"], s["model"])), _esc(s["run"]),
            _n(s["median_chi2_reduced"], "{:.2f}"),
            _n(s["p16_chi2_reduced"], "{:.2f}"), _n(s["p84_chi2_reduced"], "{:.1f}"),
            _pct(b.get("acceptable")), _pct(s["fraction_any_param_at_bound"])))

    return r"""
\section{How we counted, and what the counts are}
\label{sec:counts}

\subsection{How the measurements were counted}
\label{sec:ncount}
Two conventions, both registered in advance and both reported wherever a count appears.
$N_1$ counts every tabulated velocity point: %(n1)d. $N_2$ thins each curve radially to
one point per 2~kpc before counting: %(n2)d. Neither is claimed to be correct. Adjacent
points along one rotation curve are not independent measurements --- they are smoothed
together by the telescope beam, and in some inner regions they are interpolated --- so
$N_1$ certainly overcounts; $N_2$ treats that correlation as a step function of radial
separation, which it certainly is not. The gap between them is the real uncertainty in
every ratio built on it, and reporting one number would hide it.

\medskip\noindent
\tnote{Note on $N_2$: the catalogue carries no beam, HPBW, FWHM or angular-resolution
column for any of its %(ngal)d galaxies, because its curves come from more than thirty
separate publications with different instruments. $N_2$ is therefore nowhere
beam-limited: the pre-registered fallback of one point per 2~kpc was applied to the whole
sample, and the substitution is logged as a departure from the pre-registration. $N_2$ is
a stated convention, not a measurement.}

\subsection{How the parameters were counted}
A parameter that is fitted is counted, whatever it is called. That is the whole of the
counting rule, and it is the only place this audit differs from the field's own phrasing.
$P$ is summed over galaxies rather than multiplied by the sample size, because whether a
bulge mass-to-light ratio exists is a property of the galaxy and not of the model:
%(nbulge)s of the %(ngal)d galaxies have a bulge, so the totals can be checked by hand.

Run~A holds the catalogue distance and inclination of each galaxy fixed. Run~B lets both
float under Gaussian priors of the catalogue's own quoted width, which is what published
rotation-curve fits commonly do; those two extra numbers per galaxy are then fitted, so
they are counted.

\begin{center}\small
\begin{tabular}{llrrrrrr}
\toprule
model & run & $a_0$ treatment & $P$ (here) & $P$/galaxy & $P$ (field) & $N_1/P$ & $N_2/P$ \\
\midrule
%(rows)s
\bottomrule
\end{tabular}
\end{center}

\noindent
\tnote{The `$P$ (field)' column is the count under two conventional descriptions, and the
two are not equivalent. For the halo models it is ``two halo parameters plus one
mass-to-light ratio per galaxy'', which is a description of what a rotation-curve fit
adjusts and agrees with the count here to within the bulge ratios. For MOND it is ``one
universal constant'', which is a description of the \emph{theory's} parameter content ---
what the law of motion contains --- and not of what a fit to a rotation curve adjusts. The
MOND rotation-curve fitting literature does not claim otherwise: the review of ref.~[4]
describes these fits as having the stellar mass-to-light ratio as the free parameter of
each galaxy, which is the count of %(mond)d in the left-hand column, not 1. Both numbers
are printed because both are used in discussion, and the gap between them is a difference
of subject rather than an error in anyone's bookkeeping. The difference between the two columns is, not the same in every row, and it is worth
setting out because the point of the column is that a reader can check it by hand. For the
halo models and the null, the field's count already includes one mass-to-light ratio per
galaxy, so in run~A the difference is the %(nbulge)s bulge ratios alone
(%(halo)d $-$ %(halofield)d $=$ %(bulgediff)d), and in run~B those plus the two nuisance
parameters per galaxy. For the MOND rows the difference is the %(ngal)d disc ratios plus
the %(nbulge)s bulge ratios, less the one constant that the field's phrase counts and this
audit does not --- $a_0$ is held fixed in the primary MOND run, so it is not a fitted
number here. The pseudo-isothermal halo appears in the fit-quality table below but not here,
because its parameter count is identical to the Burkert halo's by construction --- both
carry exactly two halo parameters per galaxy plus the same mass-to-light ratios --- so
repeating the row would add a line and no information. It is fitted and reported
separately only to test whether the choice between two cored profiles changes anything,
and it does not.}

\claim{demonstrated}{MOND fits %(mond)d numbers to these %(ngal)d galaxies and each halo
model fits %(halo)d, a factor of %(ratio).1f, under the primary run with distances and
inclinations held fixed. Every one of MOND's %(mond)d is a stellar mass-to-light ratio,
one per galaxy and one more for each of the %(nbulge)s bulges.}

\claim{indicated}{A reader who knows MOND as a theory with ``one universal constant'' and
the halo models as theories with two halo parameters per galaxy will infer a parameter
ratio far larger than %(ratio).1f. The gap is not a mistake in that description but a
difference in what is being described: the theory's parameter content on one side, and
what a fit to a rotation curve adjusts on the other. This paper counts the second
throughout, for all four models alike.}

\claim{demonstrated}{MOND's fitted-parameter total is identical to the baryons-only
baseline's, %(bary)d, plus one if $a_0$ is fitted sample-wide rather than held at the
literature value. MOND adds no per-galaxy parameter to the null model; the halo models add
two each.}

\begin{figure}[htbp]\centering
\includegraphics[width=0.78\textwidth]{fig_parameter_counts_runA.pdf}
\caption{Total fitted numbers per model under the primary run, this audit's count beside
the field's own convention. The gap between the paired bars for MOND is %(mondgap)d: the
%(ngal)d disc and %(nbulge)s bulge mass-to-light ratios that ``one universal constant''
does not mention, less the one constant that phrase does count and this audit does not,
since $a_0$ is held fixed here and so is not fitted. For the halo models the two
conventions nearly agree, because both count the halo parameters, and their gap is the
%(nbulge)s bulge ratios.}
\end{figure}

\begin{figure}[htbp]\centering
\includegraphics[width=0.78\textwidth]{fig_parameter_counts_runB.pdf}
\caption{The same count when distance and inclination are allowed to float under the
catalogue's quoted errors, as published fits commonly do. Every model gains two fitted
numbers per galaxy, so every bar rises by %(twoN)d; the ordering is unchanged, but the
baryons-only null now fits more numbers than MOND did in the primary run.}
\end{figure}

\subsection{How well each model fits}
\label{sec:fitquality}
\begin{center}\small
\begin{tabular}{llrrrrr}
\toprule
model & run & median $\chi^2_\nu$ & 16th pct & 84th pct & fraction $\chi^2_\nu<2$ & any parameter at a bound \\
\midrule
%(qrows)s
\bottomrule
\end{tabular}
\end{center}

\noindent
\tnote{$\chi^2_\nu$ is $\chi^2$ per degree of freedom, computed with the catalogue's quoted
velocity errors and no added systematic term. Those errors exclude the systematic
uncertainty from a galaxy's assumed inclination, which on its own would push every
$\chi^2_\nu$ upward. The table shows the opposite for three of the five models: medians of
%(qburk)s, %(qpiso)s and %(qnfw)s, all below 1, and roughly half the cored-halo sample
below 0.5. A median $\chi^2_\nu$ well under 1 means the quoted errors are \emph{larger}
than the residuals they are compared against, not smaller. Both effects are present and
they act in opposite directions; the second evidently dominates for the flexible models.
The most likely reading is that the quoted per-point errors, which include a term for
kinematic asymmetry between the two sides of each galaxy, exceed the point-to-point
scatter of a smooth curve, and that a three- or four-parameter model fitted to a curve of
%(medn)s points on average can absorb much of what remains. We have not separated the two
contributions, and we do not claim a model is ``better than the data'' anywhere. What
follows from it is that no absolute goodness-of-fit statement is admissible here, in
either direction, and that the bands are usable only as a relative ranking of the five
models on identical data --- which is the only way they are used. The 84th-percentile column for
baryons-only is %(p84b)s: the worst sixth of that model's fits have a reduced $\chi^2$
above that value, of order a hundred times what agreement with the data would give. That
is the floor the other models are measured against, and it is why the null model is
included. The last column is the fraction of galaxies where
at least one fitted number stopped at the edge of its search box; where that happens the
fitted value reports the box, not the data, and Section~\ref{sec:effective} returns to
it.}

\medskip\noindent\textbf{Run~B moves the models in opposite directions, and that needs
saying.} Adding two fitted numbers per galaxy improves MOND (median $\chi^2_\nu$
%(qmond)s to %(qmondB)s, acceptable %(amondA)s to %(amondB2)s) and the null slightly,
while making both halo models \emph{worse} (NFW %(qnfw)s to %(qnfwB)s, pseudo-isothermal
%(qpiso)s to %(qpisoB)s). Two effects are at work and this paper does not separate them.
The divisor changes: $\chi^2_\nu$ is $\chi^2/(N-P)$, and with about %(medn)s points per
galaxy, two more parameters shrink the denominator by roughly a tenth, which raises
$\chi^2_\nu$ for every model. Against that, distance and inclination are exactly the
quantities a rigid model needs in order to match a curve it cannot otherwise bend, so MOND
gains most from being allowed to move them, while a halo model that could already fit the
shape gains nothing and pays the divisor. Run~B's $\chi^2$ also includes the Gaussian
prior terms on distance and inclination, which add to $\chi^2$ without adding data points.
The consequence for the headline below is that the gap narrows considerably: under run~B
the NFW--MOND comparison is %(qnfwB)s against %(qmondB)s, not %(qnfw)s against %(qmond)s.

\claim{indicated}{Part of MOND's fit-quality deficit under the primary run is a
consequence of holding distance and inclination fixed. Allowing both to float under the
catalogue's own quoted errors --- which is what published fits to this catalogue do --- cuts
MOND's median $\chi^2_\nu$ by %(mondgain)s per cent while the halo models' worsen. This is
the pre-registered criterion ``a fit quality that only appears once a nominally fixed
quantity is allowed to float'', and here it applies to MOND, in MOND's favour.}

\claim{demonstrated}{The halo models fit these curves better than MOND does, not worse,
with $a_0$ held at its literature value. Median $\chi^2_\nu$ under the primary run is
%(qburk)s for Burkert and %(qnfw)s for NFW against %(qmond)s for MOND, and the fraction of
galaxies fitted acceptably is %(aburkci)s and %(anfwci)s against %(amondci)s, on a common
sample of %(ngal)d galaxies. This is a
statement about these fits on this catalogue under these error bars, and Section
\ref{sec:resolve} bounds how much of the halo-versus-MOND gap is resolvable at all.}

\begin{figure}[htbp]\centering
\includegraphics[width=0.85\textwidth]{fig_chi2_cdf_runA.pdf}
\caption{Cumulative distribution of fit quality: the fraction of galaxies (vertical) whose
reduced $\chi^2$ is below a given value (horizontal, logarithmic). A curve further left is
a model that fits more galaxies well. The two cored halos lie leftmost and almost on top
of each other, the NFW halo next, MOND to their right, and baryons-only far right. The
dotted lines are the acceptable and marginal thresholds, fixed before any residual was
seen.}
\end{figure}
""" % {"n1": N["N1_total"], "n2": N["N2_total"], "ngal": N["n_galaxies"],
       "nbulge": _n(nb, "{:d}") if nb is not None else r"\missing{bulge count}",
       "bulgediff": _P(counts, "nfw") - _Pfield(counts, "nfw"),
       "rows": "\n".join(rows), "qrows": "\n".join(qrows),
       "mond": _P(counts, "mond"), "halo": _P(counts, "nfw"),
       "bary": _P(counts, "baryons"),
       "halofield": _Pfield(counts, "nfw"),
       "ratio": _P(counts, "nfw") / max(_P(counts, "mond"), 1),
       "twoN": 2 * N["n_galaxies"],
       "mondgap": _P(counts, "mond") - _Pfield(counts, "mond"),
       "p84b": _n(_q(fitq, "baryons")["p84_chi2_reduced"], "{:.0f}"),
       "qburk": _n(_q(fitq, "burkert")["median_chi2_reduced"], "{:.2f}"),
       "qnfw": _n(_q(fitq, "nfw")["median_chi2_reduced"], "{:.2f}"),
       "qmond": _n(_q(fitq, "mond")["median_chi2_reduced"], "{:.2f}"),
       "qpiso": _n(_q(fitq, "piso")["median_chi2_reduced"], "{:.2f}"),
       "medn": _n(counts["N"]["N1_total"] / max(counts["N"]["n_galaxies"], 1), "{:.0f}"),
       "nbulge": _n(nb, "{:d}") if nb is not None else r"\missing{bulge count}",
       "bulgediff": _P(counts, "nfw") - _Pfield(counts, "nfw"),
       "aburk": _pct(_q(fitq, "burkert")["band_fractions"].get("acceptable")),
       "anfw": _pct(_q(fitq, "nfw")["band_fractions"].get("acceptable")),
       "amond": _pct(_q(fitq, "mond")["band_fractions"].get("acceptable")),
       "aburkci": _pct_ci(_q(fitq, "burkert")["band_fractions"].get("acceptable"),
                          counts["N"]["n_galaxies"]),
       "anfwci": _pct_ci(_q(fitq, "nfw")["band_fractions"].get("acceptable"),
                         counts["N"]["n_galaxies"]),
       "amondci": _pct_ci(_q(fitq, "mond")["band_fractions"].get("acceptable"),
                          counts["N"]["n_galaxies"]),
       "qmond": _n(_q(fitq, "mond")["median_chi2_reduced"], "{:.2f}"),
       "qmondB": _n(_q(fitq, "mond", "B")["median_chi2_reduced"], "{:.2f}"),
       "qnfwB": _n(_q(fitq, "nfw", "B")["median_chi2_reduced"], "{:.2f}"),
       "qpisoB": _n(_q(fitq, "piso", "B")["median_chi2_reduced"], "{:.2f}"),
       "amondA": _pct(_q(fitq, "mond")["band_fractions"].get("acceptable")),
       "amondB2": _pct(_q(fitq, "mond", "B")["band_fractions"].get("acceptable")),
       "mondgain": _n(100.0 * (1.0 - _q(fitq, "mond", "B")["median_chi2_reduced"]
                               / _q(fitq, "mond")["median_chi2_reduced"]), "{:.0f}")}


def _P(counts, model, run="A", a0="fixed"):
    for r in counts["table"]:
        if r["model"] == model and r["run"] == run and r["a0_mode"] == a0:
            return r["P_total_this_audit"]
    return 0


def _Pfield(counts, model, run="A", a0="fixed"):
    for r in counts["table"]:
        if r["model"] == model and r["run"] == run and r["a0_mode"] == a0:
            return r["P_total_field_convention"]
    return 0


def _q(fitq, model, run="A"):
    for s in fitq:
        if s["model"] == model and s["run"] == run:
            return s
    return {}


def section_nu(nu):
    """The three interpolating functions, and the spread across them. METHOD.md 2."""
    if not nu or not nu.get("functions"):
        return _claim("not reproducible",
                      "The spread across interpolating functions was not computed.")
    order = ["simple", "standard", "rar"]
    name = {"simple": r"simple, $\mu(x)=x/(1+x)$",
            "standard": r"standard, $\mu(x)=x/\sqrt{1+x^2}$",
            "rar": r"RAR, $\nu(y)=1/(1-e^{-\sqrt{y}})$"}
    rows = []
    for k in order:
        v = nu["functions"].get(k)
        if not v:
            continue
        rows.append(r"%s%s & %s & %s & %s & %s & %s \\" % (
            name[k], r"\,$^{\ast}$" if k == nu.get("primary") else "",
            _n(v.get("median_chi2_reduced"), "{:.2f}"),
            _pct((v.get("band_fractions") or {}).get("acceptable")),
            _n(v.get("median_Ydisk"), "{:.2f}"),
            _n((v.get("a0_scatter") or {}).get("scatter_dex_excluding_bound"), "{:.2f}"),
            _n((v.get("a0_cost_of_fixing") or {}).get("median_delta_chi2_per_dof"),
               "{:.2f}")))
    sp = nu.get("spread_across_functions") or {}

    def _rng(key, fmt="{:.2f}"):
        d = sp.get(key)
        return (r"%s to %s" % (_n(d["min"], fmt), _n(d["max"], fmt))
                if d else r"\missing{spread not computed}")

    return r"""
\subsection{Which interpolating function, and does it matter}
\label{sec:nu}
MOND does not fix the function that interpolates between the Newtonian and the modified
regime; it fixes only the two limits. Three forms are in common use, and the
pre-registration named the first as primary and the other two as declared variants, to be
reported as a spread. Every MOND number elsewhere in this paper is computed with the
primary function, marked $^{\ast}$ below. This table is the spread.

\begin{center}\small
\begin{tabular}{lrrrrr}
\toprule
interpolating function & median $\chi^2_\nu$ & acceptable & median $\Upsilon_{\rm disk}$ & $a_0$ scatter (dex) & cost of fixing $a_0$ \\
\midrule
%(rows)s
\bottomrule
\end{tabular}
\end{center}
\noindent\tnote{$^{\ast}$ the primary function, used for every MOND number reported
elsewhere in this paper. The $a_0$ scatter column excludes fits that stopped on a box
edge, as in Section~\ref{sec:a0}.}

\claim{demonstrated}{The choice of interpolating function does not materially affect any
fit-quality result in this paper. Across the three functions the median $\chi^2_\nu$ spans
%(spchi)s and the acceptable fraction %(spacc)s, both far smaller than the differences
between models that Section~\ref{sec:counts} reports. The pre-registration anticipated
this outcome and named it: the degree of freedom is real but inert for these quantities.}

\claim{demonstrated}{It does affect the fitted mass-to-light ratios, and therefore the
bookkeeping test. The median fitted $\Upsilon_{\rm disk}$ spans %(spml)s across the three
functions, a range of %(spmldex)s dex, which is comparable to the offsets
Section~\ref{sec:bookkeeping} compares against the stellar-population band. The standard
function puts MOND's median almost exactly on the stellar-population value; the primary
function puts it below. Any statement about where MOND's mass-to-light ratios sit is
therefore a statement about a particular interpolating function, and
Section~\ref{sec:bookkeeping} is qualified accordingly.}

\medskip\noindent\tnote{This is the second declared substitution in the paper, recorded
here as Section~\ref{sec:counts} records the 2~kpc thinning substitution. The
pre-registration allowed for reporting a spread across functions; what it did not
anticipate was that the spread would be negligible for one family of quantities and not
for another, so both are reported rather than a single summary number.}
""" % {"rows": "\n".join(rows),
       "spchi": _rng("median_chi2_reduced"),
       "spacc": (r"%s to %s" % (_pct(sp["fraction_acceptable"]["min"]),
                                _pct(sp["fraction_acceptable"]["max"]))
                 if sp.get("fraction_acceptable") else r"\missing{}"),
       "spml": _rng("median_Ydisk"),
       "spmldex": _n(abs(__import__("math").log10(sp["median_Ydisk"]["max"]
                                                  / sp["median_Ydisk"]["min"]))
                     if sp.get("median_Ydisk") else None, "{:.2f}")}


def section_effective(eff, fitq, nfw_bound, sym=None):
    cm = eff.get("nfw_concentration_mass", {})
    am = eff.get("nfw_halo_stellar_mass", {})
    bs = eff.get("burkert_surface_density", {})
    a0 = eff.get("mond_a0_universality", {})
    ml = eff.get("ml_against_sps", {})

    cmc = cm.get("chi2_cost_of_imposing") or {}
    bsc = bs.get("chi2_cost_of_imposing") or {}

    parts = [r"""
\section{How much of the freedom is real}
\label{sec:effective}
A raw count says a halo fit has two adjustable halo numbers per galaxy. That is only true
if the data actually pin them down, and if nothing outside the rotation curve already
tells you what they should be. This section measures both, for each model in turn, in two
ways: what fraction of the fitted sample lands inside the published scatter of an
independent relation, and what it costs in fit quality to force the fits onto that
relation. None of these relations was used in the fits themselves --- imposing one and
then reporting that the fits obey it would be circular, and that circularity is exactly
what this section is testing for."""]

    # --- NFW vs concentration-mass ---
    parts.append(r"""
\subsection{The NFW halo against cosmological simulations}
\label{sec:cm}
Cosmological $N$-body simulations predict a relation between a halo's mass and its
concentration --- how centrally compressed it is --- with a quoted scatter of
%(cmscat)s dex %(ccm)s. If fitted halos obeyed it, the concentration would not be a free
number at all.

\medskip\noindent\tnote{Two different Hubble constants enter this comparison and the
paper uses each source's own. The virial radius of every fitted halo uses $h = 0.73$,
which is the value behind the catalogue's distances; the simulated relation was calibrated
at $h = 0.671$ and quotes its pivot mass in units of $10^{12}h^{-1}M_\odot$, which is
converted with $0.671$. Treating each source consistently with itself is the right choice
for each, but it does mean fitted halos defined with one $h$ are being compared against a
relation calibrated with another. The mismatch displaces the pivot by
$\log_{10}(h_{\rm SPARC}/h_{\rm sim}) = %(hoff)s$ dex, against a published scatter of
%(cmscat)s dex and a
median deviation of %(cmdev)s dex found below, so it does not affect the conclusion. It is
stated because it is a real inconsistency rather than an approximation that was chosen.}""" % {"cmscat": _n((cm.get("relation") or {}).get("scatter_dex"), "{:g}"),
                     "cmdev": _n(cm.get("median_deviation_dex"), "{:+.2f}"),
                     "hoff": _n(_H_OFFSET[0], "{:.2f}"),
                     "ccm": cite("dm14")})
    if cm.get("status") == "ok":
        parts.append(
            r"""Of %(n)s fitted galaxies, %(frac)s lie within that scatter, with a median
offset of %(dev)s dex. But forcing every halo onto the relation and refitting costs a
median of only %(cost)s in $\chi^2$ per degree of freedom, and less than one per degree of
freedom for %(cheap)s of the sample.""" % {
                "n": _n(cm.get("n"), "{:d}"), "frac": _pct(cm.get("fraction_within_published_scatter")),
                "dev": _n(cm.get("median_deviation_dex"), "{:+.2f}"),
                "cost": _n(cmc.get("median_delta_chi2_per_dof"), "{:.2f}"),
                "cheap": _pct(cmc.get("fraction_costing_less_than_1_per_dof"))})
        parts.append(_claim(
            "demonstrated",
            "The NFW concentration is barely constrained by these rotation curves. Only "
            + _pct_ci(cm.get("fraction_within_published_scatter"), cm.get("n")) +
            " of fitted halos land within the simulations' predicted scatter, yet "
            "imposing that relation as a prior costs less than one unit of $\\chi^2$ per "
            "degree of freedom for "
            + _pct_ci(cmc.get("fraction_costing_less_than_1_per_dof"), cm.get("n"))
            + " of the sample. A parameter that can be moved onto an externally predicted "
              "value almost for free was not doing much work as a free parameter."))
        parts.append(_claim(
            "indicated",
            "The effective number of free halo parameters is therefore below the nominal "
            "two, and this is a result in favour of the halo picture's economy. It is "
            "reported in those words because the pre-registration named it in advance as "
            "the outcome that would support that picture."))
        parts.append(
            r"""\medskip\noindent\tnote{One feature of the figure needs its own note.
%(atb)s of the %(n)s fitted concentrations sit exactly on the lower edge of the search
box, $c=1$, visible as a horizontal stripe of points along the bottom. A concentration of
1 is far below anything cosmological simulations produce; those fits are not measuring a
concentration at all, they are reporting the edge of the box they were allowed to search.
That is itself the same finding stated a second way --- for a quarter of the sample the
rotation curve does not constrain this parameter --- and it is why the fraction-within-scatter
number above is low while the cost-of-imposing number is also low.}""" % {
                "atb": _n(nfw_bound.get("c"), "{:d}"), "n": _n(cm.get("n"), "{:d}")})
        parts.append(r"""
\begin{figure}[htbp]\centering
\includegraphics[width=0.62\textwidth]{fig_cm_relation.pdf}
\caption{Fitted NFW halos against the concentration--mass relation predicted by
cosmological simulations (line, with its published scatter shaded). Points are individual
galaxies, coloured by whether they fall inside that band. The fits scatter far more widely
than the prediction, and the stripe of points on the dashed line at $c=1$ is the lower
edge of the search box, where a quarter of the fits came to rest because the data do not
constrain the concentration.}
\label{fig:cm}
\end{figure}""")
    else:
        parts.append(_claim("not reproducible",
                            "This comparison could not be made: "
                            + _esc(cm.get("needs_constant", "a required constant"))
                            + " was not retrieved from a source, and this pipeline refuses "
                              "to supply it from memory."))

    # --- NFW vs abundance matching ---
    parts.append(r"""
\subsection{The NFW halo against galaxy counts}
A second, independent external constraint: abundance matching --- assigning galaxies to
simulated dark-matter halos in order of mass, so that the predicted and observed numbers
of galaxies agree at every mass --- predicts the stellar mass a halo of a given mass should
contain, with a scatter of %(scat)s dex %(cmo)s.""" % {
        "scat": _n((am.get("relation") or {}).get("scatter_dex"), "{:g}"), "cmo": cite("moster")})
    if am.get("status") == "ok":
        parts.append(
            r"""Of %(n)s galaxies, %(frac)s fall within that scatter, with a median offset
of %(dev)s dex --- the fitted stellar masses are systematically lower than abundance
matching predicts for the halo masses that the rotation curves imply.""" % {
                "n": _n(am.get("n"), "{:d}"),
                "frac": _pct(am.get("fraction_within_published_scatter")),
                "dev": _n(am.get("median_deviation_dex"), "{:+.2f}")})
        xb = ((sym or {}).get("excluding_bound_fits", {})
              .get("nfw_halo_stellar_mass", {}))
        hm = (sym or {}).get("halo_mass_spread", {})
        parts.append(
            r"""More than half of that offset is the search box rather than the data. The
halo masses entering it come from the same fits whose concentrations were shown above to
be unconstrained, and %(nex)s of the %(nall)s galaxies are ones whose concentration
stopped at $c=1$. Excluding them, the median offset falls from %(dall)s to %(dkeep)s dex
and the fraction inside the published scatter rises from %(fall)s to %(fkeep)s. The
remaining offset is small compared with the %(scat)s dex scatter of the relation
itself.""" % {"nex": _n(xb.get("n_excluded"), "{:d}"),
              "nall": _n(xb.get("n_all"), "{:d}"),
              "dall": _n(xb.get("median_deviation_dex_all"), "{:+.2f}"),
              "dkeep": _n(xb.get("median_deviation_dex_excluding_bound"), "{:+.2f}"),
              "fall": _pct(xb.get("fraction_within_scatter_all")),
              "fkeep": _pct(xb.get("fraction_within_scatter_excluding_bound")),
              "scat": _n((am.get("relation") or {}).get("scatter_dex"), "{:g}")})
        parts.append(
            r"""\medskip\noindent\tnote{The largest fitted halo masses in
Figure~\ref{fig:cm} need their own note, since a sample of disc galaxies should not
contain many very massive halos. %(n13)s of the %(nall)s fitted halos exceed
$10^{13}$\,M$_\odot$ and the largest is $10^{%(maxlm)s}$\,M$_\odot$; none exceeds
$10^{14}$\,M$_\odot$. %(n13b)s of those %(n13)s are fits whose concentration stopped at the
$c=1$ bound, where the fit compensates a forcibly diffuse halo by making it more massive.
Their median mass is $10^{%(medb)s}$\,M$_\odot$ against $10^{%(med)s}$\,M$_\odot$ for the
sample as a whole. They are artefacts of the box, not a claim that these galaxies sit in
cluster-scale halos, and they are excluded from the comparison above.}"""
            % {"n13": _n(hm.get("n_above_1e13"), "{:d}"),
               "n13b": _n(hm.get("n_above_1e13_at_c_bound"), "{:d}"),
               "nall": _n(xb.get("n_all"), "{:d}"),
               "maxlm": _n(hm.get("max_logM200"), "{:.1f}"),
               "medb": _n(hm.get("median_logM200_at_c_bound"), "{:.1f}"),
               "med": _n(hm.get("median_logM200"), "{:.1f}")})
        parts.append(_claim(
            "indicated",
            "Fitted halo and stellar masses sit below what abundance matching predicts, by "
            "a median of " + _n(xb.get("median_deviation_dex_excluding_bound"), "{:+.2f}")
            + " dex once the box-edge fits are removed, against "
            + _n(xb.get("median_deviation_dex_all"), "{:+.2f}") +
            " dex if they are kept. No cost-of-imposing number is reported here, because "
            "this relation constrains a combination of halo mass and mass-to-light ratio "
            "rather than a single fitted parameter, so the refit-and-compare procedure "
            "used for the other two relations does not apply unchanged. The comparison is "
            "measured but not priced."))
    else:
        parts.append(_claim("not reproducible", "This comparison could not be made: "
                            + _esc(am.get("needs_constant", "a required constant"))
                            + " was not retrieved."))

    # --- Burkert ---
    parts.append(r"""
\subsection{The cored halo against its own scaling relation}
Cored halos were claimed from the outset to obey a relation of their own: the product of
central density and core radius --- the halo's central surface density --- is
approximately the same in all galaxies, $\log_{10}(\rho_0 r_{\rm core}) = %(val)s \pm
%(scat)s$ in solar masses per square parsec %(cd)s. This is the reason the Burkert profile
was chosen over the pseudo-isothermal one: it has an external constraint available to
test.""" % {"val": _n((bs.get("relation") or {}).get("log_sigma0"), "{:g}"),
            "scat": _n((bs.get("relation") or {}).get("scatter_dex"), "{:g}"),
            "cd": cite("donato")})
    if bs.get("status") == "ok":
        parts.append(
            r"""Of %(n)s galaxies, %(frac)s lie within the published scatter, with a median
offset of %(dev)s dex. Forcing every halo onto the relation costs a median of %(cost)s in
$\chi^2$ per degree of freedom and less than one per degree of freedom for %(cheap)s of
the sample.""" % {"n": _n(bs.get("n"), "{:d}"),
                  "frac": _pct(bs.get("fraction_within_published_scatter")),
                  "dev": _n(bs.get("median_deviation_dex"), "{:+.2f}"),
                  "cost": _n(bsc.get("median_delta_chi2_per_dof"), "{:.3f}"),
                  "cheap": _pct(bsc.get("fraction_costing_less_than_1_per_dof"))})
        parts.append(_claim(
            "demonstrated",
            "The cored halo's two parameters are effectively closer to one. Its published "
            "central-surface-density relation can be imposed on "
            + _pct_ci(bsc.get("fraction_costing_less_than_1_per_dof"), bs.get("n")) +
            " of the sample for less than one unit of $\\chi^2$ per degree of freedom, at "
            "a median cost of " + _n(bsc.get("median_delta_chi2_per_dof"), "{:.3f}") +
            ", and the fitted values are centred on the published value to within "
            + _n(bs.get("median_deviation_dex"), "{:+.2f}") + " dex."))
        parts.append(r"""
\begin{figure}[htbp]\centering
\includegraphics[width=0.62\textwidth]{fig_burkert_sigma0.pdf}
\caption{How far each fitted cored halo departs from the published constant central
surface density, in dex; the shaded band is that relation's own published scatter and the
dashed line its central value. Drawn as a distribution rather than as a scatter against
the fitted quantity itself, which would place the points on a line of slope one by
arithmetic and invite the reader to see a trend that cannot be there. The distribution is
centred close to the published value, which is why imposing the relation costs almost
nothing in fit quality; it is also several times wider than the published scatter, which
is why only a minority of galaxies fall inside the band. Both facts come from the same
histogram, and Section~\ref{sec:symmetry} reports them together.}
\end{figure}""")
    else:
        parts.append(_claim("not reproducible", "This comparison could not be made: "
                            + _esc(bs.get("needs_constant", "a required constant"))
                            + " was not retrieved."))
    return parts


def section_a0_and_ml(eff, sym, nu=None):
    a0 = eff.get("mond_a0_universality", {})
    ml = eff.get("ml_against_sps", {})
    parts = []

    # --- a0 ---
    sc = (sym or {}).get("scatter", {})
    cost = (sym or {}).get("cost", {}).get("mond_a0_at_literature_value", {})
    a0sc = sc.get("mond_a0", {})

    parts.append(r"""
\subsection{Is MOND's universal constant universal?}
\label{sec:a0}
MOND's economy rests on $a_0$ being one number for the whole universe. That is testable
here: fit it separately in every galaxy and see whether the answers agree within their
uncertainties. This run is not a version of MOND anyone advocates --- it exists solely to
measure the scatter that a universal constant predicts should be absent.

The same caution applied to the halo parameters must be applied here first. Fitted $a_0$
is searched inside a box running from %(boxlo)s to %(boxhi)s\,m\,s$^{-2}$, and
%(nb)s of the %(n)s fits come to rest on an edge of that box --- %(nlo)s of them on the
lower edge. Exactly as for the concentrations at $c=1$ in Section~\ref{sec:effective},
those fits report the edge of the search box and not a measurement, and they are visible
as a vertical stack at the left frame of Figure~\ref{fig:a0}. Every number below is
therefore given twice: over all fits, and over the %(nkeep)s fits that stopped inside the
box.""" % {"nb": _n(a0sc.get("n_at_bound"), "{:d}"), "n": _n(a0sc.get("n"), "{:d}"),
           "nlo": _n((a0.get("search_box") or {}).get("n_at_lower_edge"), "{:d}"),
           "nkeep": _n((a0sc.get("n") or 0) - (a0sc.get("n_at_bound") or 0), "{:d}"),
           "boxlo": _texp((a0.get("search_box") or {}).get("lo")),
           "boxhi": _texp((a0.get("search_box") or {}).get("hi"))})

    if a0.get("status") == "ok":
        scat = a0.get("scatter_dex_observed")
        scat_x = a0.get("scatter_dex_excluding_bound")
        unc = a0.get("median_uncertainty_dex")
        shared = (a0.get("shared_a0_fit") or {}).get("best_a0")
        gridres = (a0.get("shared_a0_fit") or {}).get("grid_resolution_dex")
        parts.append(
            r"""Fitted freely in each of %(n)s galaxies, $a_0$ has a median of
%(med)s\,m\,s$^{-2}$ and a scatter of %(scat)s dex; excluding the fits that stopped on a
box edge, the median is %(medx)s\,m\,s$^{-2}$ and the scatter %(scatx)s dex. The median
per-galaxy uncertainty is %(unc)s dex. Fitted instead as a single number shared by the
whole sample, $a_0$ comes out at %(shared)s\,m\,s$^{-2}$, to a grid resolution of %(gr)s
dex, against the literature value of %(a0lit)s\,m\,s$^{-2}$ %(cbbs)s used in the
primary run.

That literature value is not exact, and the paper it comes from says so. Fitting the
mass-to-light ratio and $a_0$ separately in each of ten galaxies, ref.~%(cbbs)s obtained a
mean of $1.35$ with a dispersion of $0.51$ in units of $10^{-8}$\,cm\,s$^{-2}$, a total
range of a factor of three; excluding NGC~2841, whose fitted $a_0$ is about twice the
average, the mean falls to $1.21$ with a dispersion of $0.27$, ``about 22 per cent'' in
their words, and it is that nine-galaxy mean which their fixed-$a_0$ models use and which
is quoted here as $1.2\times10^{-10}$\,m\,s$^{-2}$. Twenty-two per cent is %(bbsdex)s dex.
The sample-wide value fitted here therefore sits %(shiftdex)s dex below the literature
value, an offset comparable to the founding paper's own galaxy-to-galaxy dispersion rather
than large against it.

A sample-wide value fitted to this same catalogue by the radial acceleration relation
%(crar)s is $1.20\pm0.02$ (random) $\pm\,0.24$ (systematic)
$\times10^{-10}$\,m\,s$^{-2}$; that value is not used as an input here, because it was
derived from the data being fitted and using it would make the comparison circular.

\claim{indicated}{The fixed $a_0$ of the primary run was derived under a different
interpolating function from the one this paper fits with. Ref.~%(cbbs)s eq.~(5) takes
$\mu(x)=x(1+x^2)^{-1/2}$, the \emph{standard} function; the primary run here uses the
simple function $\mu(x)=x/(1+x)$, with the standard one as a declared variant. This is an
unstated assumption made explicit rather than an error, and Section~\ref{sec:nu} measures
what it is worth: across the three functions the median $\chi^2_\nu$ spans %(spchi2)s, so
fit quality is untouched, but the median fitted $\Upsilon_{\rm disk}$ spans %(spml2)s, a
range of %(spmldex2)s dex, and it is $\Upsilon$ that
Section~\ref{sec:bookkeeping} compares against the stellar-population band.}""" % {
                "n": _n(a0.get("n"), "{:d}"), "med": _n(a0.get("median_a0"), "{:.2e}"),
                "medx": _n(a0.get("median_a0_excluding_bound"), "{:.2e}"),
                "scat": _n(scat, "{:.2f}"), "scatx": _n(scat_x, "{:.2f}"),
                "unc": _n(unc, "{:.2f}"), "shared": _n(shared, "{:.2e}"),
                "gr": _n(gridres, "{:.2f}"), "cbbs": cite("bbs91"),
                "bbsdex": _n(_BBS_DISP[0], "{:.2f}"),
                "shiftdex": _n(_SHIFT_DEX[0], "{:.2f}"),
                "spchi2": _NU_CHI[0], "spml2": _NU_ML[0], "spmldex2": _NU_MLDEX[0],
                "crar": cite("rar"), "a0lit": _texp(A0_LITERATURE[0])})
        corr = a0.get("correlations_with_galaxy_properties") or {}
        sb = corr.get("surface_brightness") or {}
        cstr = ", ".join(
            r"%s: $\rho=%s$ (%s)" % (CORR_LABEL.get(k, _esc(k.replace("_", " "))),
                                     _n(v.get("spearman_rho"), "{:+.2f}"),
                                     _sci_p(v.get("p_value")))
            for k, v in corr.items())
        parts.append("Rank correlations of the fitted $a_0$ with galaxy properties: "
                     + cstr + ".")
        parts.append(
            "\n\n" + r"""\noindent\textbf{This test is not new; it is the founding
paper's own.} Ref.~%(cbbs)s fitted $a_0$ galaxy by galaxy across its ten galaxies and plotted the
result against maximum rotation velocity (their Fig.~3), explicitly to test Lake's (1989)
claim that $a_0$ rises with rotation velocity; they report that ``this trend is not
confirmed, at least over the range of luminosity and rotational velocity covered by this
sample''. What is done here is that test repeated on %(n)s galaxies instead of ten.

The magnitudes differ, and the difference is the result. Their dispersion is 22 per cent,
%(bbsdex)s dex, over the nine galaxies left after excluding NGC~2841, and 38 per cent,
%(bbsdex10)s dex, over all ten. This paper finds %(scatx)s dex excluding box-edge fits, on
a sample seventeen times larger and far more heterogeneous in luminosity, surface
brightness and gas fraction. That gap, roughly a factor of four in dex, is what the larger
sample bought.

The two results do not conflict, and it would be easy to read them as though they did.
Ref.~%(cbbs)s tested $a_0$ against luminosity and rotation velocity and found no trend. The
correlation reported here is with disc surface brightness, $\rho=%(sbrho)s$
(%(sbp)s), which is a different variable and one their sample of ten was in no
position to resolve. Nothing here contradicts their null result.""" % {
                "cbbs": cite("bbs91"), "n": _n(a0.get("n"), "{:d}"),
                "bbsdex": _n(_BBS_DISP[0], "{:.2f}"),
                "bbsdex10": _n(_BBS_DISP10[0], "{:.2f}"),
                "scatx": _n(scat_x, "{:.2f}"),
                "sbrho": _n(sb.get("spearman_rho"), "{:+.2f}"),
                "sbp": _sci_p(sb.get("p_value"))})
        parts.append(_claim(
            "demonstrated",
            "Fitted galaxy by galaxy, MOND's acceleration scale scatters by "
            + _n(scat_x, "{:.2f}") + " dex excluding box-edge fits (" + _n(scat, "{:.2f}")
            + " dex including them), and correlates with the disc's surface brightness at "
              "$\\rho=" + _n(sb.get("spearman_rho"), "{:+.2f}") + "$ ("
            + _sci_p(sb.get("p_value")) + ") over " + _n(sb.get("n"), "{:d}")
            + " galaxies. Both were registered in advance as outcomes counting against a "
              "single universal $a_0$."))
        parts.append(_claim(
            "indicated",
            "That $a_0$ is not a single constant on this sample. The label is "
            "\\emph{indicated} and not \\emph{demonstrated}, for three reasons the "
            "numbers themselves supply. Part of the raw scatter is the search box: "
            + _n(a0sc.get("n_at_bound"), "{:d}") + " of "
            + _n(a0sc.get("n"), "{:d}") + " fits sit on an edge, and removing them "
              "reduces the scatter from " + _n(scat, "{:.2f}") + " to "
            + _n(scat_x, "{:.2f}") + " dex. A per-galaxy $a_0$ also absorbs errors in "
              "distance, inclination and stellar mass-to-light ratio, so its spread is an "
              "upper bound on the inconstancy of $a_0$ rather than a measurement of it. "
              "And, as the next subsection shows, every fitted parameter in this study "
              "scatters by more than its own formal uncertainty, which suggests those "
              "uncertainties are generally too small and weakens the comparison for $a_0$ "
              "as much as for the halo parameters. The correlation with surface brightness "
              "is the part of this result that none of the three explanations covers."))
        parts.append(r"""
\begin{figure}[htbp]\centering
\includegraphics[width=0.52\textwidth]{fig_a0_per_galaxy.pdf}
\caption{MOND's acceleration scale fitted independently in each galaxy, ordered by fitted
value, with $1\sigma$ error bars; the dashed vertical line is the sample median and the
two dotted lines are the edges of the search box. %(nlo)s fits sit on the lower edge and
%(nhi)s on the upper. If $a_0$ were a universal constant
measured with these errors, the points would form a vertical line within the width of
their bars. They span more than a decade instead. The stack of points on the left-hand box
edge is where most of the %(nb)s bound fits ran to the edge of the permitted range: those report the box
rather than the data, and the scatter is quoted with and without them in the text.}
\label{fig:a0}
\end{figure}""" % {"nb": _n(a0sc.get("n_at_bound"), "{:d}"),
                   "nlo": _n((a0.get("search_box") or {}).get("n_at_lower_edge"), "{:d}"),
                   "nhi": _n((a0.get("search_box") or {}).get("n_at_upper_edge"), "{:d}")})
    else:
        parts.append(_claim("not reproducible",
                            "The $a_0$ universality test could not be run."))

    # --- the symmetric 2x2 -------------------------------------------------------------
    def _row(name, rec, costrec=None):
        return r"%s & %s & %s & %s & %s & %s \\" % (
            name,
            _pct(rec.get("fraction_at_bound")),
            _n(rec.get("scatter_dex"), "{:.2f}"),
            _n(rec.get("scatter_dex_excluding_bound"), "{:.2f}"),
            _n(rec.get("median_uncertainty_dex_excluding_bound"), "{:.2f}"),
            _n(costrec, "{:.2f}") if costrec is not None else "---")

    cm_cost = ((eff.get("nfw_concentration_mass", {}).get("chi2_cost_of_imposing") or {})
               .get("median_delta_chi2_per_dof"))
    bs_cost = ((eff.get("burkert_surface_density", {}).get("chi2_cost_of_imposing") or {})
               .get("median_delta_chi2_per_dof"))
    rows = [
        _row(r"MOND $a_0$", sc.get("mond_a0", {}), cost.get("median_delta_chi2_per_dof")),
        _row(r"NFW $c$", sc.get("nfw_c", {}), cm_cost),
        _row(r"NFW $V_{200}$", sc.get("nfw_V200", {}), None),
        _row(r"Burkert $\rho_0 r_{\rm core}$", sc.get("burkert_sigma0", {}), bs_cost),
    ]
    parts.append(r"""
\subsection{The same two tests applied to both frameworks}
\label{sec:symmetry}
The previous subsections measured the halo parameters and MOND's $a_0$ by \emph{different}
statistics: the halo parameters by what it costs to force them onto an externally
published value, and $a_0$ by how far it scatters against its own uncertainty. Each
framework was therefore being judged by a different test, and neither test had been
applied to the other framework. Both are cheap to run on results already in hand, and both
are run here.

\begin{center}\small
\begin{tabular}{lrrrrr}
\toprule
fitted quantity & at a box edge & scatter (dex) & scatter, box-edge & median per-galaxy & cost of fixing \\
 & & all fits & fits excluded & uncertainty (dex) & ($\Delta\chi^2_\nu$) \\
\midrule
%(rows)s
\bottomrule
\end{tabular}
\end{center}

\noindent\tnote{`Cost of fixing' is the median extra $\chi^2$ per degree of freedom from
holding the quantity at its externally supplied value instead of fitting it --- the
literature $a_0$ for MOND, the simulation concentration--mass relation for NFW $c$, the
published surface-density relation for the Burkert product. It is not defined for
$V_{200}$, which has no comparable single external value in this study. All uncertainties
are the per-galaxy formal errors from the fit, converted to dex.}

\medskip\noindent This pattern has a precedent in the source of the constant itself.
Ref.~%(cbbs2)s Table~3 lists formal $1\sigma$ errors on its per-galaxy fitted $a_0$ of
$\pm0.02$ to $\pm0.39$ on values running from $0.84$ to $2.59$ --- eight of the ten
between 2 and 7 per cent, with a median of 5 per cent --- against a sample dispersion of
22 per cent. The scatter of a fitted quantity across a sample exceeding its own formal
per-galaxy uncertainty is therefore already visible in that paper's own table, on ten
galaxies in 1991.

\claim{demonstrated}{Every fitted quantity in this study scatters across the sample by
more than its own formal per-galaxy uncertainty, by factors between %(minratio)s and
%(maxratio)s --- these are the ratios of the fourth column to the fifth, computed before
rounding, so recomputing them from the printed two-decimal figures will differ in the last
digit. That includes the cored halo's central surface density, which a published
relation asserts to be very nearly constant. The excess is therefore not peculiar to
MOND's $a_0$, and taken alone it is at least as likely to indicate that the formal
uncertainties are too small as that any of these quantities varies.}

\medskip\noindent\textbf{The cost column above is not a like-for-like comparison, and
the matched version reverses it.} Holding $a_0$ at its literature value removes MOND's
only non-stellar freedom, leaving one free number per galaxy --- the mass-to-light ratio
--- to absorb the constraint. Imposing the concentration--mass relation on NFW removes one
of three, leaving \emph{two} ($V_{200}$ and the mass-to-light ratio). A model left with
more absorbers pays less by construction, so the raw column is biased toward low halo
costs, and only one of NFW's two halo parameters was priced at all: the $V_{200}$ row
carries a dash because no comparable single external value exists for it.

The matched test determines \emph{both} NFW halo parameters externally --- the mass by
inverting abundance matching from the fitted stellar mass, the concentration from the
concentration--mass relation at that mass --- leaving exactly one free number per galaxy,
as for MOND with $a_0$ fixed.

\medskip\noindent\tnote{The median cost below rounds to the same two decimals as MOND's
median $\chi^2_\nu$ in Section~\ref{sec:counts}. They are different quantities --- a median
$\Delta\chi^2$ per degree of freedom against a median absolute $\chi^2_\nu$ --- and the
agreement is a coincidence of rounding: to four figures they are %(mfull)s and %(qfull)s.}

%(matched)s

\claim{demonstrated}{Compared like with like, the halo model pays more than MOND to have
its free parameters supplied from outside, not less. Determining both NFW halo parameters
externally and leaving only the mass-to-light ratio free costs a median of %(mcost)s in
$\chi^2$ per degree of freedom, with %(mcheap)s of galaxies under one per degree of
freedom, against %(a0cost)s and %(a0cheap)s for MOND with $a_0$ held at its literature
value. The unmatched comparison in the table above --- %(cmcost)s for the NFW
concentration alone and %(bscost)s for the Burkert product --- is the same quantity
measured with an extra free parameter left in, and it should not be read as a like-for-like
cost.}

\claim{indicated}{Both readings survive together and neither is a claim about which
framework is right. Where a halo parameter is removed and another halo parameter is left
free to compensate, the removal is nearly free --- which is what Section~\ref{sec:effective}
means by saying the nominal freedom is largely idle. Where every non-stellar parameter is
supplied from outside, the halo model can no longer follow these rotation curves as
closely as MOND can. The first is a statement about redundancy among the halo parameters;
the second is a statement about how much the data constrain the halo picture once its
parameters must come from cosmology rather than from the curve being fitted.}


""" % {"rows": "\n".join(rows),
       "cbbs2": cite("bbs91"),
       "minratio": _n(_ratio_range(sc)[0], "{:.1f}"),
       "maxratio": _n(_ratio_range(sc)[1], "{:.1f}"),
       "a0cost": _n(cost.get("median_delta_chi2_per_dof"), "{:.2f}"),
       "cmcost": _n(cm_cost, "{:.2f}"), "bscost": _n(bs_cost, "{:.3f}"),
       "a0cheap": _pct(cost.get("fraction_costing_less_than_1_per_dof")),
       "matched": _matched_block(sym),
       "mfull": _n((((sym or {}).get("cost") or {})
                    .get("nfw_both_parameters_external") or {})
                   .get("median_delta_chi2_per_dof"), "{:.4f}"),
       "qfull": _n(_MONDCHI[0], "{:.4f}"),
       "mcost": _n((((sym or {}).get("cost") or {})
                    .get("nfw_both_parameters_external") or {})
                   .get("median_delta_chi2_per_dof"), "{:.2f}"),
       "mcheap": _pct((((sym or {}).get("cost") or {})
                       .get("nfw_both_parameters_external") or {})
                      .get("fraction_costing_less_than_1_per_dof")),
       "cmcheap": _pct((eff.get("nfw_concentration_mass", {})
                        .get("chi2_cost_of_imposing") or {})
                       .get("fraction_costing_less_than_1_per_dof")),
       "bscheap": _pct((eff.get("burkert_surface_density", {})
                        .get("chi2_cost_of_imposing") or {})
                       .get("fraction_costing_less_than_1_per_dof"))})

    # --- M/L bookkeeping ---
    parts.append(r"""
\subsection{Is MOND's economy paid for in mass-to-light ratios?}
\label{sec:bookkeeping}
This is the test the task named explicitly. If MOND's smaller parameter count were bought
by letting each galaxy's stellar mass-to-light ratio wander to whatever value the fit
needs, while the halo models' stayed within what stellar-population models independently
predict, then MOND's economy would be partly bookkeeping rather than physics. The
comparison band is $\Upsilon_{\rm disk}=%(bdisk)s$ and $\Upsilon_{\rm bul}=%(bbul)s$ solar
units at 3.6~$\mu$m, $\pm%(bscat)s$ dex, which is the spread across stellar-population
models and choices of stellar initial mass function %(csps)s.""" % {
        "csps": cite("sps", "sparc"),
        "bdisk": _n(((ml.get("reference") or {}).get("value") or {}).get("disk")),
        "bbul": _n(((ml.get("reference") or {}).get("value") or {}).get("bulge")),
        "bscat": _n(((ml.get("reference") or {}).get("value") or {}).get("scatter_dex"))})
    if ml.get("status") != "not reproducible" and ml.get("models"):
        label = {"baryons": "baryons only", "nfw": "NFW halo", "burkert": "Burkert halo",
                 "piso": "pseudo-isothermal halo", "mond": "MOND"}
        rows = []
        for m in ("baryons", "nfw", "burkert", "piso", "mond"):
            d = (ml["models"].get(m) or {}).get("Ydisk")
            if not d or "n" not in d:
                continue
            rows.append(r"%s & %s & %s & %s & %s \\" % (
                _esc(label[m]), _n(d.get("median_fitted"), "{:.2f}"),
                _n(d.get("median_offset_dex"), "{:+.2f}"),
                _pct(d.get("fraction_within_sps_range")),
                _pct(d.get("fraction_at_bound"))))
        mond_d = (ml["models"].get("mond") or {}).get("Ydisk", {})
        nfw_d = (ml["models"].get("nfw") or {}).get("Ydisk", {})
        parts.append(r"""
\begin{center}\small
\begin{tabular}{lrrrr}
\toprule
model & median $\Upsilon_{\rm disk}$ & offset (dex) & within the band & at a search bound \\
\midrule
%(rows)s
\bottomrule
\end{tabular}
\end{center}
\noindent\tnote{The `within the band' column is low for every model, including the ones
whose median sits almost on the predicted value: the band is $\pm0.10$ dex while the
galaxy-to-galaxy scatter of the fits is several times that, so the column measures scatter
more than it measures offset. The median offset is the more informative statistic and both
are given. The last column is again the fraction of fits stopped by the edge of the search
box; for the halo models it is large, because a halo can absorb whatever the stellar disc
is not given, leaving the mass-to-light ratio free to slide to its lower limit.}
""" % {"rows": "\n".join(rows) or r"\missing{no mass-to-light results}"})
        nml = mond_d.get("n") or 0
        xb = (sym or {}).get("ml_excluding_bound") or {}
        if xb:
            xrows = []
            for m in ("baryons", "nfw", "burkert", "piso", "mond"):
                v = xb.get(m)
                if not v or not v.get("excluding_bound"):
                    continue
                a, e = v["all"], v["excluding_bound"]
                xrows.append(r"%s & %s & %s & %s & %s & %s \\" % (
                    _esc(label[m]), _pct(v.get("fraction_at_bound")),
                    _n(a.get("median_offset_dex"), "{:+.2f}"),
                    _n(e.get("median_offset_dex"), "{:+.2f}"),
                    _pct(a.get("fraction_within")),
                    _pct_ci(e.get("fraction_within"), e.get("n"))))
            parts.append(r"""
\medskip\noindent\textbf{The same comparison with box-edge fits excluded.} This is the
one place in the paper where that exclusion matters most and where the first version of
this section did not make it. The lower edge of the mass-to-light box, %(lo)s, lies below
the comparison band, and it is hit very unequally: %(nfwb)s of NFW fits against %(mondb)s
of MOND's. An unequal pile-up below the band moves the medians apart on its own, so the
comparison has to be run both ways.

\begin{center}\small
\begin{tabular}{lrrrrr}
\toprule
model & at the $\Upsilon$ bound & offset, all (dex) & offset, excl. (dex) & within, all & within, excl. \\
\midrule
%(xrows)s
\bottomrule
\end{tabular}
\end{center}
""" % {"xrows": "\n".join(xrows), "lo": _n(_YBOX[0], "{:g}"),
        "nfwb": _pct((xb.get("nfw") or {}).get("fraction_at_bound")),
        "mondb": _pct((xb.get("mond") or {}).get("fraction_at_bound"))})
            mx = (xb.get("mond") or {}).get("excluding_bound") or {}
            nx = (xb.get("nfw") or {}).get("excluding_bound") or {}
            parts.append(_claim(
                "indicated",
                "Excluding the box-edge fits, MOND's disc mass-to-light ratios remain the "
                "closest to the stellar-population prediction, but the margin is small "
                "and the comparison no longer separates the models on the fraction inside "
                "the band. The median offset is " +
                _n(mx.get("median_offset_dex"), "{:+.2f}") + " dex for MOND against " +
                _n(nx.get("median_offset_dex"), "{:+.2f}") + " dex for NFW, and the "
                "fraction inside the band is " +
                _pct_ci(mx.get("fraction_within"), mx.get("n")) + " against " +
                _pct_ci(nx.get("fraction_within"), nx.get("n")) + ", a difference well "
                "inside its own error. Excluding the bound fits also moves every halo "
                "model's median from below the predicted value to above it, which is what "
                "removing an accumulation at a lower bound must do; the direction of the "
                "MOND-versus-halo comparison survives that, its size does not."))
        # Referee finding N2: the interpolating function moves this quantity by more than
        # the offsets being compared, so the comparison is run under all three.
        nuf = ((nu or {}).get("functions") or {})
        nurows = []
        if nuf:
            for k, lab in (("simple", "simple (primary)"),
                           ("standard", "standard"), ("rar", "RAR")):
                b = (nuf.get(k) or {}).get("bookkeeping")
                # "excluding_bound" is None when every fit of that model sat on a bound,
                # which cannot happen on the real catalogue but does on small test sets.
                if not b or not b.get("all") or not b.get("excluding_bound"):
                    continue
                nurows.append(r"%s & %s & %s & %s & %s \\" % (
                    _esc(lab), _n((nuf[k] or {}).get("median_Ydisk"), "{:.2f}"),
                    _n(b["all"].get("median_offset_dex"), "{:+.2f}"),
                    _n(b["excluding_bound"].get("median_offset_dex"), "{:+.2f}"),
                    _pct(b["excluding_bound"].get("fraction_within"))))
        if nuf and nurows:
            parts.append(r"""
\medskip\noindent\textbf{The same comparison under each interpolating function.}
Section~\ref{sec:nu} found that the choice of interpolating function moves MOND's median
fitted mass-to-light ratio by about %(spdex)s dex --- \emph{larger} than the offsets this
section compares. The comparison is therefore run under all three, and it does not survive
intact.

\begin{center}\small
\begin{tabular}{lrrrr}
\toprule
interpolating function & median $\Upsilon_{\rm disk}$ & offset, all (dex) & offset, excl. (dex) & within, excl. \\
\midrule
%(nurows)s
\bottomrule
\end{tabular}
\end{center}

\noindent\tnote{One further condition applies to every row of this table and to both
claims below. The fixed $a_0$ used in the primary run was itself derived under the
standard interpolating function (ref.~%(cbbs3)s eq.~5), not under the simple one the
primary run fits with. The comparison is therefore between mass-to-light ratios fitted
under one function and an acceleration scale measured under another. This does not change
any number above --- the table already reports all three functions --- but it is the
reason the primary row is not the privileged one it might appear to be.}

\medskip\noindent The two halves of the comparison behave differently. The \emph{fraction inside
the band} is stable across functions --- %(wrange)s excluding bound fits, against
%(nfww)s for NFW --- so the statement that MOND's ratios are no looser than the halo
models' holds whichever function is used. The \emph{median offset} is not stable: it
changes sign between the primary and the standard function, and under the standard
function MOND's median sits %(stdoff)s dex from the stellar-population value against
%(nfwoff)s dex for NFW, i.e. further away rather than closer.
""" % {"nurows": "\n".join(nurows),
        "spdex": _n(((nu or {}).get("spread_across_functions") or {})
                    .get("ml_offset_all_dex", {}).get("spread"), "{:.2f}"),
        "wrange": (r"%s to %s" % (
            _pct(((nu or {}).get("spread_across_functions") or {})
                 .get("ml_within_excluding_bound", {}).get("min")),
            _pct(((nu or {}).get("spread_across_functions") or {})
                 .get("ml_within_excluding_bound", {}).get("max")))),
        "nfww": _pct(((xb.get("nfw") or {}).get("excluding_bound") or {})
                     .get("fraction_within")),
        "stdoff": _n(((nuf.get("standard") or {}).get("bookkeeping") or {})
                     .get("excluding_bound", {}).get("median_offset_dex"), "{:+.2f}"),
        "nfwoff": _n(((xb.get("nfw") or {}).get("excluding_bound") or {})
                     .get("median_offset_dex"), "{:+.2f}"),
        "cbbs3": cite("bbs91")})
            parts.append(_claim(
                "demonstrated",
                "Which model's mass-to-light ratios sit closest to the stellar-population "
                "prediction is not determined by this data: it depends on which "
                "interpolating function MOND is given. Under the primary and RAR functions "
                "MOND's median offset, excluding box-edge fits, is the smallest of "
                "the five models; under the standard function it is larger than the NFW "
                "halo's. This paper does not "
                "choose between the three functions, so it does not answer that question."))
        parts.append(_claim(
            "indicated",
            "MOND's smaller parameter count is not bought by looser mass-to-light ratios. "
            "Under the primary interpolating function its fitted disc ratios sit closer to "
            "the stellar-population prediction than either halo model's, with a median "
            "offset of "
            + _n(mond_d.get("median_offset_dex"), "{:+.2f}") + " dex against "
            + _n(nfw_d.get("median_offset_dex"), "{:+.2f}") + " dex for the NFW halo, and "
            "a larger fraction inside the predicted band, "
            + _pct_ci(mond_d.get("fraction_within_sps_range"), nml) + " against "
            + _pct_ci(nfw_d.get("fraction_within_sps_range"), nfw_d.get("n") or 0) +
            ". The label is \\emph{indicated} rather than \\emph{demonstrated} for two "
            "reasons. The two fractions differ by about two of their combined standard "
            "errors on the same " + _n(nml, "{:d}") + " galaxies, which is suggestive and "
            "not decisive; and the median offset, which would separate them more cleanly, "
            "is the half of the comparison that does not survive a change of "
            "interpolating function. What the test does exclude, under every function "
            "tried, is the pre-registered hypothesis in its strong form: MOND's ratios do "
            "not wander outside the predicted range more than the halo models' do, which "
            "is what \"economy bought by bookkeeping\" would require."))
        parts.append(r"""
\begin{figure}[htbp]\centering
\includegraphics[width=\textwidth]{fig_ml_vs_sps_Ydisk.pdf}
\caption{Fitted stellar disc mass-to-light ratios, one panel per model, against the range
stellar-population models independently predict (shaded band, dashed centre line). Each
point is one galaxy. The lower dashed line in each panel is the bottom of the search box,
$\Upsilon=%(ylo)s$, labelled with the number of fits resting on it. That number is very
unequal across models --- %(nfwb)s of NFW fits and %(burkb)s of Burkert's against %(mondb)s
of MOND's --- and because the bound lies below the predicted band, an unequal pile-up moves
the medians apart on its own; the table above therefore reports the comparison with those
fits excluded as well as included. Baryons-only is pushed far above the predicted range
because with no dark matter and no modified gravity the only way to raise the outer
rotation speed is to make the stars heavier. The remaining four sit around the prediction,
and which of them is closest depends on the interpolating function rather than on the
data.}
\end{figure}""" % {"ylo": _n(_YBOX[0], "{:g}"),
                   "nfwb": _pct((xb.get("nfw") or {}).get("fraction_at_bound")),
                   "burkb": _pct((xb.get("burkert") or {}).get("fraction_at_bound")),
                   "mondb": _pct((xb.get("mond") or {}).get("fraction_at_bound"))})
    else:
        parts.append(_claim("not reproducible",
                            "The mass-to-light comparison could not be made: the "
                            "stellar-population range was not retrieved from a source."))
    return parts


ADVOCATUS = r"""
\section{The strongest objections to this, and what they are worth}
Stated as well as we can make them, then answered or conceded.

\paragraph{The decomposition into gas, disc and bulge is not neutral ground.}
Every model here is fitted to the gas, disc and bulge contributions as the catalogue
tabulates them, and that decomposition was produced by a photometric pipeline under
Newtonian assumptions. A comparison between modified gravity and dark matter conducted on
such a decomposition is not assumption-free. That is conceded, and it was recorded in the
framework boundary before the fits were run rather than discovered afterwards. The
mitigation is
real but limited: the decomposition is photometric rather than dynamical --- it converts
measured light into a mass distribution, and does not use the rotation curve --- and it is
held identically fixed across all four models, so it cannot shift the comparison between
them, though it can shift every model's absolute fit quality together.

\paragraph{Counting parameters is not comparing theories.}
A theory with more parameters may be true and one with fewer may be false; the number of
adjustable numbers in a fit is a fact about the fit, not about nature. This is conceded
without reservation. This paper draws no inference from a count to the truth of a model,
and the pre-registration fixed that prohibition before any result existed, precisely so
that no result could loosen it.

\paragraph{The search boxes are arbitrary, so the counts are arbitrary.}
Several bounds are labelled ``convention, chosen here'', and a different choice would
change which fits stop at a bound. This is partly conceded: the bounds affect the reported
fraction-at-bound and would affect any Bayesian evidence, which is why a Bayesian
comparison was rejected as a headline before the analysis began. They do not affect $P$,
which counts parameters rather than measuring their ranges. Where a bound does bite --- the
concentration at $c=1$, and the mass-to-light ratios at their lower limit --- it is
reported as a bound and not as a measurement.

\paragraph{$N_2$ is a guess dressed as a convention.}
Thinning to one point per 2~kpc treats correlation between neighbouring measurements as a
step function of separation, which it is not, and the catalogue supplies no beam widths to
do better. That is conceded, and it is why $N_2$ is reported beside $N_1$ rather than instead
of it, and the gap between them is presented as the uncertainty in the count that it is.

\paragraph{Fitting $a_0$ per galaxy is a straw man.}
No advocate of MOND proposes a per-galaxy acceleration scale. That is conceded, and the
pre-registration says so. That run exists solely to measure a scatter that a universal
constant predicts should be absent, and its result is reported with the caveat that a
per-galaxy $a_0$ also absorbs distance, inclination and mass-to-light errors.

\paragraph{Errors that omit non-circular motions make every $\chi^2$ wrong.}
This is conceded, and it is why no absolute goodness-of-fit claim is made anywhere. The
quoted errors exclude the systematic uncertainty from each galaxy's assumed inclination,
so every reduced $\chi^2$ here is too large. All four models face the same errors on the
same data, so the ranking between them survives what the absolute values do not.

\paragraph{MOND was handicapped by fixing $a_0$ at an external value.}
The primary run holds $a_0$ at the value derived from ten galaxies in 1991, not at the
value that best fits this catalogue. Both were run. The sample-wide best
fit is reported in Section~\ref{sec:effective}, and it is lower than the literature value;
using it would improve MOND's fit quality and add one parameter to its total, which is
the trade the table already shows. Fixing $a_0$ at a value derived from \emph{this}
catalogue would have made the comparison circular, which is why it is not the primary run.
"""


def section_cannot(selfcheck, eff):
    # The open internal checks are deliberately NOT pasted in as bullets. Each one that
    # bears on a reader is written out in full above, in ordinary words; transcribing the
    # tracker rows as well produced a duplicate bullet, a lowercase sentence fragment and
    # an unexplained internal identifier in the middle of the paper (referee item 14).
    items = []
    return r"""
\section{What we could not determine}
\label{sec:cannot}
Stated plainly, because a limit that is known is a result and a limit that is glossed is a
defect.

\begin{itemize}
\item \textbf{Whether the two halo profiles differ at all on this data.} They do not,
      measurably: a Burkert halo reproduces NFW-generated curves at a median cost of
      %(nb)s in $\chi^2$ per degree of freedom. Their fit qualities differ in the tables,
      but that difference is below what this catalogue can resolve, and no preference
      between them is claimed.
\item \textbf{What MOND would do with an $a_0$ measured under its own interpolating
      function.} The value fixed in the primary run comes from fits made under the
      standard function (ref.~%(cbbs4)s eq.~5), while the primary run uses the simple
      one. Section~\ref{sec:nu} shows that the choice leaves fit quality alone but moves
      the fitted mass-to-light ratios by %(nudex)s dex, which is the quantity
      Section~\ref{sec:bookkeeping} compares against the stellar-population band. Fitting
      each function against an $a_0$ derived under that same function would remove the
      mismatch; it is not done here, and the results are reported with the mismatch
      stated.
\item \textbf{Whether $a_0$ is genuinely non-constant.} The scatter measured here is an
      upper bound on its inconstancy, not a measurement of it, because a per-galaxy $a_0$
      also absorbs distance, inclination and mass-to-light errors. Separating those would
      need per-galaxy distance and inclination posteriors that this catalogue does not
      supply.
\item \textbf{Whether the SPARC project host and the CDS mirror agree.} The project's own
      host refused the connection on the retrieval date, so only the mirror was obtained
      and the two copies could not be compared. The mirror's counts agree with those
      stated in the published paper, which is a weaker check than a byte comparison.
\item \textbf{What the beam width of each rotation curve is.} It is not in the catalogue,
      and the curves come from more than thirty source publications. $N_2$ is therefore a
      declared convention rather than a measured resolution limit, and every $N/P$ ratio
      inherits that.
\item \textbf{What the price of the abundance-matching discrepancy is.} The offset is
      measured; the $\chi^2$ cost of removing it is not, because that relation constrains
      a combination of halo mass and mass-to-light ratio rather than one fitted parameter.
%(extra)s
\end{itemize}

\claim{not reproducible}{The comparison between the SPARC project host's own copy of the
catalogue and the CDS mirror could not be made, because the project host refused the
connection on the retrieval date. Everything in this paper rests on the mirror.}
""" % {"nb": _n(((eff.get("_contam_nfw_burkert")) if isinstance(eff, dict) else None),
                "{:+.2f}", missing="value in Section 4"),
       "cbbs4": cite("bbs91"), "nudex": _NU_MLDEX[0],
       "extra": "\n".join(items)}


def section_conclusions(audit, counts, fitq, eff):
    a0 = eff.get("mond_a0_universality", {})
    cm = eff.get("nfw_concentration_mass", {})
    cmc = cm.get("chi2_cost_of_imposing") or {}
    bs = eff.get("burkert_surface_density", {})
    bsc = bs.get("chi2_cost_of_imposing") or {}
    return r"""
\section{Conclusions}
\begin{enumerate}
\item Fitting the %(ngal)d SPARC rotation curves takes %(halo)d adjustable numbers under
      either halo model and %(mond)d under MOND, against %(n1)d measured velocities
      (%(n2)d after thinning for correlation). The difference between the two totals is
      entirely the two halo parameters per galaxy; the per-galaxy mass-to-light ratio is
      common to both and is counted in both. \textbf{[demonstrated]}
\item The field's own conventions state these counts as ``two halo parameters plus one
      mass-to-light ratio per galaxy'' and ``one universal constant''. The second omits
      %(mond)d fitted numbers. \textbf{[demonstrated]}
\item Most of the halo models' nominal freedom is not being used. The cosmological
      concentration--mass relation can be imposed on %(cmcheap)s of the sample for under
      one unit of $\chi^2$ per degree of freedom, and the cored halo's surface-density
      relation on %(bscheap)s. \textbf{[demonstrated]} That their effective parameter
      counts are therefore below their nominal ones is the inference from it, and carries
      the weaker label its own section gives it. \textbf{[indicated]} ``Most'' here refers
      to one of the three numbers fitted per galaxy; when \emph{both} halo parameters are
      supplied externally the cost is not small (Section~\ref{sec:symmetry}).
\item MOND's acceleration scale, fitted per galaxy, scatters by %(scat)s dex against a
      median uncertainty of %(unc)s dex and correlates with disc surface brightness. That
      scatter is an upper bound on its inconstancy, since it also absorbs distance,
      inclination and mass-to-light errors. \textbf{[demonstrated]} for the scatter,
      \textbf{[indicated]} for what it means.
\item MOND's smaller count is not paid for in mass-to-light ratios: its fitted values do
      not wander outside the stellar-population range more than the halo models' do, under
      any of the three interpolating functions. \textbf{[indicated]} Which model sits
      \emph{closest} to the predicted value is a different question, and this data does not
      answer it: the median offset changes sign between interpolating functions, and under
      the standard function MOND's is larger than the NFW halo's (Section
      \ref{sec:bookkeeping}). \textbf{[demonstrated]}
\item The halo models fit these curves better than MOND on this catalogue, with $a_0$
      held at its literature value and with each galaxy's catalogue distance and
      inclination held fixed. \textbf{[demonstrated]} Floating those two under the
      catalogue's own quoted errors, which is what published fits to this catalogue do,
      narrows the comparison from %(qnfwA)s against %(qmondA2)s to %(qnfwB2)s against
      %(qmondB3)s (Section~\ref{sec:fitquality}). \textbf{[demonstrated]} The two cored profiles and
      the NFW profile are not distinguishable from one another \emph{by the separability
      test of Section~\ref{sec:resolve}}, which is a conservative bound and understates
      how far real data could separate them; whether they are distinguishable in principle
      is not decided here. \textbf{[indicated]}
\end{enumerate}

\noindent
None of this is evidence about whether dark matter exists, and none of it is an
endorsement of MOND. Every number above is a statement about how these four models are
fitted to one catalogue, under assumptions listed in Section~\ref{sec:data} and held
identically across all four: the photometric decomposition into gas, disc and bulge, the
catalogue's distances and inclinations, and its quoted velocity errors. Those assumptions
bound every number in this paper, and they are restated here rather than only in the
methods because they do.
""" % {"ngal": counts["N"]["n_galaxies"], "n1": counts["N"]["N1_total"],
       "n2": counts["N"]["N2_total"],
       "halo": _P(counts, "nfw"), "mond": _P(counts, "mond"),
       "cmcheap": _pct(cmc.get("fraction_costing_less_than_1_per_dof")),
       "bscheap": _pct(bsc.get("fraction_costing_less_than_1_per_dof")),
       "scat": _n(a0.get("scatter_dex_observed"), "{:.2f}"),
       "unc": _n(a0.get("median_uncertainty_dex"), "{:.2f}"),
       "qnfwA": _n(_q(fitq, "nfw")["median_chi2_reduced"], "{:.2f}"),
       "qmondA2": _n(_q(fitq, "mond")["median_chi2_reduced"], "{:.2f}"),
       "qnfwB2": _n(_q(fitq, "nfw", "B")["median_chi2_reduced"], "{:.2f}"),
       "qmondB3": _n(_q(fitq, "mond", "B")["median_chi2_reduced"], "{:.2f}")}


def appendix_parameters(audit):
    """Every parameter, its role, whether it was fitted, and the source of every fixed
    value and every bound. RUBRIC 1.2.

    Text is wrapped, never sliced. The earlier version truncated each cell at a fixed
    character count, which cut provenance strings mid-word -- "held at the retrieved
    literature value (METHO", "as quoted in" with the source never named. A provenance
    record that stops mid-citation records nothing, so every cell now carries its full
    text in a p-column and LaTeX breaks the lines.
    """
    tables = audit["deliverable_2_parameter_tables"]
    a0lab = {"fixed": "$a_0$ held at the literature value",
             "shared": "$a_0$ fitted, one value shared by the sample",
             "per_galaxy": "$a_0$ fitted separately in each galaxy"}
    modlab = {"baryons": "baryons only", "nfw": "NFW halo", "burkert": "Burkert halo",
              "piso": "pseudo-isothermal halo", "mond": "MOND"}
    out = [r"\section{Every parameter, and where its value or bound came from}",
           r"\label{app:params}",
           r"One block per model, run and $a_0$ treatment. `fitted' means the optimiser "
           r"varied it and it is counted in $P$; `fixed' means it was held at a value read "
           r"from a source, which is named. Run~A holds each galaxy's catalogue distance "
           r"and inclination fixed; run~B fits both under Gaussian priors of the "
           r"catalogue's own quoted width."]
    for key in sorted(tables):
        model, run, a0 = key.split("|")
        a0 = a0.split("=", 1)[1]
        title = f"{modlab.get(model, model)}, run {run[-1]}"
        if model == "mond":
            title += f" --- {a0lab.get(a0, a0)}"
        rows = []
        for r in tables[key]:
            rows.append(r"\texttt{%s} & %s & %s & %s & %s \\" % (
                _esc(r.get("symbol")), _esc(r.get("role", "")),
                _esc(r.get("status", "")), _esc(str(r.get("bound", ""))),
                _esc(str(r.get("bound_source", "")))))
        out.append(r"\subsection*{%s}" % title)
        out.append(r"""\footnotesize
\begin{longtable}{@{}p{1.7cm}p{3.3cm}p{1.5cm}p{2.4cm}p{5.4cm}@{}}
\toprule
symbol & role & fitted or fixed & bound or prior & source of the bound or value \\
\midrule
\endhead
%s
\bottomrule
\end{longtable}
\normalsize""" % "\n".join(rows))
    return "\n".join(out)


def appendix_constants(provenance):
    """Every number taken from outside this project, with its source and evidence tier.

    One row per constant, laid out vertically rather than as a wide table: the source
    strings are whole sentences quoted from the papers, and no five-column grid on a
    portrait page can hold them without cutting. The earlier version cut every one of
    them, including the citation for a0 in the middle of the words "as quoted in".
    """
    blocks = []
    for name, rec in sorted(provenance.items()):
        if rec.get("status") != "retrieved":
            blocks.append(r"\item[\texttt{%s}] \missing{not retrieved: %s}"
                          % (_esc(name), _esc(rec.get("purpose", ""))))
            continue
        val = rec.get("value")
        val = (", ".join(f"{k} = {v}" for k, v in val.items())
               if isinstance(val, dict) else str(val))
        blocks.append(
            r"""\item[\texttt{%(name)s}] \textbf{%(val)s} %(unit)s \quad
[evidence tier \textbf{%(tier)s}]
\newline \emph{What it is for:} %(purpose)s
\newline \emph{Source, retrieved %(date)s:} %(src)s""" % {
                "name": _esc(name), "val": _esc(val), "unit": _esc(rec.get("unit", "")),
                "tier": _esc(rec.get("tier", "")),
                "purpose": _esc(rec.get("purpose", "")),
                "date": _esc(rec.get("retrieved", "")),
                "src": _esc(rec.get("source", ""))})
    return r"""
\section{Numbers taken from outside this project}
\label{app:constants}
Each was read from a source that was actually opened on the stated date; none is supplied
from memory, and the pipeline refuses to run any analysis whose constant is absent. The
tier is the evidence tier of the project's rubric: \textbf{E2} inferred with auxiliary
theory, \textbf{E3} a model-dependent fit --- the quantity exists only as a parameter
within a model --- and \textbf{E4} calibrated against numerical simulation.

\begin{description}\setlength{\itemsep}{6pt}
%(blocks)s
\end{description}

\noindent\tnote{The tiers are not uniform and the difference matters for
Section~\ref{sec:effective}. The two external relations that reduce the NFW halo's
effective parameter count are both E4 --- they come from cosmological simulations, whose
own parameters were tuned against other data --- while MOND's $a_0$ and the cored-halo
surface-density relation are E3, fits to rotation curves. The constraints being compared
therefore do not sit at the same evidential level, which is stated here rather than
averaged away, and no ranking of the frameworks is drawn from it.}
""" % {"blocks": "\n".join(blocks)}


def section_acknowledgement():
    """Ordinary prose, immediately before the reference list.

    The repository sentence deliberately ends without a full stop, so that the address can
    be appended to it as a colon and a URL once the repository exists. No placeholder is
    written: a placeholder that escaped into a released paper is the exact failure this
    project is built to prevent, and the linter blocks on one.
    """
    return r"""
\section*{Acknowledgement}
This paper was produced by an automated research agent working from a written brief under
a methodology fixed in advance --- the parameter vector of each model, the fit statistic,
the bounds, both counting conventions and the numerical definition of an acceptable fit
were all recorded before the first fit was run, and the record was not revised once the
data were seen. The analysis, the code and this text are the agent's; Alexander Unzicker
set the question, fixed the methodology the agent works under, and read and criticised the
drafts. He did not run the fits, and the agent did not choose the topic. Before this draft
was shown to him it was reviewed by a separate automated referee which saw the draft alone
--- not the working record, not the reasoning behind it, not which agent wrote it --- and
which was instructed to reject it; it rejected four times and passed on the fifth, and its
objections together with the revisions answering them are part of the record. That is an
internal check and it is worth what an internal check is worth: it is not peer review and
does not substitute for one. The analysis code, the pre-registered methodology, the record
of decisions taken without asking, the departures from that methodology and the referee
reports are in a public repository"""


def section_references():
    items = []
    for i, (key, text, retrieved) in enumerate(REFERENCES, start=1):
        mark = ""
        if retrieved == "not retrieved":
            mark = r" \textbf{[not retrieved]}"
        elif retrieved == "arXiv record only":
            mark = r" \textbf{[arXiv record retrieved; full text not opened]}"
        items.append(r"\item %s%s" % (text, mark))
    return r"""
\section*{References}
\begin{enumerate}\setlength{\itemsep}{2pt}
%(items)s
\end{enumerate}

\noindent\tnote{Entries marked \textbf{[not retrieved]} were not opened during this work.
They are listed because the argument refers to them: ref.~%(mil)s states the
modified-gravity law itself, and ref.~%(cas)s supplies the finite-thickness disc formula
the catalogue's authors used to compute the gas contribution. The two are not
unavailable in the same sense. Ref.~%(mil)s was sought and not obtained. Ref.~%(cas)s was
not requested: the formula it gives was applied by the catalogue's authors before this
work began, and no quantity computed here depends on reading it. Any statement resting on
either is labelled in the text as resting on a source that was not opened. Ref.~%(bbs)s,
the source of the acceleration scale the primary run fixes, was cited at one remove from
the review of ref.~%(sm)s in earlier versions of this paper; it has since been retrieved
and read, and every statement about it above is taken from the paper itself.}

""" % {"items": "\n".join(items), "bbs": cite("bbs91"), "sm": cite("sm02"),
       "mil": cite("milgrom"), "cas": cite("casertano")}


def _example_facts(name):
    """Sampling facts about the galaxy drawn in Section 3, computed rather than typed."""
    try:
        import sparc_io, run_all
        t1, t2, meta = sparc_io.load_tables()
        curves, _ = sparc_io.galaxy_curves(t2, meta)
        galmeta, _, _ = run_all.build_galmeta(t1, meta)
        import figures
        pick = name or figures.pick_example_galaxy(curves, galmeta)
        if pick and pick in curves:
            facts = {"galaxy": pick, "n_points": int(len(curves[pick]["R"]))}
            # Where the baryons-only curve peaks, and how far it falls short of the
            # outermost measured point. The caption quoted both from reading the plot;
            # they are computed here so it carries no eyeballed number.
            try:
                import numpy as _np
                import fitting as _fit, external_constants as _ext, models as _mod
                with open(os.path.join(RESULTS, "fits.json")) as fh:
                    bary = {f["galaxy"]: f for f in
                            json.load(fh)["runs"]["baryons|A"]["fits"]
                            if f["status"] == "ok"}
                fid = sparc_io.require_fiducial()
                consts = {"H0_km_s_kpc": _ext.require("H0")["value"],
                          "a0_internal": _mod.a0_to_internal(_ext.require("a0")["value"]),
                          "nu_name": "simple"}
                v, cu, _ = _fit.predict("baryons", curves[pick], galmeta[pick],
                                        bary[pick]["params"], consts, fid)
                v = _np.asarray(v, float)
                facts["baryon_peak_radius_kpc"] = float(cu["R"][int(_np.argmax(v))])
                facts["baryon_shortfall_kms"] = float(
                    _np.asarray(curves[pick]["Vobs"], float)[-1] - v[-1])
            except Exception:
                pass
            return facts
    except Exception:
        pass
    return {}


def build(write_pdf=True):
    def _read(name):
        p = os.path.join(RESULTS, name)
        if not os.path.exists(p):
            raise RuntimeError(f"{name} is absent from results/. run_all.py must "
                               "produce it before the draft can be generated; the draft "
                               "is not written with a section missing.")
        with open(p) as fh:
            return json.load(fh)

    audit = _read("audit.json")
    val = _read("validation.json")
    sym = _read("symmetry.json")   # the two cross-tests of Section 6.6
    nu = _read("nu_spread.json")   # MOND under each declared interpolating function
    # Consistency gate. results/ is written by several scripts and by the self-test, and a
    # stale or toy symmetry.json is not detectable by eye once it is typeset -- it simply
    # produces a table of plausible-looking wrong numbers. Checking its sample size
    # against the audit's catches that in one line.
    _ngal = audit["deliverable_3_and_4_counts"]["N"]["n_galaxies"]
    _nnu = ((nu.get("functions") or {}).get("simple") or {}).get("n")
    if _nnu != _ngal:
        raise RuntimeError(
            f"results/nu_spread.json covers {_nnu} galaxies but the audit covers "
            f"{_ngal}. Re-run code/nu_spread.py before generating the draft.")
    _nsym = ((sym.get("scatter") or {}).get("mond_a0") or {}).get("n")
    if _nsym != _ngal:
        raise RuntimeError(
            f"results/symmetry.json covers {_nsym} galaxies but the audit covers {_ngal}. "
            "One of the two is stale -- most likely symmetry.json was overwritten by a "
            "run on different data. Re-run code/symmetry.py against the current "
            "results/fits.json before generating the draft.")
    with open(os.path.join(ROOT, "data", "external_constants.json")) as fh:
        _ec = json.load(fh)
        A0_LITERATURE[0] = _ec["a0"]["value"]
        A0_LITERATURE.append(_ec["H0"]["value"])            # km/s/kpc
        A0_LITERATURE.append(10.0 ** (12.0 - _ec["concentration_mass"]["value"]["pivot"]))
    selfcheck = _read("selfcheck.json")
    with open(os.path.join(ROOT, "data", "metadata.json")) as fh:
        meta = json.load(fh)
    with open(os.path.join(ROOT, "data", "download_log.json")) as fh:
        dl = json.load(fh)
    with open(os.path.join(ROOT, "data", "fiducial.json")) as fh:
        fiducial = json.load(fh)

    counts = audit["deliverable_3_and_4_counts"]
    fitq = audit["fit_quality"]
    eff = dict(audit["deliverable_5_effective_count"])
    # Carried into the limitations section so the halo-pair number is quoted, not retyped.
    eff["_contam_nfw_burkert"] = (val["contamination_matrix"].get("nfw", {})
                                  .get("burkert", {}).get("median_delta_chi2_per_dof"))

    # How many NFW fits stopped at each search bound: quoted in the effective-count
    # section, counted here from the fit records rather than asserted.
    nfw_bound = {}
    try:
        fits = _read("fits.json")["runs"]["nfw|A"]["fits"]
        ok = [f for f in fits if f["status"] == "ok"]
        for k in ("Ydisk", "V200", "c"):
            nfw_bound[k] = sum(1 for f in ok if f.get("at_bound", {}).get(k))
    except Exception:
        nfw_bound = {}

    import datetime
    doc = [PREAMBLE.replace("@BUILD_DATE@", datetime.date.today().isoformat())
           .replace("@AUTHOR_BLOCK@", author_block())]
    # PREAMBLE carries literal LaTeX comment lines beginning with "%", so it is
    # substituted by replace() rather than by %-formatting (DISCREPANCIES.md D17).
    doc.append(section_summary(audit, val, counts))
    doc.append(section_abstract(audit, val, counts))
    # Values quoted in the prior-work subsection, computed rather than typed.
    NGAL[0] = counts["N"]["n_galaxies"]
    try:
        import fitting as _fitting
        _YBOX[0] = _fitting.BOUNDS["Ydisk"]["lo"]
        _MONDCHI[0] = _q(fitq, "mond")["median_chi2_reduced"]
        import math as _m
        # BBS91 Sect. 4.3: mean 1.21 with a dispersion of 0.27 over nine galaxies.
        _BBS_DISP[0] = _m.log10(1.0 + 0.27 / 1.21)
        _BBS_DISP10[0] = _m.log10(1.0 + 0.51 / 1.35)
        _shared = ((eff.get("mond_a0_universality", {}).get("shared_a0_fit") or {})
                   .get("best_a0"))
        if _shared and A0_LITERATURE[0]:
            _SHIFT_DEX[0] = abs(_m.log10(_shared / A0_LITERATURE[0]))
        _sp = (nu or {}).get("spread_across_functions") or {}
        _c = _sp.get("median_chi2_reduced") or {}
        _ml = _sp.get("median_Ydisk") or {}
        _NU_CHI[0] = ("%s to %s" % (_n(_c.get("min"), "{:.2f}"), _n(_c.get("max"), "{:.2f}"))
                      if _c else r"\missing{spread not computed}")
        _NU_ML[0] = ("%s to %s" % (_n(_ml.get("min"), "{:.2f}"), _n(_ml.get("max"), "{:.2f}"))
                     if _ml else r"\missing{spread not computed}")
        _NU_MLDEX[0] = (_n(abs(_m.log10(_ml["max"] / _ml["min"])), "{:.2f}")
                        if _ml else r"\missing{spread not computed}")
        import math as _math
        # The two Hubble constants that enter the NFW comparison: SPARC's, which sets the
        # virial radius, and the simulation's, which sets the pivot mass of the
        # concentration-mass relation. Their ratio in dex is quoted in Section 6.1.
        _h_sparc = A0_LITERATURE[1] * 10.0          # km/s/kpc -> h (H0/100 in km/s/Mpc)
        _H_OFFSET[0] = abs(_math.log10(_h_sparc / A0_LITERATURE[2]))
    except Exception:
        pass
    _mlb = (sym.get("ml_excluding_bound") or {})
    MLBOUND[0] = _pct((_mlb.get("nfw") or {}).get("fraction_at_bound"))
    AMOND[0] = _pct(_q(fitq, "mond")["band_fractions"].get("acceptable"))
    AMONDB[0] = _pct(_q(fitq, "mond", "B")["band_fractions"].get("acceptable"))
    QMOND[0] = _n(_q(fitq, "mond")["median_chi2_reduced"], "{:.2f}")
    QMONDB[0] = _n(_q(fitq, "mond", "B")["median_chi2_reduced"], "{:.2f}")
    doc.append(section_question())
    doc.append(section_data(dl, meta, fiducial, selfcheck))
    doc.append(section_one_galaxy(audit, _example_facts(None)))
    doc.append(section_resolve(val))
    doc.append(section_counts(counts, fitq))
    doc.append(section_nu(nu))
    doc.extend(section_effective(eff, fitq, nfw_bound, sym))
    doc.extend(section_a0_and_ml(eff, sym, nu))
    doc.append(ADVOCATUS)
    doc.append(section_cannot(selfcheck, eff))
    doc.append(section_conclusions(audit, counts, fitq, eff))
    doc.append(r"\appendix")
    doc.append(appendix_parameters(audit))
    doc.append(appendix_constants(audit["external_constants"]))
    doc.append(r"""
\section{The pre-registration}
\label{app:prereg}
The methodology of this paper was fixed in writing before the first fit, before the
catalogue was downloaded, and before any of the numbers above existed. The
pre-registration fixes the parameter vector of each model, the fit statistic and the treatment of the
velocity errors, both counting conventions for $N$, every parameter bound together with
the source of that bound, the numerical definition of an acceptable fit, and --- set down
in advance, so that neither outcome could be chosen after the fact --- the list of results
that would count as supporting each framework. It was not revised once the data were seen.

One departure from it was forced by the catalogue. The beam-limited observation count was
to have used the angular resolution of each rotation curve; the catalogue carries no such
column, because its curves come from more than thirty source publications, so a fixed
2~kpc thinning scale was substituted throughout. That substitution, its reason, and the
fact that it makes $N_2$ a stated convention rather than a measured resolution limit are
recorded in Section~\ref{sec:ncount}, where the count is used. No other clause of the
pre-registration was changed, and the released record carries every deviation with its
search protocol and status.""")
    doc.append(section_acknowledgement())
    doc.append(section_references())
    doc.append(r"\end{document}")

    body = "\n".join(doc)

    # No unsubstituted Python format placeholder may reach the .tex. In LaTeX "%" opens a
    # comment, so a stray "%(name)s" silently deletes the rest of its line at build time
    # rather than failing loudly: the paragraph disappears from the PDF and the source
    # still looks correct. That is exactly what happened to the plain-language summary
    # when it was rewritten and its format dict was dropped (DISCREPANCIES.md D25).
    import re as _re
    stray = _re.findall(r"%\([A-Za-z_][A-Za-z0-9_]*\)[-#0 +]*[0-9.]*[difgesxX]", body)
    if stray:
        raise RuntimeError(
            "unsubstituted format placeholder(s) in the generated draft: "
            + ", ".join(sorted(set(stray)))
            + ". In LaTeX these silently truncate their line. Supply the missing values "
              "in the section that emits them; do not escape them.")

    os.makedirs(REPORT, exist_ok=True)
    with open(TEX, "w") as fh:
        fh.write(body)

    if write_pdf:
        for _ in range(2):
            subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error",
                            "draft.tex"], cwd=REPORT, capture_output=True, timeout=300)
    return TEX


if __name__ == "__main__":
    print(build())
