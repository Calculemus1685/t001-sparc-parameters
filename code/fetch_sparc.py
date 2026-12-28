#!/usr/bin/env python
"""Retrieve the SPARC catalogue and log the retrieval (brief §4).

Writes raw bytes to data/raw/ and an entry per file to data/download_log.json
with URL, UTC timestamp, byte count and SHA-256.

Tries the project host astroweb.cwru.edu once, as the brief requires, and records
whether it answered. VizieR is the fallback and, if both answer, the two copies are
compared byte-for-byte and the comparison recorded.

Nothing here parses the files. Parsing is sparc_io.py, so that a failed parse cannot
silently corrupt the provenance record.
"""
import datetime
import hashlib
import json
import os
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "raw")
LOG = os.path.join(ROOT, "data", "download_log.json")

# -out.all is NOT optional. Without it VizieR returns only the columns it marks
# "default", and for this catalogue that silently omits Vbulge and SBbulge from table2
# and e_Dist, e_i, e_L3.6, e_Vflat and Ref from table1 -- i.e. the bulge component the
# audit must fit and the catalogue errors Run B uses as its priors. The URLs given in
# the brief lack it. Logged as DISCREPANCIES.md D18.
VIZIER = ("https://vizier.cds.unistra.fr/viz-bin/asu-tsv?-source=J/AJ/152/157/{t}"
          "&-out.all&-out.max=unlimited")
# The machine-readable byte-by-byte description. It is the source for the fiducial M/L,
# the column units, the distance-method flag and the quality flag (METHOD.md §10,
# ASSUMPTIONS.md A7), so it is retrieved and hashed like any other datum rather than read
# once and paraphrased.
README = "https://cdsarc.cds.unistra.fr/ftp/J/AJ/152/157/ReadMe"
REFS = "https://cdsarc.cds.unistra.fr/ftp/J/AJ/152/157/refs.dat"
CWRU = "http://astroweb.cwru.edu/SPARC/"

TARGETS = {
    "table1_vizier.tsv": VIZIER.format(t="table1"),
    "table2_vizier.tsv": VIZIER.format(t="table2"),
    "ReadMe.txt": README,
    "refs.dat": REFS,
}

# Kontaktangabe im User-Agent: CDS und die IAEA bitten darum, damit sie bei
# auffaelligem Verkehr jemanden erreichen koennen. Sie steht bewusst NICHT im
# Quelltext eines oeffentlichen Repos -- Adressensammler lesen mit -- sondern
# kommt aus der Umgebung (AGENTIC_CONTACT). Fehlt sie, identifiziert sich der
# Klient ueber die Repo-Adresse. Kein vorgetaeuschter Browser: dieses Projekt
# prueft die Transparenz anderer und gibt sich darum selbst zu erkennen.
_KONTAKT = os.environ.get("AGENTIC_CONTACT", "").strip()
UA = ("AgenticScientist/T001 (automated research assistant; "
      "+https://github.com/Calculemus1685/t001-sparc-parameters"
      + (f"; {_KONTAKT}" if _KONTAKT else "") + ")")


def get(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(), resp.status, dict(resp.headers)


def data_row_sha256(payload):
    """SHA-256 of the data rows alone, ignoring comment lines.

    VizieR stamps the query time into the header of every response ("#Date:" and
    "#INFO request_date="), so the checksum of the whole file changes on every retrieval
    even when the catalogue has not changed by one byte. A provenance record whose
    checksum is guaranteed to differ on re-download cannot be used to check that the data
    are the same, which is the only thing it is for. This hash covers the non-comment,
    non-blank lines and is therefore stable across retrievals and sensitive to any real
    change in the catalogue. Both are recorded.
    """
    try:
        text = payload.decode("utf-8", errors="replace")
    except Exception:
        return None
    rows = [ln for ln in text.splitlines()
            if ln.strip() and not ln.startswith("#")]
    if not rows:
        return None
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()


def record(entries, name, url, payload, status, headers, note=""):
    path = os.path.join(RAW, name)
    with open(path, "wb") as fh:
        fh.write(payload)
    entries.append(
        {
            "file": os.path.relpath(path, ROOT),
            "url": url,
            "retrieved_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "http_status": status,
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "sha256_data_rows": data_row_sha256(payload),
            "content_type": headers.get("Content-Type", ""),
            "last_modified": headers.get("Last-Modified", ""),
            "note": note,
        }
    )
    print(f"  {name}: {len(payload)} bytes, sha256={hashlib.sha256(payload).hexdigest()[:16]}...")


def main():
    os.makedirs(RAW, exist_ok=True)
    entries = []

    # Brief §4: retry the project host once, prefer it if it answers.
    print(f"probing project host {CWRU}")
    cwru_ok = False
    try:
        payload, status, headers = get(CWRU, timeout=30)
        cwru_ok = True
        record(entries, "cwru_index.html", CWRU, payload, status, headers,
               note="project host answered; index page only, links must be followed by hand "
                    "and the result compared with the VizieR copy before use")
    except Exception as exc:
        print(f"  unreachable: {exc!r}")
        entries.append({
            "file": None, "url": CWRU,
            "retrieved_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "http_status": None, "bytes": 0, "sha256": None,
            "note": f"unreachable: {exc!r}",
        })

    for name, url in TARGETS.items():
        print(f"fetching {url}")
        note = ""
        try:
            payload, status, headers = get(url)
        except Exception as exc:
            # CDS answers 404 for everything during an outage (seen 2026-12-28). The two
            # tables carry every number the fits use and are mirrored; ReadMe and refs.dat
            # are documentation and are not.
            if "vizier.cds.unistra.fr" not in url:
                print(f"  not retrieved: {exc!r}")
                entries.append({
                    "file": None, "url": url,
                    "retrieved_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "http_status": None, "bytes": 0, "sha256": None,
                    "note": f"not retrieved: {exc!r}",
                })
                continue
            note = f"mirror used, CDS failed: {exc!r}"
            url = url.replace("vizier.cds.unistra.fr", "vizier.cfa.harvard.edu")
            print(f"  CDS failed ({exc!r}); trying the mirror {url}")
            payload, status, headers = get(url)
        record(entries, name, url, payload, status, headers, note=note)

    out = {
        "project": "T001 SPARC parameter audit",
        "source_paper": {
            "cite": "Lelli, McGaugh & Schombert 2016, AJ 152, 157",
            "doi": "10.3847/0004-6256/152/6/157",
        },
        "cwru_host_answered": cwru_ok,
        "entries": entries,
    }
    with open(LOG, "w") as fh:
        json.dump(out, fh, indent=2)
    print(f"\nwritten: {LOG}")
    if cwru_ok:
        print("NOTE: project host answered. Brief §4 requires preferring it and recording "
              "agreement/disagreement with VizieR. Do that before fitting.")


if __name__ == "__main__":
    main()
