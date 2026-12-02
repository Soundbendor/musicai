"""Hypothesis strategies for MusicAI value types."""

from fractions import Fraction

from hypothesis import strategies as st

from musicai.theory import Duration, Offset

#: Denominators typical of notated music: powers of two times small tuplet factors.
DENOMINATORS = [2**k * t for k in range(7) for t in (1, 3, 5, 7)]

fractions = st.builds(
    Fraction,
    st.integers(min_value=-512, max_value=512),
    st.sampled_from(DENOMINATORS),
)
positive_fractions = st.builds(
    Fraction,
    st.integers(min_value=1, max_value=512),
    st.sampled_from(DENOMINATORS),
)
scalars = st.one_of(st.integers(-8, 8), fractions)

durations = fractions.map(Duration)
positive_durations = positive_fractions.map(Duration)
dyadic_positive_durations = st.builds(
    lambda n, k: Duration(n, 2**k), st.integers(1, 512), st.integers(0, 7)
)
offsets = fractions.map(Offset)

# ------------------------------------------------------------------ pitch space
from musicai.theory import (  # noqa: E402
    Accidental,
    Interval,
    Pitch,
    PitchName,
    Quality,
    Step,
)

_PERFECT_NUMBERS = {1, 4, 5}

steps = st.sampled_from(list(Step))
accidentals = st.sampled_from(list(Accidental))
whole_accidentals = st.sampled_from([a for a in Accidental if not a.is_microtonal])
pitches = st.builds(Pitch, steps, st.integers(0, 8), accidentals)
whole_pitches = st.builds(Pitch, steps, st.integers(0, 8), whole_accidentals)
pitch_names = st.builds(PitchName, steps, accidentals)


@st.composite
def named_intervals(draw: st.DrawFn, max_number: int = 15) -> Interval:
    """Intervals that have a quality name (any quality valid for the drawn number)."""
    number = draw(st.integers(1, max_number))
    simple = (number - 1) % 7 + 1
    perfect = simple in _PERFECT_NUMBERS
    valid = [
        q
        for q in Quality
        if (q.perfect_deviation if perfect else q.imperfect_deviation) is not None
    ]
    q = draw(st.sampled_from(valid))
    sign = draw(st.sampled_from([1, -1])) if number > 1 else 1
    return Interval(q, sign * number)


intervals = st.builds(
    Interval.from_steps,
    st.integers(-21, 21),
    st.builds(Fraction, st.integers(-80, 80), st.sampled_from([1, 2])),
)

# ------------------------------------------------------------------ score layer
from musicai.score import ChordEvent, Note, Rest, Voice  # noqa: E402

event_durations = st.builds(lambda n, k: Duration(n, 2**k), st.integers(1, 6), st.integers(0, 4))
notes = st.builds(Note, whole_pitches, event_durations, fermata=st.booleans())
rests = st.builds(Rest, event_durations)
chord_events = st.builds(
    ChordEvent, st.lists(whole_pitches, min_size=2, max_size=4, unique=True), event_durations
)
events = st.one_of(notes, notes, notes, rests, chord_events)
voices = st.lists(events, max_size=12).map(Voice)
monophonic_voices = st.lists(st.one_of(notes, rests), max_size=12).map(Voice)
