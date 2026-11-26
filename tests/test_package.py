import re
from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

import musicai
import musicai.theory


def test_version_is_pep440() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+(\.dev\d+|a\d+|b\d+|rc\d+)?", musicai.__version__)


def test_theory_imports() -> None:
    assert "Duration" in musicai.theory.__all__


@given(st.fractions(), st.fractions())
def test_hypothesis_runs_with_fractions(a: Fraction, b: Fraction) -> None:
    # Smoke test that the property-testing setup works; real algebra laws arrive in M1.
    assert (a + b) - b == a
