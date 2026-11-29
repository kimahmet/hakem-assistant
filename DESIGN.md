# hakem-assistant — design

## The rule

**The assistant proposes; Hakem decides.** Every output of the assistant is a Hakem
document entry: a lemma with its proof, an analogy with its obligations and model, a
metaphor with its counterexample, or a policy verdict. Every entry goes through Hakem's
checker, whose soundness is a theorem. The ML side can therefore be as large, opaque or
wrong as it likes without enlarging the trusted base. A bad proposal wastes time; it can
never produce a wrong acceptance.

This is the arrangement that already works in formal mathematics: language models
propose, a kernel checks. Here it is extended to claims that cross disciplines.

## 1. Proof generation and search

| Method | What it does | Where it fits |
|---|---|---|
| **Generate–check–repair** (an LLM writes the whole proof; the error is fed back) | Learning from one's own failures | Hakem's rejection, with its reason, goes back to the model |
| **Best-of-n sampling, test-time compute scaling** | Generate many candidates and pick with the verifier | Because the verifier is exact, more samples translate directly into more solved goals |
| **Step-level prediction with tree search** (best-first, MCTS, HyperTree Proof Search) | Build the proof rule by rule, expanding promising branches | Natural-deduction rules are the action space; a closed subgoal is the reward |
| **Value (critic) model** | Estimate "is this subgoal provable?" | Guides MCTS |
| **Grammar-constrained decoding** (GBNF via llama.cpp, XGrammar, llguidance) | Mask tokens so every sample reads and elaborates | `grammar.py` builds the grammar per document: names and arities are context, so binder depth and model size are unrolled. No sample is wasted on syntax; best-of-n budget goes to content |
| **Draft–sketch–prove** | Split a natural-language draft into sub-lemmas | Sub-lemmas become `lemma` entries and join the corpus |
| **Reasoning models with long chains of thought** | Planning on hard goals | As generators; their output is still checked |
| **Neuro-symbolic bridge to classical ATPs** (Vampire, E) and SMT (Z3) | Hakem is first-order logic, so mature provers apply directly | Export to TPTP; reconstruct the found proof as a Hakem certificate (see below) |

**Quick win.** Add a **resolution calculus** to Hakem's kernel and prove its soundness
once. Vampire/E output (TSTP) then becomes a Hakem certificate almost directly. This does
not grow the trusted base, because the calculus would be proved sound.

## 2. Counterexample search (hunting metaphors)

* **SAT/SMT finite model finding** (Mace4, Paradox, Kodkod style). The question "does this
  glossary break structure?" is answered much faster than by brute force at small sizes.
* **Learned guidance**: which model size and shape to try, learned from past refutations.
* **A red-team agent**: an agent rewarded separately for finding counterexamples to
  proposed analogies.

## 3. Learning from the verifier (the core of current practice)

Every record in Hakem's `ledger.jsonl` is **verified training data**. The reward signal is
noise-free and cannot be gamed by fooling the checker; §7 lists the ways it *can* be gamed.

| Method | How it fits Hakem |
|---|---|
| **RL with verifiable rewards** (RLVR; GRPO, PPO) | Accepted = 1, rejected = 0. The same recipe that trains reasoning models on mathematics and code, extended to interdisciplinary claims. |
| **Expert iteration, rejection-sampling fine-tuning** (expert iteration, STaR) | Train on accepted proofs, try harder goals, repeat. |
| **Preference optimization** (DPO) | Accepted/rejected proof pairs for the same goal are preference data. |
| **Process reward models vs. outcome rewards** | Hakem can say whether each sub-step is valid, so step-level rewards come for free. |
| **Hindsight relabeling** | A failed proof attempt may still have proved something else. Record it as a `lemma` under its own formula; no attempt is wasted. |
| **Curriculum learning** | Order goals by estimated difficulty; the ledger already records what was hard. |
| **Distillation** | Train a small, fast prover on the accepted proofs of a large model. |
| **Self-play and conjecturing** | One agent proposes new claims and analogies, another solves them; both are trained on Hakem's reward. |

## 4. Autoformalization and faithfulness (the riskiest layer)

Hakem guarantees that a statement is proved, not that it says what was meant. This is
where ML helps most and where it needs the most care.

