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
