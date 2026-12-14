"""hakem-assistant command line.

  python -m hakem_assistant prove DOC THEORY NAME GOAL     propose a lemma
  python -m hakem_assistant glossary DOC NAME A B MORPH    propose an analogy or a metaphor
  python -m hakem_assistant bench TASKS.json               run Hakem-Bench
  python -m hakem_assistant grammar DOC [KIND…]            GBNF of the entries DOC accepts next
"""
import sys

from .assist import judge_glossary, prove_lemma, strip_claims
from .bench import report, run
from .backends import BACKENDS
from .grammar import KINDS, entry_grammar
from .logic import parse_doc


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    backend = None
    if argv[:1] == ["--backend"]:
        if len(argv) < 3 or argv[1] not in BACKENDS or argv[2] not in ("prove", "bench"):
            print("Usage: --backend classic|axiom|llama prove|bench ...", file=sys.stderr)
            return 2
        backend = BACKENDS[argv[1]]()
        argv = argv[2:]
    if len(argv) >= 1 and argv[0] == "bench" and len(argv) == 2:
        rows = run(argv[1], backend=backend)
        print(report(rows))
        return 0 if all(r["status"] in ("solved", "unsolved") for r in rows) else 1
    if len(argv) >= 2 and argv[0] == "grammar" and set(argv[2:]) <= set(KINDS):
        print(entry_grammar(parse_doc(open(argv[1]).read()), kinds=argv[2:] or KINDS).gbnf(), end="")
        return 0
    if len(argv) == 5 and argv[0] == "prove":
        doc = parse_doc(strip_claims(open(argv[1]).read()))
        r = prove_lemma(doc, argv[3], argv[2], argv[4], backend=backend)
    elif len(argv) == 6 and argv[0] == "glossary":
        doc = parse_doc(strip_claims(open(argv[1]).read()))
        r = judge_glossary(doc, argv[2], argv[3], argv[4], argv[5])
    else:
        print(__doc__)
        return 2
    print(r.proposal or "; no proposal found")
    print(f"; Hakem verdict: {r.verdict}")
    return 0 if r.accepted else 1


if __name__ == "__main__":
    sys.exit(main())
