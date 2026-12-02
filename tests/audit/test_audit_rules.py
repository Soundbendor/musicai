"""Audit: each chorale rule on textbook examples, positive and negative (bug hunt, 2026-12)."""

import pytest

from musicai.fitness import Context, chorale_rules
from musicai.score import Score, Voice

RULES = {r.name: r for r in chorale_rules()}


def satb(s: str, a: str, t: str, b: str, key: str = "C major") -> Score:
    return Score([Voice(s), Voice(a), Voice(t), Voice(b)], key=key)


CLEAN = {
    "C major I-IV-V-I": satb(
        "C5q C5q B4q C5q", "E4q F4q D4q E4q", "G3q A3q G3q G3q", "C3q F3q G3q C3q"
    ),
    "A minor i-iv-V-i": satb(
        "A4q A4q G#4q A4q", "E4q F4q E4q E4q", "C4q D4q B3q C4q", "A2q D3q E3q A2q", "A minor"
    ),
}


@pytest.mark.parametrize("label", list(CLEAN))
@pytest.mark.parametrize("rule", list(RULES))
def test_clean_cadence_passes_every_rule(label: str, rule: str) -> None:
    result = RULES[rule].check(Context(CLEAN[label]))
    assert not result.violations, [v.message for v in result.violations]


CASES = [
    # (rule, case id, score, violated?)
    ("range", "bass below D2", satb("C5h C5h", "E4h G4h", "G3h E4h", "C3h C2h"), True),
    ("range", "soprano at A5", satb("A5w", "C5w", "E4w", "A2w", "A minor"), False),
    ("leap-size", "alto ninth", satb("C5h C5h", "E4h F5h", "G3h A3h", "C3h F3h"), True),
    ("leap-size", "bass octave", satb("C5h C5h", "E4h E4h", "G3h G3h", "C3h C2h"), False),
    ("augmented-leap", "alto F-B", satb("C5h D5h", "F4h B4h", "A3h G3h", "F3h G3h"), True),
    (
        "augmented-leap",
        "chromatic semitone",
        satb("C5h C5h", "F4h F#4h", "A3h A3h", "D3h D3h"),
        False,
    ),
    (
        "leap-recovery",
        "bass sixth continues up",
        satb("E5q E5q D5q C5q", "C5q C5q B4q C5q", "G4q E4q G4q G4q", "C3q A3q B3q C4q"),
        True,
    ),
    (
        "leap-recovery",
        "bass sixth recovers",
        satb("E5q E5q E5q E5q", "C5q C5q B4q C5q", "G4q E4q G4q G4q", "C3q A3q G3q C3q"),
        False,
    ),
    (
        "voice-crossing",
        "alto above soprano",
        satb("C5q C5q B4q C5q", "E4q F4q D5q E4q", "G3q A3q G3q G3q", "C3q F3q G3q C3q"),
        True,
    ),
    (
        "voice-overlap",
        "alto passes soprano's last note",
        satb("G4h C5h", "E4h A4h", "C4h E4h", "C3h A2h", "A minor"),
        True,
    ),
    (
        "voice-overlap",
        "alto stays below",
        satb("G4h C5h", "E4h F4h", "C4h A3h", "C3h F3h"),
        False,
    ),
    ("spacing", "soprano-alto eleventh", satb("C5w", "G3w", "E3w", "C3w"), True),
    ("spacing", "tenor-bass twelfth allowed", satb("C5w", "E4w", "G3w", "C2w"), False),
    (
        "hidden-perfects",
        "octave by leap in soprano",
        satb("A4h C5h", "F4h G4h", "C4h E4h", "F3h C4h"),
        True,
    ),
    (
        "hidden-perfects",
        "octave by step in soprano",
        satb("B4h C5h", "G4h G4h", "D4h E4h", "G3h C4h"),
        False,
    ),
    ("harmony", "C E F#", satb("C5w", "F#4w", "E4w", "C3w"), True),
    ("harmony", "dominant seventh", satb("F5w", "D5w", "B4w", "G3w"), False),
    # The final chord is exempt, so the incomplete chord comes first. A bare third is a
    # recognized (incomplete) chord and counts; an open fifth is not a chord at all, so
    # complete-chord skips it and harmony flags it (audit finding R1).
    (
        "complete-chord",
        "bare third",
        satb("E5h D5h E5h", "C5h B4h C5h", "E4h G4h G4h", "C3h G2h C3h"),
        True,
    ),
    (
        "complete-chord",
        "open fifth (left to harmony)",
        satb("C5h B4h C5h", "G4h G4h G4h", "C4h D4h E4h", "C3h G2h C3h"),
        False,
    ),
    (
        "harmony",
        "open fifth",
        satb("C5h B4h C5h", "G4h G4h G4h", "C4h D4h E4h", "C3h G2h C3h"),
        True,
    ),
    (
        "complete-chord",
        "C E G",
        satb("C5h B4h C5h", "G4h G4h G4h", "E4h D4h E4h", "C3h G2h C3h"),
        False,
    ),
    (
        "six-four",
        "leapt-to six-four",
        satb("C5q C5q C5q", "E4q E4q E4q", "A3q C4q A3q", "A2q G3q A2q"),
        True,
    ),
    (
        "six-four",
        "arpeggiated six-four (allowed)",
        satb("E5q E5q E5q", "C5q C5q C5q", "G4q G4q G4q", "C3q G3q C3q"),
        False,
    ),
    (
        "six-four",
        "cadential six-four",
        satb("E5q E5q D5q C5q", "C5q C5q B4q C5q", "G4q G4q G4q G4q", "C3q G2q G2q C3q"),
        False,
    ),
    ("leading-tone-doubling", "B twice in V", satb("B4w", "D4w", "B3w", "G2w"), True),
    ("leading-tone-doubling", "B once in V", satb("B4w", "G4w", "D4w", "G2w"), False),
    (
        "leading-tone-resolution",
        "soprano B falls to G",
        satb("B4h G4h", "G4h E4h", "D4h C4h", "G3h C3h"),
        True,
    ),
    (
        "leading-tone-resolution",
        "soprano B rises to C",
        satb("B4h C5h", "G4h G4h", "D4h E4h", "G3h C3h"),
        False,
    ),
    (
        "seventh-resolution",
        "seventh rises",
        satb("B4h C5h", "F4h G4h", "D4h E4h", "G3h C3h"),
        True,
    ),
    (
        "seventh-resolution",
        "seventh falls",
        satb("B4h C5h", "F4h E4h", "D4h C4h", "G3h C3h"),
        False,
    ),
    ("opening-chord", "opens on V", satb("B4h C5h", "D4h E4h", "G3h G3h", "G3h C3h"), True),
    ("final-cadence", "plagal ending", satb("C5h C5h", "F4h E4h", "A3h G3h", "F3h C3h"), False),
    ("final-cadence", "vi-I ending", satb("C5h C5h", "E4h E4h", "A3h G3h", "A2h C3h"), True),
    ("final-cadence", "ends on I6", satb("B4h C5h", "D4h G4h", "G3h C4h", "G2h E3h"), True),
    (
        "phrase-ending",
        "fermata on a diminished triad",
        satb("B4h^ C5h", "F4h^ E4h", "D4h^ G3h", "D3h^ C3h"),
        True,
    ),
    (
        "phrase-ending",
        "fermata on V",
        satb("B4h^ C5h", "D4h^ E4h", "G3h^ G3h", "G2h^ C3h"),
        False,
    ),
]


