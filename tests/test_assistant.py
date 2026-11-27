"""Unit tests (no Hakem needed) and integration tests (run when HAKEM_BIN is available)."""
import os
import unittest

from hakem_assistant.logic import form_of, parse_doc, show_form, translate
from hakem_assistant.models import Model, find_model, holds
from hakem_assistant.prover import Prover, show_proof
from hakem_assistant.sexp import read, show

DOC = """(hakem 1)
(sig s (fn f 1 empirical) (rel R 2 definitional))
(theory T s (ax sym (all (all (imp (R v0 v1) (R v1 v0))))))
"""


class Unit(unittest.TestCase):
    def test_sexp_roundtrip(self):
        x = read("(a (b c) ; comment\n d)")
        self.assertEqual(show(x[0]), "(a (b c) d)")

    def test_formula_roundtrip(self):
        s = "(all (all (imp (R v0 v1) (R v1 v0))))"
        self.assertEqual(show_form(form_of(read(s)[0]), 0, {}), s)

    def test_model_eval(self):
        f = form_of(read("(all (all (imp (R v0 v1) (R v1 v0))))")[0])
        self.assertTrue(holds(f, Model(2, {}, {"R": [1, 0, 0, 1]})))
        self.assertFalse(holds(f, Model(2, {}, {"R": [0, 1, 0, 0]})))

    def test_find_model(self):
        d = parse_doc(DOC)
        M = find_model(d.sigs["s"], [f for _, f in d.theories["T"].axioms],
                       extra=form_of(read("(ex (ex (R v0 v1)))")[0]))
        self.assertIsNotNone(M)

    def test_prover_simple(self):
        d = parse_doc(DOC)
        goal = form_of(read("(all (all (imp (R v0 v1) (R v1 v0))))")[0])
        self.assertIsNotNone(Prover(d.theories["T"].context()).prove(goal))


@unittest.skipUnless(os.environ.get("HAKEM_BIN"), "HAKEM_BIN not set")
class Integration(unittest.TestCase):
    def test_bench(self):
        from hakem_assistant.bench import run
        rows = run(os.path.join(os.path.dirname(__file__), "..", "examples", "bench.json"))
        self.assertTrue(all(r["status"] in ("solved", "unsolved") for r in rows))
        self.assertGreaterEqual(sum(r["status"] == "solved" for r in rows), 5)


if __name__ == "__main__":
    unittest.main()
