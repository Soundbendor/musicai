"""Second-species counterpoint checker (Fux, Gradus ad Parnassum, Liber II, Lectio II). Draft.

Two student notes against each cantus firmus note: the downbeat (thesis) note and the upbeat
(arsis) note. Input: ``cantus`` has n notes; ``student`` has 2n notes, so student[2i] is the
downbeat against cantus[i] and student[2i+1] the upbeat against cantus[i].

Verified in the Latin (Lectio II): the downbeat note is always consonant; an upbeat dissonance
is allowed only as a passing tone, approached and left by step in the same direction; the
penultimate bar is a fifth then a major sixth (cantus firmus below) or a minor third (cantus
firmus above); the first and last notes are perfect consonances; the motion rules of Liber I
apply to each pair of consecutive consonant notes.

Not checked (in the Latin, or left out): the rule that a dissonance may come only as a
diminution filling a third (Fux states it; the check here uses the passing-tone test); the
species 2 leaps that are allowed to consonances only; range; the final approach.
"""

from __future__ import annotations

from dataclasses import dataclass

PERFECT = {0, 7}
IMPERFECT = {3, 4, 8, 9}
CONSONANT = PERFECT | IMPERFECT
MAJOR_SIXTH = 9
TRITONE = 6


@dataclass(frozen=True)
class Finding:
    rule: str
    index: int | None  # index into the student line
    severity: str  # "error" or "warning"
    message: str


def _ic(a: int, b: int) -> int:
    return abs(a - b) % 12


def _motion(a0: int, a1: int, b0: int, b1: int) -> str:
    da, db = a1 - a0, b1 - b0
    if da == 0 and db == 0:
        return "none"
    if da == 0 or db == 0:
        return "oblique"
    if (da > 0) == (db > 0):
        return "similar" if da != db else "parallel"
    return "contrary"


def check(cantus: list[int], student: list[int], student_above: bool) -> list[Finding]:
    """Check a second-species exercise (student has two notes per cantus note)."""
    n = len(cantus)
    out: list[Finding] = []
    if len(student) != 2 * n or n < 3:
        msg = "the student line must have two notes for each of at least three cantus notes"
        raise ValueError(msg)

    def cf(k: int) -> int:
        return cantus[k // 2]

    def interval(k: int) -> int:
        return student[k] - cf(k) if student_above else cf(k) - student[k]

    # Downbeats are consonant; upbeat dissonances must be passing tones.
    for k in range(len(student)):
        if _ic(cf(k), student[k]) in CONSONANT:
            continue
        if k % 2 == 0:
            out.append(Finding("downbeat", k, "error", "dissonant downbeat note"))
        elif 0 < k < len(student) - 1:
            prev, nxt = student[k - 1], student[k + 1]
            steps = (student[k] - prev, nxt - student[k])
            passing = all(abs(s) in {1, 2} for s in steps) and (steps[0] > 0) == (steps[1] > 0)
            if not passing:
                out.append(
                    Finding("passing", k, "error", "dissonant upbeat that is not a passing tone")
                )
        else:
            out.append(
                Finding("passing", k, "error", "dissonant note at the very beginning or end")
            )

    # Perfect consonance at the beginning and end.
    out.extend(
        Finding("perfect-ends", k, "error", "the first and last notes must be perfect")
        for k in (0, len(student) - 1)
        if _ic(cf(k), student[k]) not in PERFECT
    )

    # Penultimate bar: fifth, then sixth (cantus firmus below) or minor third (above).
    p = 2 * (n - 2)
    if _ic(cf(p), student[p]) != 7:
        out.append(
            Finding(
                "penultimate", p, "error", "the first note of the penultimate bar should be a fifth"
            )
        )
    want = MAJOR_SIXTH if student_above else 3
    if interval(p + 1) != want:
        out.append(
            Finding(
                "penultimate",
                p + 1,
                "error",
                f"the second note of the penultimate bar should be {want}",
            )
        )

    # Motion between consecutive notes that are both consonant (Liber I regulae, as in species 1).
    for k in range(len(student) - 1):
        if (
            _ic(cf(k), student[k]) not in CONSONANT
            or _ic(cf(k + 1), student[k + 1]) not in CONSONANT
        ):
            continue
        m = _motion(cf(k), cf(k + 1), student[k], student[k + 1])
        both_perfect = (
            _ic(cf(k), student[k]) in PERFECT and _ic(cf(k + 1), student[k + 1]) in PERFECT
        )
        imperfect_to_perfect = (
            _ic(cf(k), student[k]) in IMPERFECT and _ic(cf(k + 1), student[k + 1]) in PERFECT
        )
        if (both_perfect or imperfect_to_perfect) and m in {"similar", "parallel"}:
            out.append(
                Finding(
                    "perfect-motion",
                    k + 1,
                    "error",
                    "similar motion into or between perfect consonances",
                )
            )

    # Leaps in the student line: major sixth and tritone forbidden (as in species 1).
    out.extend(
        Finding(
            "leap",
            k,
            "error",
            f"a leap of {abs(student[k + 1] - student[k])} semitones is forbidden",
        )
        for k in range(len(student) - 1)
        if abs(student[k + 1] - student[k]) in {MAJOR_SIXTH, TRITONE}
    )
    return out


def _demo() -> None:
    # Cantus firmus C D F E D C; student above (illustration only; not a hand-verified exercise).
    cf = [60, 62, 65, 64, 62, 60]
    student = [67, 66, 69, 67, 69, 67, 71, 72, 71, 72, 71, 72]
    print("second-species check:", [f.rule for f in check(cf, student, True)] or "no findings")


if __name__ == "__main__":
    _demo()