* **Natural language → Hakem** with an LLM.
* **Round-trip consistency**: translate Hakem back to natural language and compare meaning.
* **Multiple independent formalizations plus equivalence checking.** Several models
  translate the same text. A disagreement becomes a Hakem claim `φ1 ↔ φ2` that can be
  **proved or refuted**, so part of the faithfulness question becomes machine-checkable.
* **Calibrated uncertainty** (conformal prediction): flag "needs human review" with a
  statistical guarantee.
* **LLM-judge ensembles**: advisory only, never a decision.

## 5. Analogy discovery

* **Structure mapping** (Gentner's Structure-Mapping Engine), the classic cognitive-science
  method.
* **Graph representations and GNNs** to propose alignments between the symbol graphs of
  two theories.
* **Optimal transport** to align symbol embeddings.
* Candidate glossaries go to Hakem as `analogy` documents; each is accepted or refuted with
  a counterexample.

## 6. Library scale

* **Premise selection**: dense retrieval (ReProver style), GNNs over formula graphs,
  learned ranking.
* **Deduplication** by content hash and by equivalence proved in Hakem.
* **Lemma usefulness prediction** for curating the corpus.
* **Incremental checking and caching** (not ML, but needed at scale).

## 7. Safety of the loop: reward hacking

When the reward is the verifier's acceptance, Goodhart's law still applies. The attack is
on the definition of the reward, not on the verifier.

* **Trivial claims** (tautologies). Countermeasure: reward weighted by novelty and
  difficulty; deduplication by equivalence.
* **Empty theories.** Hakem already blocks part of this: an analogy requires a model of the
  target. A "theory is consistent" witness can be required for lemmas too.
* **Fleeing to easy goals.** Countermeasure: held-out evaluation goals and a curriculum.
* **Gaming the readings** (a correct proof with a misleading READING). Countermeasure:
  readings are not part of the reward and go through round-trip checking.

## 8. Measurement (Hakem-Bench)

* A task set of hand-written and held-out claims, analogies and metaphors.
* Metrics:
  * pass@k;
  * cost per accepted claim (tokens, GPU hours);
  * compute–success curve;
  * rate of human review in formalization;
  * time to find a counterexample.

## Roadmap

| Phase | Needs | Content | Status |
|---|---|---|---|
| **0** | This machine only | Classical proof search; finite model search; glossary judging (analogy or metaphor); Hakem-Bench skeleton; grammar-constrained decoding | **Done (v0.1).** Next: TPTP export and a Vampire/E bridge; SAT-based model finding |
| **0b** | Lean work in Hakem | A resolution calculus with a soundness proof, so ATP output becomes a certificate directly | Planned |
| **1** | Claude API key (paid) | Generate–check–repair prover; autoformalization with equivalence checking; glossary proposals | Planned |
| **2** | GPU (cloud or own) and an open-weights model | SFT and expert iteration from the ledger; GRPO with Hakem's reward; value model and MCTS; premise selection model | Planned |
| **3** | On top of phase 2 | Multi-agent self-play, red team, automatic curriculum | Planned |

## What v0.1 does

* `prover.py`: goal-directed natural deduction. It uses introduction rules, backward
  chaining by first-order unification, ∨ case splits and ∨ introduction, and it emits
  Hakem proof terms.
* `models.py`: finite model evaluation and search: exhaustive under a budget, random
  sampling beyond it.
* `assist.py`:
  * `prove_lemma` proposes a `lemma`.
  * `judge_glossary` proves every translated axiom and finds a target model, and proposes
    an `analogy`. If that fails, it finds a target model that breaks a translated axiom and
    proposes a `refute`.
* `grammar.py`: per-document GBNF of the next entry. Tested two ways: every sampled entry,
  given to Hakem, reads, elaborates and has `"wellformed": true` certificates; and the GBNF
  text, loaded into llguidance, accepts every sample and rejects an unbound variable.
  Limits: binder depth up to `max_depth` (default 4), model sizes up to `max_size`
  (default 3); `sig` and `theory` entries are not generated.
* `bench.py`: runs a task file. Every proposal is judged by Hakem.

Current Hakem-Bench v0 result: 5 of 7 tasks solved, and all 5 were accepted by Hakem. The
two unsolved tasks are known limits of the classical baseline: choosing an intermediate
witness in a transitivity chain, and existential introduction. These are the first targets
for the learned provers.
