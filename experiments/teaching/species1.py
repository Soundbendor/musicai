"""First-species counterpoint checker (Fux, Gradus ad Parnassum, Liber II, Lectio I).

Draft grader. It checks only the rules verified in the Latin text (see RULES-FROM-LATIN.md and
SPECIES-RULES.md). Anything unverified is left out, not guessed.

Input: a cantus firmus and a student line, as lists of MIDI pitch numbers, one note per
note (first species is note against note). ``student_above`` says whether the student line
is the upper voice.

Output: a list of Finding objects, each with a rule id, the note index (or None), a severity
(``error`` for a rule, ``warning`` for a point whose OCR is unclear), and a message.

Usage::

    python experiments/teaching/species1.py          # runs the built-in examples
"""

from __future__ import annotations

from dataclasses import dataclass

PERFECT = {0, 7}  # unison or octave, fifth (interval class mod 12)
IMPERFECT = {3, 4, 8, 9}  # thirds and sixths
CONSONANT = PERFECT | IMPERFECT
MAJOR_SIXTH = 9
TRITONE = 6


@dataclass(frozen=True)
class Finding:
    rule: str
    index: int | None
    severity: str  # "error" or "warning"
    message: str


def _ic(a: int, b: int) -> int:
    """Interval class (0-11) between two pitches, measured from the lower one."""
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


def check(cantus: list[int], student: list[int], student_above: bool) -> list[Finding]:  # noqa: PLR0912
    """Check a first-species exercise against the verified rules."""
    if len(cantus) != len(student):
        msg = "the two lines must have the same number of notes"
        raise ValueError(msg)
    out: list[Finding] = []
    n = len(cantus)
    if n < 2:
        return [Finding("length", None, "error", "an exercise needs at least two notes")]

    def interval(i: int) -> int:
        # Interval from the cantus firmus to the student's note: positive if the student is above.
        return student[i] - cantus[i] if student_above else cantus[i] - student[i]

    for i in range(n):
        ic = _ic(cantus[i], student[i])
        if ic not in CONSONANT:
            out.append(
                Finding("consonance", i, "error", "dissonant interval against the cantus firmus")
            )
        if ic == 0 and 0 < i < n - 1:
            out.append(
                Finding(
                    "unison", i, "warning", "unison in the middle of the line (OCR unclear; check)"
                )
            )

    # Beginning and end: perfect consonance (Liber II, Lectio I).
    for i in (0, n - 1):
        if _ic(cantus[i], student[i]) not in PERFECT:
            msg = "the first and last notes must be perfect consonances"
            out.append(Finding("perfect-ends", i, "error", msg))

    # Penultimate note: major sixth above the cantus firmus when it is the lower part; a minor third
    # when it is the upper part (the minor third is measured below the cantus firmus).
    if n >= 2:
        i = n - 2
        if student_above:
            if interval(i) != MAJOR_SIXTH:
                out.append(
                    Finding(
                        "penultimate",
                        i,
                        "error",
                        "the penultimate note should form a major sixth above the cantus firmus",
                    )
                )
        elif interval(i) != 3:
            out.append(
                Finding(
                    "penultimate",
                    i,
                    "error",
                    "the penultimate note should form a minor third below the cantus firmus",
                )
            )

    for i in range(n - 1):
        a0, a1 = cantus[i], cantus[i + 1]
        b0, b1 = student[i], student[i + 1]
        m = _motion(a0, a1, b0, b1)
        c0, c1 = _ic(a0, b0), _ic(a1, b1)
        # Perfect to perfect: contrary or oblique only (Regula 1).
        if c0 in PERFECT and c1 in PERFECT and m in {"similar", "parallel"}:
            out.append(
                Finding(
                    "perfect-motion",
                    i + 1,
                    "error",
                    "similar motion between two perfect consonances",
                )
            )
        # Imperfect to perfect: contrary or oblique only (Regula 3).
        if c0 in IMPERFECT and c1 in PERFECT and m in {"similar", "parallel"}:
            out.append(
                Finding(
                    "perfect-motion", i + 1, "error", "similar motion into a perfect consonance"
                )
            )
        # Leaps (Liber II): a major sixth or a tritone is forbidden.
        for name, voice in (("cantus", cantus), ("student", student)):
            leap = abs(voice[i + 1] - voice[i])
            if leap == MAJOR_SIXTH:
                out.append(Finding("leap", i, "error", f"major sixth leap in the {name} line"))
            if leap == TRITONE:
                out.append(Finding("leap", i, "error", f"tritone leap in the {name} line"))
    return out


def _demo() -> None:
    # Hand-checked: C D F E D C against a student line above (G A G ...).
    cf = [60, 62, 65, 64, 62, 60]
    good = [67, 66, 69, 67, 71, 72]
    # Same line, but the second note moves in parallel fifths with the cantus firmus.
    bad = [67, 69, 69, 67, 71, 72]
    print("hand-checked line:", check(cf, good, True) or "no findings")
    print("parallel fifths:", [f.rule for f in check(cf, bad, True)])


if __name__ == "__main__":
    _demo()
