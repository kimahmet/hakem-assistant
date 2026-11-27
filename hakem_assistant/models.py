"""Finite models: evaluation and search.

A model has carrier {0..n-1} and one table per symbol, laid out as in Hakem:
the argument vector (a0, a1, ...) is at position a0 + n*a1 + n^2*a2 + ...
Search is plain enumeration under a budget; a SAT encoding is the planned upgrade.
"""
from __future__ import annotations

import itertools
import random
from dataclasses import dataclass

from .logic import Sig


@dataclass
class Model:
    n: int
    fns: dict  # name -> list[int]
    rels: dict  # name -> list[int] (0/1)

    def sexp(self) -> str:
        parts = [f"(model {self.n}"]
        parts += [f"(fn {k} {' '.join(map(str, v))})" for k, v in self.fns.items()]
        parts += [f"(rel {k} {' '.join(map(str, v))})" for k, v in self.rels.items()]
        return " ".join(parts) + ")"


def _index(args, n):
    return sum(a * n**i for i, a in enumerate(args))


def eval_term(t, M: Model, env: dict) -> int:
    k = t[0]
    if k == "var":
        return env[t[1]]
    if k == "app":
        tbl = M.fns.get(t[1], [])
        i = _index([eval_term(a, M, env) for a in t[2]], M.n)
        return (tbl[i] if i < len(tbl) else 0) % M.n
    raise ValueError(f"cannot evaluate {t}")


def holds(f, M: Model, env: dict | None = None) -> bool:
    env = env or {}
    k = f[0]
    if k == "false":
        return False
    if k == "eq":
        return eval_term(f[1], M, env) == eval_term(f[2], M, env)
    if k == "rel":
        tbl = M.rels.get(f[1], [])
        i = _index([eval_term(a, M, env) for a in f[2]], M.n)
        return (tbl[i] if i < len(tbl) else 0) != 0
    if k == "not":
        return not holds(f[1], M, env)
    if k == "imp":
        return (not holds(f[1], M, env)) or holds(f[2], M, env)
    if k == "and":
        return holds(f[1], M, env) and holds(f[2], M, env)
    if k == "or":
        return holds(f[1], M, env) or holds(f[2], M, env)
    if k == "all":
        return all(holds(f[2], M, {**env, f[1]: d}) for d in range(M.n))
    if k == "ex":
        return any(holds(f[2], M, {**env, f[1]: d}) for d in range(M.n))
    raise ValueError(f)


def _tables(sig: Sig, n: int):
    """All table assignments, one symbol at a time."""
    slots = [("fn", k, n ** a, n) for k, (a, _) in sig.fns.items()] + \
            [("rel", k, n ** a, 2) for k, (a, _) in sig.rels.items()]
    choices = [itertools.product(range(vals), repeat=size) for (_, _, size, vals) in slots]
    for combo in itertools.product(*choices):
        fns, rels = {}, {}
        for (kind, name, _, _), tbl in zip(slots, combo):
            (fns if kind == "fn" else rels)[name] = list(tbl)
        yield Model(n, fns, rels)


def _space(sig: Sig, n: int) -> int:
    s = 1
    for a, _ in sig.fns.values():
        s *= n ** (n ** a)
    for a, _ in sig.rels.values():
        s *= 2 ** (n ** a)
    return s


def _random_model(sig: Sig, n: int, rng: random.Random) -> Model:
    return Model(n, {k: [rng.randrange(n) for _ in range(n ** a)] for k, (a, _) in sig.fns.items()},
                 {k: [rng.randrange(2) for _ in range(n ** a)] for k, (a, _) in sig.rels.items()})


def find_model(sig: Sig, axioms: list, extra=None, max_size: int = 3, budget: int = 200_000,
               seed: int = 0) -> Model | None:
    """A model of `axioms` (closed formulas) in which `extra` (if given) holds.
    Exhaustive when the space fits the budget, random sampling otherwise."""
    rng = random.Random(seed)
    want = axioms + ([extra] if extra is not None else [])
    for n in range(1, max_size + 1):
        space = _space(sig, n)
        candidates = _tables(sig, n) if space <= budget else (
            _random_model(sig, n, rng) for _ in range(budget))
        for M in candidates:
            if all(holds(f, M) for f in want):
                return M
    return None
