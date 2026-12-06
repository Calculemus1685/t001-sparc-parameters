#!/usr/bin/env python
"""Record the exact software environment used for T001.

Writes results/env-YYYY-MM-DD.json. Every result file produced by this
project is expected to be reproducible under the environment recorded here.
"""
import datetime
import hashlib
import json
import os
import platform
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "results")


def main():
    import astropy
    import matplotlib
    import numpy
    import pandas
    import scipy

    info = {
        "recorded_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "python_executable": sys.executable,
        "python_version": sys.version,
        "platform": platform.platform(),
        "packages": {
            "numpy": numpy.__version__,
            "scipy": scipy.__version__,
            "matplotlib": matplotlib.__version__,
            "pandas": pandas.__version__,
            "astropy": astropy.__version__,
        },
    }
    try:
        info["pdflatex"] = subprocess.run(
            ["pdflatex", "--version"], capture_output=True, text=True, timeout=30
        ).stdout.splitlines()[0]
    except Exception as exc:  # pragma: no cover
        info["pdflatex"] = f"unavailable: {exc}"

    # Hash every script in code/ so a rerun can be tied to exact source.
    scripts = {}
    for name in sorted(os.listdir(HERE)):
        if name.endswith(".py"):
            with open(os.path.join(HERE, name), "rb") as fh:
                scripts[name] = hashlib.sha256(fh.read()).hexdigest()
    info["code_sha256"] = scripts

    os.makedirs(OUT, exist_ok=True)
    stamp = datetime.date.today().isoformat()
    # The brief names env/check_env.py as the source of results/env-YYYY-MM-DD.json,
    # and that script exists at the project root (DISCREPANCIES.md D16 -- resolved). It is
    # run separately and owns that filename. This local script adds only the SHA-256
    # manifest of code/, which the shared one does not record, so it writes elsewhere and
    # the two no longer collide.
    path = os.path.join(OUT, f"code-manifest-{stamp}.json")
    with open(path, "w") as fh:
        json.dump(info, fh, indent=2)
    print(json.dumps(info, indent=2))
    print(f"\nwritten: {path}")


if __name__ == "__main__":
    main()
