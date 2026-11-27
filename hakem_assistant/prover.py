"""Goal-directed proof search for Hakem's natural deduction.

Untrusted: it only proposes proof terms; Hakem's checker decides.

Strategy (classical, no learning yet — the baseline the ML provers must beat):
  * goals ∀ / → / ∧ / ¬: introduction rules;
  * atomic goals: a matching hypothesis or axiom; reflexivity; backward chaining through
    hypotheses of the form ∀x̄. A1 → … → An → C, by first-order unification of C with the
    goal; case split on a disjunctive hypothesis (∨-elimination);
  * ∨ goals: ∨-introduction.
Not yet: ∃, equality rewriting (eqE), excluded middle, and instantiation of variables that
do not occur in the conclusion.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

from .logic import fresh, show_form, show_term, subst

_ids = itertools.count()


@dataclass(eq=False)
class Hyp:
    formula: tuple
    name: str | None = None  # global axiom/lemma name, or None for a local hypothesis
    uid: int = 0

    def __post_init__(self):
        self.uid = next(_ids)


# ---------- unification ----------

def _walk(t, s):
    while t[0] == "meta" and t[1] in s:
        t = s[t[1]]
    return t


def _occurs(i, t, s):
    t = _walk(t, s)
    if t[0] == "meta":
        return t[1] == i
    if t[0] == "app":
        return any(_occurs(i, a, s) for a in t[2])
    return False


def unify_term(a, b, s):
    a, b = _walk(a, s), _walk(b, s)
    if a == b:
        return s
    if a[0] == "meta":
        return None if _occurs(a[1], b, s) else {**s, a[1]: b}
    if b[0] == "meta":
        return unify_term(b, a, s)
    if a[0] == "app" and b[0] == "app" and a[1] == b[1] and len(a[2]) == len(b[2]):
        for x, y in zip(a[2], b[2]):
            s = unify_term(x, y, s)
            if s is None:
                return None
        return s
    return None


def unify(f, g, s):
    if f[0] != g[0]:
        return None
    k = f[0]
    if k == "false":
        return s
    if k == "eq":
        s = unify_term(f[1], g[1], s)
        return None if s is None else unify_term(f[2], g[2], s)
    if k == "rel":
        if f[1] != g[1] or len(f[2]) != len(g[2]):
            return None
        for x, y in zip(f[2], g[2]):
            s = unify_term(x, y, s)
            if s is None:
                return None
        return s
    if k == "not":
        return unify(f[1], g[1], s)
    if k in ("imp", "and", "or"):
        s = unify(f[1], g[1], s)
        return None if s is None else unify(f[2], g[2], s)
    return None  # no unification under binders (not needed by backchaining on atoms)


def resolve(t, s):
    t = _walk(t, s)
    if t[0] == "app":
        return ("app", t[1], [resolve(a, s) for a in t[2]])
    return t


def has_meta(t):
    return t[0] == "meta" or (t[0] == "app" and any(has_meta(a) for a in t[2]))


# ---------- search ----------

class Prover:
    def __init__(self, globals_: list[tuple[str, tuple]], max_depth: int = 12):
        self.globals = [Hyp(f, name) for name, f in globals_]
        self.max_depth = max_depth

    def prove(self, goal):
        """A proof term (internal form) of a closed goal, or None."""
        return self._prove(goal, [], frozenset(), self.max_depth)

    def _prove(self, goal, locals_, split, fuel):
        if fuel <= 0:
            return None
        k = goal[0]
        if k == "all":
            e = fresh("e")
            sub = self._prove(subst(goal[2], {("var", goal[1]): ("var", e)}), locals_, split, fuel - 1)
            return None if sub is None else ("allI", e, sub)
        if k in ("imp", "not"):
            a, b = (goal[1], goal[2]) if k == "imp" else (goal[1], ("false",))
            h = Hyp(a)
            sub = self._prove(b, locals_ + [h], split, fuel - 1)
            return None if sub is None else ("impI", a, h, sub)
        if k == "and":
            p = self._prove(goal[1], locals_, split, fuel - 1)
            q = p and self._prove(goal[2], locals_, split, fuel - 1)
            return None if not q else ("andI", p, q)
        # atomic, ∨ or ⊥ goals
        for h in reversed(locals_ + self.globals):
            if h.formula == goal:
                return ("ref", h)
        if k == "eq" and goal[1] == goal[2]:
            return ("refl", goal[1])
        for h in reversed(locals_ + self.globals):
            p = self._backchain(h, goal, locals_, split, fuel)
            if p is not None:
                return p
        for h in reversed(locals_):
            if h.formula[0] == "or" and h.uid not in split:
                ha, hb = Hyp(h.formula[1]), Hyp(h.formula[2])
                q = self._prove(goal, locals_ + [ha], split | {h.uid}, fuel - 1)
                r = q and self._prove(goal, locals_ + [hb], split | {h.uid}, fuel - 1)
                if r:
                    return ("orE", h, ha, q, hb, r)
        if k == "or":
            p = self._prove(goal[1], locals_, split, fuel - 1)
            if p:
                return ("orI1", goal[2], p)
            p = self._prove(goal[2], locals_, split, fuel - 1)
            if p:
                return ("orI2", goal[1], p)
        return None

    def _backchain(self, h, goal, locals_, split, fuel):
        f, metas = h.formula, []
        while f[0] == "all":
            m = ("meta", fresh("m"))
            metas.append(m)
            f = subst(f[2], {("var", f[1]): m})
        premises = []
        while f[0] == "imp":
            premises.append(f[1])
            f = f[2]
        if not premises and not metas:
            return None  # direct matches are handled by the caller
        s = unify(f, goal, {})
        if s is None:
            return None
        terms = [resolve(m, s) for m in metas]
        if any(has_meta(t) for t in terms):
            return None
        inst = {("meta", m[1]): t for m, t in zip(metas, terms)}
        proof = ("ref", h)
        for t in terms:
            proof = ("allE", t, proof)
        for a in premises:
            pa = self._prove(subst(a, inst), locals_, split, fuel - 1)
            if pa is None:
                return None
            proof = ("impE", proof, pa)
        return proof


# ---------- printing to Hakem surface syntax ----------

def show_proof(p, depth: int = 0, levels: dict | None = None, stack: list | None = None) -> str:
    """Print a proof term. `stack`: local hypotheses, most recent last."""
    levels, stack = levels or {}, stack or []
    k = p[0]
    if k == "ref":
        h = p[1]
        if h.name is not None:
            return f"(ax {h.name})"
        return f"(hyp {len(stack) - 1 - stack.index(h)})"
    if k == "allI":
        return f"(allI {show_proof(p[2], depth + 1, {**levels, p[1]: depth}, stack)})"
    if k == "impI":
        _, a, h, sub = p
        return f"(impI {show_form(a, depth, levels)} {show_proof(sub, depth, levels, stack + [h])})"
    if k == "andI":
        return f"(andI {show_proof(p[1], depth, levels, stack)} {show_proof(p[2], depth, levels, stack)})"
    if k == "allE":
        return f"(allE {show_term(p[1], levels)} {show_proof(p[2], depth, levels, stack)})"
    if k == "impE":
        return f"(impE {show_proof(p[1], depth, levels, stack)} {show_proof(p[2], depth, levels, stack)})"
    if k == "orE":
        _, h, ha, q, hb, r = p
        return (f"(orE {show_proof(('ref', h), depth, levels, stack)} "
                f"{show_proof(q, depth, levels, stack + [ha])} {show_proof(r, depth, levels, stack + [hb])})")
    if k == "orI1":
        return f"(orI1 {show_form(p[1], depth, levels)} {show_proof(p[2], depth, levels, stack)})"
    if k == "orI2":
        return f"(orI2 {show_form(p[1], depth, levels)} {show_proof(p[2], depth, levels, stack)})"
    if k == "refl":
        return f"(refl {show_term(p[1], levels)})"
    raise ValueError(p)
