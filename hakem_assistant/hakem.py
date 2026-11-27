"""Bridge to the referee: the only place a verdict comes from.

The assistant never decides. It writes a document, runs `hakem json` on it, and reports
Hakem's verdict. Set HAKEM_BIN to the `hakem` executable (built in the hakem repository
with `lake build hakem`); by default we look next to this repository.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import tempfile


def hakem_bin() -> str:
    env = os.environ.get("HAKEM_BIN")
    if env:
        return env
    here = pathlib.Path(__file__).resolve().parents[2]
    for cand in (here / "hakem" / ".lake/build/bin/hakem",):
        if cand.exists():
            return str(cand)
    raise FileNotFoundError("set HAKEM_BIN to the hakem executable")


def judge(text: str) -> dict:
    """Hakem's verdict on a document text (one-line JSON from `hakem json`)."""
    with tempfile.NamedTemporaryFile("w", suffix=".hkm", delete=False) as f:
        f.write(text)
        path = f.name
    try:
        r = subprocess.run([hakem_bin(), "json", path], capture_output=True, text=True)
        out = r.stdout.strip().splitlines()
        return json.loads(out[-1]) if out else {"status": "error", "stderr": r.stderr[-500:]}
    finally:
        os.unlink(path)
