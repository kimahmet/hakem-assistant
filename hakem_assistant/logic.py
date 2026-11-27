"""First-order formulas with named variables, converted from and to Hakem's surface syntax.

Hakem writes bound variables by binder *level* (`vL`) and glossary parameters as `pJ`.
Internally we give every binder a unique name, which makes substitution capture-free,
and we print levels back from the binder stack.

Terms:    ("var", name) | ("param", j) | ("app", f, [terms]) | ("meta", i)
Formulas: ("false",) | ("eq", t, u) | ("rel", r, [terms]) | ("not", A) | ("imp", A, B)
          | ("and", A, B) | ("or", A, B) | ("all", x, A) | ("ex", x, A)
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from .sexp import read

_fresh = itertools.count()


def fresh(prefix: str = "x") -> str:
    return f"{prefix}#{next(_fresh)}"


def _var_level(atom: str, letter: str):
    if len(atom) > 1 and atom[0] == letter and atom[1:].isdigit():
        return int(atom[1:])
    return None


# ---------- surface → named ----------

def term_of(sx, names: list[str]):
    """`names[L]` is the unique name of the binder at level `L`."""
    if isinstance(sx, str):
        lv = _var_level(sx, "v")
        if lv is not None:
            if lv >= len(names):
                raise ValueError(f"unbound variable {sx}")
            return ("var", names[lv])
        pj = _var_level(sx, "p")
        if pj is not None:
            return ("param", pj)
        return ("app", sx, [])
    if not sx or not isinstance(sx[0], str):
        raise ValueError(f"bad term {sx}")
    return ("app", sx[0], [term_of(a, names) for a in sx[1:]])


def form_of(sx, names: list[str] | None = None):
    names = names if names is not None else []
    if sx == "false":
        return ("false",)
    if not isinstance(sx, list) or not sx:
        raise ValueError(f"bad formula {sx}")
    h = sx[0]
    if h == "=":
        return ("eq", term_of(sx[1], names), term_of(sx[2], names))
    if h == "not":
        return ("not", form_of(sx[1], names))
    if h in ("imp", "and", "or"):
        return (h, form_of(sx[1], names), form_of(sx[2], names))
    if h in ("all", "ex"):
        x = fresh()
        return (h, x, form_of(sx[1], names + [x]))
    return ("rel", h, [term_of(a, names) for a in sx[1:]])


# ---------- named → surface ----------

def show_term(t, levels: dict) -> str:
    k = t[0]
    if k == "var":
        return f"v{levels[t[1]]}"
    if k == "param":
        return f"p{t[1]}"
    if k == "app":
        return t[1] if not t[2] else "(" + " ".join([t[1]] + [show_term(a, levels) for a in t[2]]) + ")"
    raise ValueError(f"cannot print {t}")


def show_form(f, depth: int, levels: dict) -> str:
    k = f[0]
    if k == "false":
        return "false"
    if k == "eq":
        return f"(= {show_term(f[1], levels)} {show_term(f[2], levels)})"
    if k == "rel":
        return "(" + " ".join([f[1]] + [show_term(a, levels) for a in f[2]]) + ")"
    if k == "not":
        return f"(not {show_form(f[1], depth, levels)})"
    if k in ("imp", "and", "or"):
        return f"({k} {show_form(f[1], depth, levels)} {show_form(f[2], depth, levels)})"
    if k in ("all", "ex"):
        return f"({k} {show_form(f[2], depth + 1, {**levels, f[1]: depth})})"
    raise ValueError(f"cannot print {f}")


# ---------- substitution ----------

def subst_term(t, s: dict):
    k = t[0]
    if k in ("var", "meta") and (k, t[1]) in s:
        return s[(k, t[1])]
    if k == "param" and ("param", t[1]) in s:
        return s[("param", t[1])]
    if k == "app":
        return ("app", t[1], [subst_term(a, s) for a in t[2]])
    return t


def subst(f, s: dict):
    k = f[0]
    if k == "false":
        return f
    if k == "eq":
        return ("eq", subst_term(f[1], s), subst_term(f[2], s))
    if k == "rel":
        return ("rel", f[1], [subst_term(a, s) for a in f[2]])
    if k == "not":
        return ("not", subst(f[1], s))
    if k in ("imp", "and", "or"):
        return (k, subst(f[1], s), subst(f[2], s))
    if k in ("all", "ex"):
        return (k, f[1], subst(f[2], s))
    raise ValueError(f)


def rename_bound(f):
    """Fresh names for every binder (keeps names unique after copying a template)."""
    k = f[0]
    if k in ("all", "ex"):
        x = fresh()
        return (k, x, rename_bound(subst(f[2], {("var", f[1]): ("var", x)})))
    if k in ("imp", "and", "or"):
        return (k, rename_bound(f[1]), rename_bound(f[2]))
    if k == "not":
        return ("not", rename_bound(f[1]))
    return f


# ---------- documents ----------

@dataclass
class Sig:
    name: str
    fns: dict  # name -> (arity, role)
    rels: dict


@dataclass
class Theory:
    name: str
    sig: str
    axioms: list  # [(name, formula)]
    lemmas: list = field(default_factory=list)  # [(name, formula)] proved earlier in the document

    def context(self):
        return self.axioms + self.lemmas


@dataclass
class Morph:
    name: str
    s1: str
    s2: str
    fns: dict  # source fn name -> term template (params pJ)
    rels: dict  # source rel name -> formula template


@dataclass
class Doc:
    text: str
    sigs: dict = field(default_factory=dict)
    theories: dict = field(default_factory=dict)
    morphs: dict = field(default_factory=dict)


def parse_doc(text: str) -> Doc:
    """Read the definitions of a Hakem document (claims' certificates are ignored)."""
    sx = read(text)
    if not sx or sx[0] != ["hakem", "1"]:
        raise ValueError("missing (hakem 1) header")
    d = Doc(text)
    for e in sx[1:]:
        h = e[0]
        if h == "sig":
            fns, rels = {}, {}
            for s in e[2:]:
                (fns if s[0] == "fn" else rels)[s[1]] = (int(s[2]), s[3])
            d.sigs[e[1]] = Sig(e[1], fns, rels)
        elif h == "theory":
            d.theories[e[1]] = Theory(e[1], e[2], [(a[1], form_of(a[2])) for a in e[3:]])
        elif h == "lemma":
            d.theories[e[2]].lemmas.append((e[1], form_of(e[3])))
        elif h == "morph":
            fns, rels = {}, {}
            for m in e[4:]:
                if m[0] == "fn":
                    fns[m[1]] = term_of(m[2], [])
                else:
                    rels[m[1]] = m[2]  # parsed per use, with fresh binder names
            d.morphs[e[1]] = Morph(e[1], e[2], e[3], fns, rels)
    return d


def translate_term(t, m: Morph):
    if t[0] == "app":
        args = [translate_term(a, m) for a in t[2]]
        return subst_term(m.fns[t[1]], {("param", j): a for j, a in enumerate(args)})
    return t


def translate(f, m: Morph):
    """The glossary applied to a formula (Hakem's `SigMorph.trF`)."""
    k = f[0]
    if k == "false":
        return f
    if k == "eq":
        return ("eq", translate_term(f[1], m), translate_term(f[2], m))
    if k == "rel":
        args = [translate_term(a, m) for a in f[2]]
        tmpl = form_of(m.rels[f[1]], [])
        return subst(tmpl, {("param", j): a for j, a in enumerate(args)})
    if k == "not":
        return ("not", translate(f[1], m))
    if k in ("imp", "and", "or"):
        return (k, translate(f[1], m), translate(f[2], m))
    if k in ("all", "ex"):
        return (k, f[1], translate(f[2], m))
    raise ValueError(f)