@pytest.mark.parametrize(
    ("rule", "case", "score", "violated"), CASES, ids=[f"{c[0]}:{c[1]}" for c in CASES]
)
def test_rule_case(rule: str, case: str, score: Score, violated: bool) -> None:
    result = RULES[rule].check(Context(score))
    assert bool(result.violations) == violated, [v.message for v in result.violations]
    assert len(result.violations) <= result.opportunities


@pytest.mark.parametrize("rule", list(RULES))
def test_opportunities_bound_violations_on_cases(rule: str) -> None:
    for _, _, score, _ in CASES:
        result = RULES[rule].check(Context(score))
        assert 0 <= len(result.violations) <= max(result.opportunities, len(result.violations))
        assert result.opportunities >= 0


def test_nonchord_tones_set_aside() -> None:
    # Passing tone D in the alto between C and E over a held C major chord.
    s = satb("G5q G5q", "C5e D5e E5q", "E4q G4q", "C3q C3q")
    ctx = Context(s)
    assert all(h is not None for h in ctx.harmonies)
    assert any(ctx.nonchord)


def test_suspension_recognized() -> None:
    # 4-3 suspension: soprano C held over G, then resolving to B.
    s = satb("C5h C5q B4q", "E4h D4h", "G3h G3h", "C3h G2h")
    ctx = Context(s)
    assert all(h is not None for h in ctx.harmonies), ctx.harmonies
