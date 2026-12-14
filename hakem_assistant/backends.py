"""Certificate producers. A backend never supplies the lemma statement or verdict."""
from __future__ import annotations

from dataclasses import dataclass
from http.client import HTTPConnection
import json
from typing import Protocol

from .grammar import entry_grammar
from .logic import Doc, show_form
from .prover import Prover, show_proof


class Backend(Protocol):
    def propose(self, doc: Doc, theory: str, goal: tuple) -> str | None: ...


class Classic:
    def propose(self, doc: Doc, theory: str, goal: tuple) -> str | None:
        proof = Prover(doc.theories[theory].context()).prove(goal)
        return None if proof is None else show_proof(proof)


class Axiom:
    """A cheap baseline that only recognizes a matching premise."""
    def propose(self, doc: Doc, theory: str, goal: tuple) -> str | None:
        target = show_form(goal, 0, {})
        for name, premise in doc.theories[theory].context():
            if show_form(premise, 0, {}) == target:
                return f"(ax {name})"
        return None


@dataclass(frozen=True)
class LocalLlama:
    """Opt-in llama.cpp completion on loopback. No credentials or hosted endpoint."""
    port: int = 18081

    def propose(self, doc: Doc, theory: str, goal: tuple) -> str | None:
        grammar = entry_grammar(doc, kinds=("lemma",), theory=theory, certificate_only=True)
        prompt = (doc.text + "\n; Give a single Hakem proof term for this fixed goal.\n"
                  + f"(lemma target {theory} {show_form(goal, 0, {})} ")
        request = json.dumps({"prompt": prompt, "grammar": grammar.gbnf(),
                              "n_predict": 192, "temperature": 0, "seed": 0})
        conn = HTTPConnection("127.0.0.1", self.port, timeout=120)
        try:
            conn.request("POST", "/completion", request, {"Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError(f"local llama.cpp returned HTTP {response.status}")
            return json.loads(response.read())["content"]
        finally:
            conn.close()


BACKENDS = {"classic": Classic, "axiom": Axiom, "llama": LocalLlama}
