"""Hakem-Bench: run the assistant on a task file and let Hakem judge every proposal.

Reported per task: solved (Hakem accepted the proposal), unsolved (no proposal), or
rejected (a proposal Hakem refused — a bug in the assistant, never a wrong acceptance).
"""
from __future__ import annotations

import json
import pathlib

from .assist import judge_glossary, prove_lemma, strip_claims
from .logic import parse_doc
from .backends import Backend


def run(task_file: str, *, backend: Backend | None = None) -> list[dict]:
    spec = json.loads(pathlib.Path(task_file).read_text())
    base = pathlib.Path(task_file).parent
    rows = []
    for t in spec["tasks"]:
        doc = parse_doc(strip_claims((base / t["doc"]).read_text()))
        if t["kind"] == "lemma":
            r = prove_lemma(doc, t["name"], t["theory"], t["goal"], backend=backend)
        else:
            r = judge_glossary(doc, t["name"], t["a"], t["b"], t["morph"])
        status = "solved" if r.accepted else ("unsolved" if r.proposal is None else "rejected")
        if r.proposal is not None and r.verdict is None:
            status = "invalid-output"
        elif r.verdict and r.verdict.get("status") == "error":
            status = "checker-error"
        if status == "solved" and "expect" in t and not r.task.startswith(t["expect"]):
            status = "wrong-kind"
        rows.append({"task": f"{t['doc']}:{t['name']}", "kind": t["kind"], "status": status,
                     "seconds": round(r.seconds, 3)})
    return rows


def report(rows: list[dict]) -> str:
    solved = sum(r["status"] == "solved" for r in rows)
    lines = ["| task | kind | status | seconds |", "|---|---|---|---|"]
    lines += [f"| {r['task']} | {r['kind']} | {r['status']} | {r['seconds']} |" for r in rows]
    lines.append(f"\n**{solved} / {len(rows)} solved.** Every solved task was accepted by Hakem.")
    return "\n".join(lines)
