"""Assistant tasks: each proposes a Hakem entry and asks Hakem for the verdict."""
from __future__ import annotations

import time
from dataclasses import dataclass

from .logic import Doc, form_of, parse_doc, show_form, translate
from .models import find_model
from .prover import Prover, show_proof
from .hakem import judge
from .sexp import read, show
from .backends import Backend, Classic


@dataclass
class Result:
    task: str
    proposal: str | None  # the entry the assistant wrote, or None if it found nothing
    verdict: dict | None  # Hakem's verdict on the document extended with the proposal
    seconds: float

    @property
    def accepted(self) -> bool:
        return bool(self.verdict) and self.verdict.get("status") == "accepted"


def _with(doc: Doc, entry: str) -> str:
    return doc.text.rstrip() + "\n\n; --- proposed by hakem-assistant ---\n" + entry + "\n"


def prove_lemma(doc: Doc, name: str, theory: str, goal_sexp: str, *, backend: Backend | None = None) -> Result:
    """Search a proof of `goal` in `theory`; propose `(lemma …)`."""
    t0 = time.time()
    if not name or any(c.isspace() or c in "();" for c in name):
        raise ValueError("invalid lemma name")
    if theory not in doc.theories:
        raise ValueError("unknown theory")
    goal_expr, = read(goal_sexp)
    goal = form_of(goal_expr)
    statement = show_form(goal, 0, {})
    proof = (backend if backend is not None else Classic()).propose(doc, theory, goal)
    if proof is None:
        return Result(f"lemma {name}", None, None, time.time() - t0)
    # A proposer can fill one proof slot only. Re-serialize before composing the document.
    try:
        cert, = read(proof)
        if not isinstance(cert, list) or not cert:
            raise ValueError("not a proof term")
        term = show(cert)
    except (ValueError, RecursionError):
        return Result(f"lemma {name}", proof, None, time.time() - t0)
    entry = f"(lemma {name} {theory}\n  {statement}\n  {term})"
    return Result(f"lemma {name}", entry, judge(_with(doc, entry)), time.time() - t0)


def judge_glossary(doc: Doc, name: str, a: str, b: str, morph: str, **search) -> Result:
    """Is glossary `morph` an analogy from `a` to `b`, or a metaphor?

    1. Try to prove every translated axiom of `a` in `b`, and find a finite model of `b`:
       propose `(analogy …)`.
    2. Otherwise search a finite model of `b` in which some translated axiom of `a` fails:
       propose `(refute …)` with that axiom as the law.
    """
    t0 = time.time()
    A, B, m = doc.theories[a], doc.theories[b], doc.morphs[morph]
    sigB = doc.sigs[B.sig]
    axB = [f for _, f in B.axioms]
    prover = Prover(B.context())
    obligs = []
    for ax_name, ax in A.axioms:
        p = prover.prove(translate(ax, m))
        if p is None:
            break
        obligs.append(f"(oblig {ax_name} {show_proof(p)})")
    if len(obligs) == len(A.axioms):
        M = find_model(sigB, axB, **search)
        if M is not None:
            entry = f"(analogy {name} {a} {b} {morph}\n  {M.sexp()}\n  " + "\n  ".join(obligs) + ")"
            return Result(f"analogy {name}", entry, judge(_with(doc, entry)), time.time() - t0)
    for ax_name, ax in A.axioms:
        M = find_model(sigB, axB, extra=("not", translate(ax, m)), **search)
        if M is not None:
            entry = (f"(refute {name} {a} {b} {morph}\n  {show_form(ax, 0, {})}\n  (ax {ax_name})\n"
                     f"  {M.sexp()})")
            return Result(f"refute {name}", entry, judge(_with(doc, entry)), time.time() - t0)
    return Result(f"glossary {name}", None, None, time.time() - t0)


def strip_claims(text: str) -> str:
    """The definitions of a document without its claims (for re-deriving them)."""
    keep = [e for e in read(text) if e[0] in ("hakem", "sig", "theory", "morph")]
    return "\n".join(show(e) for e in keep) + "\n"
