"""S-expressions: the surface form of Hakem documents.

An S-expression is either an atom (`str`) or a list (`list`). This mirrors
`Hakem/Lang/SExp.lean`; `;` starts a comment that runs to the end of the line.
"""
from __future__ import annotations

SExp = "str | list[SExp]"


def tokenize(text: str) -> list[str]:
    toks, buf, comment = [], [], False

    def flush():
        if buf:
            toks.append("".join(buf))
            buf.clear()

    for c in text:
        if comment:
            comment = c != "\n"
            continue
        if c == ";":
            flush()
            comment = True
        elif c in "()":
            flush()
            toks.append(c)
        elif c.isspace():
            flush()
        else:
            buf.append(c)
    flush()
    return toks


def read(text: str) -> list:
    """Read a sequence of S-expressions. Raises ValueError on unbalanced input."""
    stack: list[list] = [[]]
    for t in tokenize(text):
        if t == "(":
            stack.append([])
        elif t == ")":
            if len(stack) < 2:
                raise ValueError("unbalanced ')'")
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(t)
    if len(stack) != 1:
        raise ValueError("unbalanced '('")
    return stack[0]


def show(x) -> str:
    """Print an S-expression on one line."""
    if isinstance(x, str):
        return x
    return "(" + " ".join(show(y) for y in x) + ")"
