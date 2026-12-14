# hakem-assistant

**An untrusted assistant referee for [Hakem](https://github.com/kimahmet/hakem). It proposes; Hakem decides.**

> Part of the Hakem project, the vision of **kimahmet**. If you use or extend it, please
> cite it ([`CITATION.cff`](CITATION.cff)) and keep [`NOTICE`](NOTICE).

Hakem is a kernel-checked writing system for machine reasoning. Models write theories,
glossaries, analogies, metaphor refutations and policy verdicts with their certificates,
and a checker proved sound in Lean 4 decides
([paper: *Proof Is All You Need*](https://github.com/kimahmet/hakem/blob/main/paper/main.pdf)).

The bottleneck is no longer checking but **finding** certificates. This repository is
where today's machine-learning methods go to work on that. The trust boundary is fixed:
every output here is a Hakem document entry that Hakem checks. Nothing in this repository
is trusted. A bad proposal wastes time; it can never produce a wrong acceptance.

## What it does (v0.1, classical baseline)

* **Proves lemmas.** Goal-directed natural-deduction search emits Hakem proof terms.
* **Judges glossaries.** Given two theories and a glossary, it either proves every
  translated axiom and finds a target model (an `analogy`), or finds a finite counter-model
  (a `refute`, i.e. a metaphor).
* **Constrains decoding.** `grammar` emits a GBNF grammar of the entries a document
  accepts next (for llama.cpp, XGrammar, llguidance). A model sampling under it writes only
  entries that read and elaborate, with well-formed certificates: declared symbols at the
  right arity, bound variables, axiom names of the right theory, one obligation per axiom,
  model tables of exactly `B^k` values. Every sample is a real attempt, not a syntax error.
* **Measures.** Hakem-Bench runs a task file and lets Hakem judge every proposal.

```sh
# build Hakem's checker once (https://github.com/kimahmet/hakem), then:
export HAKEM_BIN=/path/to/hakem/.lake/build/bin/hakem
python3 -m hakem_assistant bench examples/bench.json
python3 -m hakem_assistant glossary examples/conservation.hkm depositsMetaphor Physics Banking dep
python3 -m hakem_assistant prove examples/orders.hkm Preorder reflInst "(all (Le v0 v0))"
python3 -m hakem_assistant grammar examples/conservation.hkm lemma refute > hakem.gbnf
python3 -m unittest discover -s tests
```

Hakem-Bench v0:

| task | kind | status |
|---|---|---|
| conservation.hkm:stepNet | lemma | solved |
| conservation.hkm:physicsToBanking | glossary → analogy | solved |
| conservation.hkm:depositsMetaphor | glossary → metaphor | solved |
| policy.hkm:prevent | lemma | solved |
| orders.hkm:reflInst | lemma | solved |
| orders.hkm:trans3 | lemma (needs an intermediate witness) | unsolved |
| orders.hkm:hasUpper | lemma (needs ∃-introduction) | unsolved |

5 / 7 solved, and every solved task was accepted by Hakem. The unsolved ones are the first
targets for learned provers.

## Where machine learning comes in

[`DESIGN.md`](DESIGN.md) lays out the plan in detail:

* **Proof generation and search:** generate–check–repair with LLMs, best-of-n and
  test-time compute, MCTS with a value model, draft–sketch–prove, and a bridge to
  Vampire/E/Z3.
* **Counterexample search:** SAT/SMT model finding, learned guidance, red-team agents.
* **Learning from the verifier:** RL with verifiable rewards (GRPO/PPO), expert iteration,
  DPO on accepted/rejected pairs, process rewards, hindsight relabeling, curricula,
  distillation, self-play conjecturing.
* **Autoformalization and faithfulness:** round-trip checks, multiple formalizations with
  equivalence proved or refuted *in Hakem*, conformal flags for human review.
* **Analogy discovery:** structure mapping, GNN alignment, optimal transport.
* **Library scale:** premise selection, deduplication, curation.
* **Reward hacking:** the attacks on a verifier-based reward, and their countermeasures.

## Layout

| Path | Content |
|---|---|
| `hakem_assistant/sexp.py`, `logic.py` | Hakem surface syntax ↔ named first-order formulas; glossary translation |
| `hakem_assistant/prover.py` | Goal-directed proof search emitting Hakem proof terms |
| `hakem_assistant/models.py` | Finite model evaluation and search |
| `hakem_assistant/grammar.py` | Per-document GBNF grammar for constrained decoding, and a sampler to test it |
| `hakem_assistant/assist.py` | Tasks: prove a lemma, judge a glossary |
| `hakem_assistant/hakem.py` | The bridge: `hakem json` is the only source of verdicts |
| `hakem_assistant/bench.py`, `examples/` | Hakem-Bench |

Licensed under Apache-2.0; derivative works must retain `NOTICE`.

### Certificate backends

```sh
python -m hakem_assistant --backend classic bench examples/bench.json
python -m hakem_assistant --backend axiom bench examples/bench.json
python -m hakem_assistant.compare --forecast "$HOME/forecast-engine/ForecastFormal"
```

The default classic search and the premise-only axiom baseline implement
`Backend.propose(doc, theory, goal)`. Return one proof S-expression or None.
The caller fixes the lemma name, theory and goal, parses the certificate and
submits the resulting document to Hakem. Glossary searches still use the
classical logic and model finder. A malformed response is reported separately
from a rejected submission.

For an optional local model, start a loopback llama.cpp server with your own
GGUF, for example `llama-server --host 127.0.0.1 --port 18081 -m "$MODEL" -c 4096 -np 1`.
Add `--llama` to the comparison or choose `--backend llama` for a lemma or bench.
The adapter sends only the selected task to 127.0.0.1 on that port. It never
starts an inference service or downloads weights. Use HAKEM_TEST_LLAMA=1 for
the opt-in integration test.

The comparison rechecks the positive and negative corpus documents unchanged,
then removes lemma proofs and requests new certificates for those statements.
Both masked cases use the same stepNet goal in different contexts. Negative
controls are never scored as repaired documents. The optional ForecastFormal
run masks two specific theorem bodies in memory and tries a fixed tactic
portfolio in the original project. Those are derived exercises, not outstanding
project holes. Lean checks those completions separately from Hakem. Times
include verification. Different proof languages have separate denominators.
