import os
import unittest
from unittest.mock import patch

from hakem_assistant.assist import prove_lemma
from hakem_assistant.backends import Axiom, Classic, LocalLlama
from hakem_assistant.grammar import entry_grammar
from hakem_assistant.logic import parse_doc
from hakem_assistant.hakem import hakem_bin
from hakem_assistant.sexp import read

TEXT = "(hakem 1) (sig s (rel R 1 definitional)) (theory T s (ax yes (all (R v0))))"
GOAL = "(all (R v0))"


class Stub:
    def __init__(self, result):
        self.result = result

    def propose(self, doc, theory, goal):
        return self.result


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.doc = parse_doc(TEXT)

    def test_cannot_append_or_replace_the_target(self):
        with patch("hakem_assistant.assist.judge") as judge:
            r = prove_lemma(self.doc, "goal", "T", GOAL, backend=Stub("(ax yes)) (lemma other T"))
            self.assertFalse(r.accepted)
            self.assertIsNone(r.verdict)
            judge.assert_not_called()

    def test_grammar_only_outputs_a_proof(self):
        grammar = entry_grammar(self.doc, theory="T", kinds=("lemma",), certificate_only=True).gbnf()
        self.assertNotIn("(lemma ", grammar)
        self.assertIn("(ax yes)", grammar)

    def test_no_alternate_goal_credit(self):
        try:
            hakem_bin()
        except FileNotFoundError:
            self.skipTest("requires hakem")
        for backend in [Classic(), Axiom()]:
            self.assertTrue(prove_lemma(self.doc, "goal", "T", GOAL, backend=backend).accepted)
        for proposal in ["(ax yes)", "(ax missing)", "(lemma goal T (all (R v0)) (ax yes))"]:
            r = prove_lemma(self.doc, "goal", "T", "(not (all (R v0)))", backend=Stub(proposal))
            self.assertFalse(r.accepted)
            self.assertIsNotNone(r.verdict)
            self.assertEqual(read(r.proposal)[0][3], read("(not (all (R v0)))")[0])

    @unittest.skipUnless(os.getenv("HAKEM_TEST_LLAMA") == "1", "requires local llama.cpp")
    def test_explicit_local_server(self):
        result = prove_lemma(self.doc, "goal", "T", GOAL, backend=LocalLlama())
        self.assertIsNotNone(result.verdict)
