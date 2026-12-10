"""Feedback reports for the counterpoint and figured-bass checkers (draft).

Turns findings (from species1.py, species2.py, figured_bass.py) into two outputs:

- a plain-text report for students, one block per exercise, and
- a Gradescope autograder ``results.json`` dictionary, one test per exercise.

The Gradescope layout (``tests`` with name, score, max_score, status, output) follows the
autograder documentation as recalled; check it against a real Gradescope upload before use.

Points: each error deducts ``deduction`` points from the exercise's maximum, down to zero.
Warnings (for example, the unclear-OCR unison) deduct nothing.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol


class _Finding(Protocol):
    rule: str
    index: int | None
    severity: str
    message: str


@dataclass(frozen=True)
class Exercise:
    name: str
    findings: Sequence[_Finding]
    max_score: float = 10.0


def to_text(exercises: Sequence[Exercise]) -> str:
    """A plain-text report, one block per exercise."""
    blocks = []
    for ex in exercises:
        lines = [f"{ex.name}"]
        if not ex.findings:
            lines.append("  No problems found.")
        for f in ex.findings:
            where = "" if f.index is None else f" (note {f.index + 1})"
            tag = "Problem" if f.severity == "error" else "Check"
            lines.append(f"  {tag}{where}: {f.message} [{f.rule}]")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def score_of(ex: Exercise, deduction: float = 1.0) -> float:
    errors = sum(1 for f in ex.findings if f.severity == "error")
    return max(0.0, ex.max_score - deduction * errors)


def to_gradescope(exercises: Sequence[Exercise], deduction: float = 1.0) -> dict[str, Any]:
    """A Gradescope autograder results dictionary (one test per exercise)."""
    tests = []
    for ex in exercises:
        score = score_of(ex, deduction)
        output = to_text([ex]).strip()
        tests.append(
            {
                "name": ex.name,
                "score": score,
                "max_score": ex.max_score,
                "status": "passed" if score == ex.max_score else "failed",
                "output": output,
            }
        )
    total = sum(t["score"] for t in tests)
    maximum = sum(t["max_score"] for t in tests)
    return {"score": total, "tests": tests, "output": f"Total {total:g} of {maximum:g}."}


def write_gradescope(exercises: Sequence[Exercise], path: str, deduction: float = 1.0) -> None:
    from pathlib import Path  # noqa: PLC0415

    Path(path).write_text(json.dumps(to_gradescope(exercises, deduction), indent=2) + "\n")


def _demo() -> None:
    from species1 import check  # noqa: PLC0415

    cf = [60, 62, 65, 64, 62, 60]
    exs = [
        Exercise("Species 1, exercise A", check(cf, [67, 66, 69, 67, 71, 72], True)),
        Exercise("Species 1, exercise B", check(cf, [67, 69, 69, 67, 71, 72], True)),
    ]
    print(to_text(exs))
    print(json.dumps(to_gradescope(exs)["tests"][1]["score"]))


if __name__ == "__main__":
    _demo()
