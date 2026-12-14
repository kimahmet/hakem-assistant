"""Grammar-constrained decoding: a grammar of the Hakem entries that can be appended to a document.

A language model sampling under this grammar (GBNF: llama.cpp, XGrammar in vLLM/SGLang,
llguidance) can only write entries that read and elaborate: the parentheses balance, every
symbol is declared with the right arity, every `vL` is bound, every `(ax NAME)` names an
axiom or earlier lemma of the right theory, an analogy has one obligation per axiom in order,
and every model table has exactly `B^k` values below `B`. What is left for the sampler is
content: whether the proof proves and the model is a counterexample. Hakem decides that.

The grammar is built per document, because names and arities are context: binder depth is
unrolled up to `max_depth` and model sizes up to `max_size`. Untrusted like everything here:
a wrong grammar can only waste samples, never cause an acceptance.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass

from .logic import Doc

KINDS = ("lemma", "analogy", "refute", "verdict", "morph")


@dataclass(frozen=True)
class Ref:
    name: str


class Grammar:
    """A context-free grammar: rule name -> alternatives; an alternative is a list of
    literals (str) and rule references (Ref). The start rule is `root`."""

    def __init__(self):
        self.rules: dict[str, list[list]] = {}

    def rule(self, name: str, alts: list[list]) -> Ref:
        if name not in self.rules:
            self.rules[name] = alts
        return Ref(name)

    def _heights(self) -> dict[str, float]:
        """Least derivation height of each rule (inf: derives no string)."""
        h = {n: float("inf") for n in self.rules}
        changed = True
        while changed:
            changed = False
            for n, alts in self.rules.items():
                for alt in alts:
                    v = 1 + max([h.get(x.name, float("inf")) for x in alt if isinstance(x, Ref)], default=0)
                    if v < h[n]:
                        h[n], changed = v, True
        return h

    def prune(self) -> "Grammar":
        """Drop rules that derive nothing and the alternatives that use them."""
        h = self._heights()
        live = {n for n, v in h.items() if v < float("inf")}
        self.rules = {n: [a for a in alts if all(x.name in live for x in a if isinstance(x, Ref))]
                      for n, alts in self.rules.items() if n in live}
        return self

    def gbnf(self) -> str:
        def item(x):
            return x.name if isinstance(x, Ref) else json.dumps(x)

        def alt(a):  # merge adjacent literals for readability
            out = []
            for x in a:
                if out and isinstance(x, str) and isinstance(out[-1], str):
                    out[-1] += x
                else:
                    out.append(x)
            return " ".join(item(x) for x in out)

        return "\n".join(f"{n} ::= " + " | ".join(alt(a) for a in alts) for n, alts in self.rules.items()) + "\n"

    def sample(self, rng: random.Random, budget: int = 10, start: str = "root") -> str:
        """A random string of the language (for tests): uniform choice, then shortest
        alternatives once the budget runs out."""
        h = self._heights()

        def height(a):
            return max([h[x.name] for x in a if isinstance(x, Ref)], default=0)

        def go(name, b):
            alts = self.rules[name]
            ok = [a for a in alts if height(a) <= b] or [min(alts, key=height)]
            return "".join(x if isinstance(x, str) else go(x.name, b - 1) for x in rng.choice(ok))

        return go(start, budget)


def _sep(items) -> list:
    """`x1 x2 …` as an alternative fragment: a space before each item."""
    out = []
    for x in items:
        out += [" ", x]
    return out


def entry_grammar(doc: Doc, name: str = "proposed", kinds=KINDS, theory: str | None = None,
                  max_depth: int = 4, max_size: int = 3, *, certificate_only: bool = False) -> Grammar:
    """Grammar of one entry `name` to append to `doc`.

    `kinds`: which entries (lemma, analogy, refute, verdict, morph). `theory`: restrict lemma
    and verdict to this theory, and analogy and refute to this source theory.
    """
    if not name or any(c.isspace() or c in "();" for c in name):
        raise ValueError(f"bad entry name {name!r}")
    g = Grammar()
    sig_id = {s: i for i, s in enumerate(doc.sigs)}
    thy_id = {t: i for i, t in enumerate(doc.theories)}

    num = g.rule("num", [])
    digit = g.rule("digit", [[str(i)] for i in range(10)])
    g.rules["num"] = [[digit], [digit, num]]
    bit = g.rule("bit", [["0"], ["1"]])

    def term(s, d, np):
        key = f"term-{sig_id[s]}-{d}-{np}"
        if key in g.rules:
            return Ref(key)
        g.rules[key] = alts = []
        alts += [[f"v{l}"] for l in range(d)] + [[f"p{j}"] for j in range(np)]
        for f, (k, _) in doc.sigs[s].fns.items():
            alts.append([f] if k == 0 else [f"({f}"] + _sep([term(s, d, np)] * k) + [")"])
        return Ref(key)

    def form(s, d, np):
        key = f"form-{sig_id[s]}-{d}-{np}"
        if key in g.rules:
            return Ref(key)
        g.rules[key] = alts = []
        F, T = Ref(key), term(s, d, np)
        alts += [["false"], ["(= ", T, " ", T, ")"], ["(not ", F, ")"]]
        alts += [[f"({c} ", F, " ", F, ")"] for c in ("imp", "and", "or")]
        if d < max_depth:
            alts += [[f"({q} ", form(s, d + 1, np), ")"] for q in ("all", "ex")]
        for r, (k, _) in doc.sigs[s].rels.items():
            alts.append([f"({r}"] + _sep([T] * k) + [")"])
        return F

    def proof(t, d):
        th = doc.theories[t]
        key = f"proof-{thy_id[t]}-{d}"
        if key in g.rules:
            return Ref(key)
        g.rules[key] = alts = []
        P, F, T = Ref(key), form(th.sig, d, 0), term(th.sig, d, 0)
        alts += [["(hyp ", num, ")"]] + [[f"(ax {n})"] for n, _ in th.context()]
        alts += [["(falsumE ", F, " ", P, ")"], ["(impI ", F, " ", P, ")"], ["(impE ", P, " ", P, ")"],
                 ["(andI ", P, " ", P, ")"], ["(andE1 ", P, ")"], ["(andE2 ", P, ")"],
                 ["(orI1 ", F, " ", P, ")"], ["(orI2 ", F, " ", P, ")"], ["(orE ", P, " ", P, " ", P, ")"],
                 ["(refl ", T, ")"], ["(em ", F, ")"]]
        if d < max_depth:
            F1, P1 = form(th.sig, d + 1, 0), proof(t, d + 1)
            alts += [["(allI ", P1, ")"], ["(exI (lam ", F1, ") ", T, " ", P, ")"],
                     ["(exE ", F, " ", P, " ", P1, ")"], ["(eqE (lam ", F1, ") ", P, " ", P, ")"]]
        return P

    def tables(s, b, only_normative=False):
        sig, out = doc.sigs[s], []
        val = g.rule(f"val-{b}", [[str(i)] for i in range(b)])
        for kind, syms, v in (("fn", sig.fns, val), ("rel", sig.rels, bit)):
            for n, (k, role) in syms.items():
                if not only_normative or role == "normative":
                    out += [" ", f"({kind} {n}"] + _sep([v] * b ** k) + [")"]
        return out

    def model(s, b):
        return g.rule(f"model-{sig_id[s]}-{b}", [[f"(model {b}"] + tables(s, b) + [")"]])

    def any_model(s):
        return g.rule(f"model-{sig_id[s]}", [[model(s, b)] for b in range(1, max_size + 1)])

    def src_ok(t):
        return theory is None or t == theory

    if certificate_only:
        if theory not in doc.theories or tuple(kinds) != ("lemma",):
            raise ValueError("a certificate grammar needs one lemma theory")
        g.rule("root", [[proof(theory, 0)]])
        return g.prune()

    root = []
    for t, th in doc.theories.items():
        if not src_ok(t):
            continue
        if "lemma" in kinds:
            root.append([f"(lemma {name} {t} ", form(th.sig, 0, 0), " ", proof(t, 0), ")"])
        if "verdict" in kinds:
            for b in range(1, max_size + 1):
                alt = g.rule(f"alt-{sig_id[th.sig]}-{b}", [["(alt"] + tables(th.sig, b, True) + [")"]])
                root.append([f"(verdict {name} {t} ", form(th.sig, 0, 0), " ", proof(t, 0), " ",
                             model(th.sig, b), " ", alt, ")"])
        for m, mo in doc.morphs.items():
            if mo.s1 != th.sig:
                continue
            for u, tu in doc.theories.items():
                if tu.sig != mo.s2:
                    continue
                if "analogy" in kinds:
                    obligs = [[" ", f"(oblig {a} ", proof(u, 0), ")"] for a, _ in th.axioms]
                    root.append([f"(analogy {name} {t} {u} {m} ", any_model(tu.sig)]
                                + [x for o in obligs for x in o] + [")"])
                if "refute" in kinds:
                    root.append([f"(refute {name} {t} {u} {m} ", form(th.sig, 0, 0), " ", proof(t, 0), " ",
                                 any_model(tu.sig), ")"])
    if "morph" in kinds:
        for s1, sig1 in doc.sigs.items():
            for s2 in doc.sigs:
                body = [x for f, (k, _) in sig1.fns.items() for x in (" ", f"(fn {f} ", term(s2, 0, k), ")")]
                body += [x for r, (k, _) in sig1.rels.items() for x in (" ", f"(rel {r} ", form(s2, 0, k), ")")]
                root.append([f"(morph {name} {s1} {s2}"] + body + [")"])
    g.rules = {"root": root, **g.rules}
    g.prune()
    if not g.rules.get("root"):
        raise ValueError("no entry of the requested kinds fits this document")
    return g
