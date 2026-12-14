"""Local, separate Hakem certificate and Lean tactic checks. No proof is trusted."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import time

from .assist import prove_lemma, strip_claims
from .backends import BACKENDS
from .bench import run
from .hakem import judge
from .logic import parse_doc
from .sexp import read, show


def documents(root, backend):
    """Keep negative controls distinct from attempts to repair a missing proof."""
    for folder in ("corpus", "corpus-bad"):
        files = sorted((root / folder).glob("*.hkm"))
        if not files:
            raise FileNotFoundError(root / folder)
        for path in files:
            text = path.read_text()
            start = time.perf_counter()
            verdict = judge(text)
            status = verdict.get("status")
            if status not in ("accepted", "rejected"):
                raise RuntimeError(f"{path.name}: checker returned {status}")
            if (status == "accepted") != (folder == "corpus"):
                raise AssertionError(f"unexpected control result for {path.name}")
            yield ("control", path.name, status, time.perf_counter() - start)
            for entry in read(text):
                if entry[0] != "lemma":
                    continue
                _, name, theory, target, _ = entry
                result = prove_lemma(parse_doc(strip_claims(text)), name, theory, show(target), backend=backend)
                if result.proposal is None:
                    status = "no proposal"
                elif not result.verdict:
                    status = "invalid output"
                else:
                    status = result.verdict["status"]
                yield ("lemma hole", f"{path.name}/{name}", status, result.seconds)


def lean_holes(project):
    """Two fixed exercises cut from the source, before the original proofs.
    Use only a pre-declared tactic portfolio. Never run model-produced Lean code.
    """
    source = (project / "ForecastFormal/Symmetry.lean").read_text()
    prefix, rest = source.split("theorem relabel_mono ", 1)
    for name, chunk, preamble in [
        ("relabel_mono", rest, ""),
        ("relabel_inv", rest.split("theorem relabel_inv ", 1)[1], "omit [CompleteLattice S] in\n"),
    ]:
        statement, marker, _ = chunk.partition(" :=\n" if name == "relabel_mono" else " := by\n")
        if not marker:
            raise ValueError("Symmetry.lean exercise changed")
        # The prefix is real source. No imports of the original theorem or its proof.
        target = prefix + preamble + "theorem " + name + " " + statement + " := by\n"
        tactics = ["simp [relabel]", "intro a b h i; apply h", "funext i; simp [relabel, Equiv.Perm.inv_def]"]
        for tactic in tactics:
            text = target + "  " + tactic + "\n#print axioms " + name + "\nend Names\nend Topkis\n"
            start = time.perf_counter()
            proc = subprocess.run(["lake", "env", "lean", "--stdin"], input=text, cwd=project,
                                  capture_output=True, text=True, timeout=180)
            out = proc.stdout + proc.stderr
            if proc.returncode and "error" not in out:
                raise RuntimeError(out[-700:])
            # Infrastructure or prefix failures are not tactic rejections.
            if proc.returncode and not any(
                f":{line}:" in out for line in (target.count("\n"), target.count("\n")+1)
            ):
                raise RuntimeError(out[-700:])
            ok = proc.returncode == 0 and "sorryAx" not in out and name in out
            yield ("Lean", f"{name} / {tactic}", "accepted" if ok else "rejected", time.perf_counter()-start)
            if ok:
                break


def summarize(checker, rows):
    counts = {k: sum(r[2] == k for r in rows) for k in ("accepted", "rejected", "no proposal", "invalid output")}
    if sum(counts.values()) != len(rows):
        raise RuntimeError(f"unexpected checker result: {rows}")
    print(f"| {checker} | {counts['accepted']+counts['rejected']} | {counts['accepted']} | "
          f"{counts['rejected']} | {counts['no proposal']} | {counts['invalid output']} | "
          f"{sum(r[3] for r in rows):.3f} |")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hakem", type=Path, default=Path("../hakem"))
    parser.add_argument("--forecast", type=Path)
    parser.add_argument("--llama", action="store_true", help="also use a running loopback llama.cpp")
    args = parser.parse_args()
    if "HAKEM_BIN" not in os.environ:
        os.environ["HAKEM_BIN"] = str((args.hakem / ".lake/build/bin/hakem").resolve())
    print("| checker / task | submitted | accepted | rejected | missing | invalid | seconds |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for name in ["classic", "axiom"] + (["llama"] if args.llama else []):
        backend = BACKENDS[name]()
        rows = list(documents(args.hakem, backend))
        if name == "classic":
            summarize("Hakem / original controls", [r for r in rows if r[0] == "control"])
        summarize("Hakem / masked lemmas / " + name, [r for r in rows if r[0] == "lemma hole"])
        kinds = {"solved":"accepted", "rejected":"rejected", "unsolved":"no proposal",
                 "invalid-output":"invalid output"}
        results = run("examples/bench.json", backend=backend)
        summarize("Hakem-Bench / " + name, [
            (r["kind"], r["task"], kinds[r["status"]], r["seconds"]) for r in results])
    if args.forecast:
        rows = list(lean_holes(args.forecast))
        summarize("Lean / ForecastFormal / fixed tactics", rows)
        for _, label, status, elapsed in rows:
            print(f"\n- {label} → {status} ({elapsed:.3f} s)")


if __name__ == "__main__":
    main()
