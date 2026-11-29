"""Unit tests (no Hakem needed) and integration tests (run when HAKEM_BIN is available)."""
import importlib.util
import os
import random
import unittest

from hakem_assistant.grammar import entry_grammar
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

    def test_grammar_samples_read(self):
        g = entry_grammar(parse_doc(DOC))
        rng = random.Random(0)
        for _ in range(50):
            e = read(g.sample(rng))
            self.assertEqual(len(e), 1)
            self.assertEqual(e[0][1], "proposed")

    def test_grammar_rejects_bad_name(self):
        with self.assertRaises(ValueError):
            entry_grammar(parse_doc(DOC), name="two words")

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


EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def _grammar_cases(n=40):
    """(document text, sampled entry) pairs from every example document."""
    rng = random.Random(0)
    for f in ("conservation.hkm", "policy.hkm", "orders.hkm"):
        text = open(os.path.join(EXAMPLES, f)).read()
        g = entry_grammar(parse_doc(text))
        for _ in range(n):
            yield text, g, g.sample(rng, budget=9)


@unittest.skipUnless(os.environ.get("HAKEM_BIN"), "HAKEM_BIN not set")
class GrammarAgainstHakem(unittest.TestCase):
    """Every entry the grammar allows reads, elaborates and has well-formed certificates."""

    def test_samples_are_wellformed(self):
        from hakem_assistant.hakem import judge
        for text, _, e in _grammar_cases():
            probe = ""
            if e.startswith("(morph"):  # a glossary is elaborated only when a claim uses it
                d = parse_doc(text)
                _, _, s1, s2 = read(e)[0][:4]
                a = next(t for t in d.theories.values() if t.sig == s1)
                b = next(t for t in d.theories.values() if t.sig == s2)
                probe = f"(analogy probe {a.name} {b.name} proposed (model 1))"
            v = judge(f"{text}\n{e}\n{probe}\n")
            self.assertIn(v["status"], ("accepted", "rejected"), e)
            mine = [c for c in v["claims"] if c["name"] == "proposed"]
            self.assertTrue(all(c["wellformed"] for c in mine), e)


@unittest.skipUnless(importlib.util.find_spec("llguidance"), "llguidance not installed")
class GrammarAgainstEngine(unittest.TestCase):
    """The GBNF text is valid for a real constrained-decoding engine and matches the sampler."""

    def test_llguidance(self):
        import llguidance as llg

        class Bytes:  # one token per byte, so any string can be fed
            eos_token_id, bos_token_id = 256, None
            tokens = [bytes([i]) for i in range(256)] + [b"<eos>"]

            def __call__(self, b):
                return list(b)

        tok = llg.LLTokenizer(llg.TokenizerWrapper(Bytes()), slices=[])
        cache = {}
        for _, g, e in _grammar_cases(20):
            text = g.gbnf()
            gram = cache.get(text) or cache.setdefault(text, llg.grammar_from("gbnf", text))
            m = llg.LLMatcher(tok, gram)
            self.assertTrue(m.consume_tokens(list(e.encode())) and m.is_accepting(), (e, m.get_error()))
        m = llg.LLMatcher(tok, gram)
        m.consume_tokens(list(b"(lemma proposed Preorder (Le v1 v0) (hyp 0))"))  # v1, v0 unbound
        self.assertTrue(m.is_error() or not m.is_accepting())


if __name__ == "__main__":
    unittest.main()
