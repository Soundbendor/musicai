"""Figured bass: parse figures and check a realization against them (draft).

A figure lists the intervals a realization must form above the bass. Common practice is
used for the chord table: a bare figure is a root-position triad (3, 5), ``6`` is a first
inversion (3, 6), ``64`` a second inversion (4, 6), ``7`` a seventh chord (3, 5, 7), ``65``
(3, 5, 6), ``43`` (3, 4, 6), and ``42`` or ``2`` (2, 4, 6). An accidental before a number
(``#6``, ``b3``, ``+6`` for a raised sixth) alters that interval.

The check uses the key. Upper notes are compared with the bass by scale degree: the diatonic
interval number must be one of the figure's numbers, and an accidental must match the note's
alteration in the key. Not checked yet: voice leading, doubling, spacing, and figures outside
the table.

Usage::

    python experiments/teaching/figured_bass.py     # runs the built-in examples
"""

from __future__ import annotations

from dataclasses import dataclass

from musicai.theory import Key, PitchName

# Interval numbers (above the bass) for each figure, in the common-practice table.
CHORDS: dict[str, frozenset[int]] = {
    "": frozenset({3, 5}),
    "5": frozenset({3, 5}),
    "53": frozenset({3, 5}),
    "6": frozenset({3, 6}),
    "63": frozenset({3, 6}),
    "64": frozenset({4, 6}),
    "7": frozenset({3, 5, 7}),
    "65": frozenset({3, 5, 6}),
    "43": frozenset({3, 4, 6}),
    "42": frozenset({2, 4, 6}),
    "2": frozenset({2, 4, 6}),
}

_ACCIDENTALS = {"#": 1, "+": 1, "♯": 1, "b": -1, "♭": -1, "♮": 0, "n": 0}


@dataclass(frozen=True)
class Figure:
    """A parsed figure: the intervals it requires and the accidentals on them."""

    text: str
    intervals: frozenset[int]
    alter: dict[int, int]


def parse(figure: str) -> Figure:
    """Parse a figure such as ``"6"``, ``"6/4"``, ``"#6"`` or ``"65"``.

    Raises
    ------
    ValueError
        If the figure is not in the table.
    """
    alter: dict[int, int] = {}
    digits = ""
    pending = 0
    for ch in figure.replace(" ", "").replace("/", "").replace("-", ""):
        if ch in _ACCIDENTALS:
            pending = _ACCIDENTALS[ch]
        elif ch.isdigit():
            digits += ch
            if pending:
                alter[int(ch)] = pending
            pending = 0
        else:
            msg = f"unknown symbol {ch!r} in figure {figure!r}"
            raise ValueError(msg)
    if digits not in CHORDS:
        msg = f"figure {figure!r} is not in the table"
        raise ValueError(msg)
    return Figure(figure, CHORDS[digits], alter)


def _diatonic(name: PitchName, key: Key) -> tuple[int, int]:
    d = key.degree_of(name)
    return d.number, int(d.alter)


def check(bass: str, uppers: list[str], figure: str, key: str) -> list[str]:
    """Return problems with an upper-voice realization of a figured bass note (empty if none).

    Parameters
    ----------
    bass : str
        The bass note's name, such as ``"C"`` or ``"G#"``.
    uppers : list of str
        The upper notes' names (octaves are ignored).
    figure : str
        The figure, such as ``"6"``.
    key : str
        The key, such as ``"C major"``.
    """
    fig = parse(figure)
    k = Key(key)
    b_num, b_alt = _diatonic(PitchName(bass), k)
    found: dict[int, int] = {}
    problems: list[str] = []
    for name in uppers:
        u_num, u_alt = _diatonic(PitchName(name), k)
        n = (u_num - b_num) % 7 + 1
        if n not in fig.intervals:
            needed = sorted(fig.intervals)
            problems.append(f"{name} forms a {n}th above {bass}; {figure!r} needs {needed}")
            continue
        found[n] = found.get(n, 0) + 1
        want = fig.alter.get(n)
        if want is not None and u_alt - b_alt != want:
            problems.append(f"{name} should be altered by {want:+d} for the {n}th above {bass}")
    problems.extend(
        f"the {n}th above {bass} is missing" for n in sorted(fig.intervals - set(found))
    )
    return problems


def _demo() -> None:
    print("C with 6 (E and A above):", check("C", ["E", "A"], "6", "C major") or "ok")
    print("C with 6 (E and G above):", check("C", ["E", "G"], "6", "C major"))
    print("G with 64 (C and E above):", check("G", ["C", "E"], "64", "C major") or "ok")
    print("A with 7 (C, E, G above):", check("A", ["C", "E", "G"], "7", "C major") or "ok")
    print("parse 6/4 and #6:", parse("6/4").intervals, parse("#6").alter)


if __name__ == "__main__":
    _demo()
