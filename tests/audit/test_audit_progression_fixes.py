"""Audit: NumeralPrior, bach_prior and PhraseCadence (bug hunt, 2026-12, after decision 76)."""

import json
import math
from random import Random

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from musicai.evo import HOLD, NumeralPrior, ProgressionVoicing, bach_prior
from musicai.fitness import Context, PhraseCadence, chorale_rules
from musicai.score import Note, Score, Voice
from musicai.theory import Duration, Interval, Pitch
from tests.audit.test_audit_fitness import SAMPLE, chorale

Counts = dict[str, dict[str, float]]
NAMES = st.sampled_from(["I", "ii", "iii", "IV", "V", "vi", "viio", "V7", HOLD, "i", "VI"])
COUNTS = st.dictionaries(
    NAMES, st.dictionaries(NAMES, st.floats(0, 1e6, allow_nan=False), max_size=6), max_size=6
)
OPTIONS = st.lists(NAMES, min_size=1, max_size=6, unique=True)
SMOOTHING = st.floats(1e-6, 1e3, allow_nan=False)


# ---------------------------------------------------------------- NumeralPrior


@given(COUNTS, SMOOTHING, NAMES, OPTIONS)
def test_probabilities_sum_to_one(
    counts: Counts, smoothing: float, prev: str, options: list[str]
) -> None:
    prior = NumeralPrior(counts, smoothing)
    probs = [prior.probability(prev, o, options) for o in options]
    assert all(0 < p <= 1 for p in probs)
    assert math.fsum(probs) == pytest.approx(1)


@given(COUNTS, SMOOTHING, NAMES, OPTIONS, st.integers(0, 2**32))
def test_choose_returns_an_option_deterministically(
    counts: Counts, smoothing: float, prev: str, options: list[str], seed: int
) -> None:
    prior = NumeralPrior(counts, smoothing)
    a = prior.choose(prev, options, Random(seed))
    assert a in options
    assert a == prior.choose(prev, tuple(options), Random(seed))


@given(COUNTS, SMOOTHING)
def test_dict_and_json_round_trip(counts: Counts, smoothing: float) -> None:
    prior = NumeralPrior(counts, smoothing)
    assert NumeralPrior.from_dict(prior.to_dict()) == prior
    assert NumeralPrior.from_dict(json.loads(json.dumps(prior.to_dict()))) == prior


@given(COUNTS)
def test_counts_are_a_copy(counts: Counts) -> None:
    prior = NumeralPrior(counts)
    copy = prior.counts
    copy.setdefault("V", {})["I"] = 1e9
    assert prior.counts.get("V", {}).get("I", 0.0) != 1e9 or counts.get("V", {}).get("I") == 1e9


@pytest.mark.parametrize("bad", [math.nan, math.inf, -1.0])
def test_bad_counts_are_rejected(bad: float) -> None:
    with pytest.raises(ValueError, match="counts"):
        NumeralPrior({"V": {"I": bad}})


@pytest.mark.parametrize("bad", [math.nan, math.inf, 0.0, -1.0])
def test_bad_smoothing_is_rejected(bad: float) -> None:
    with pytest.raises(ValueError, match="smoothing"):
        NumeralPrior({}, bad)


def test_unseen_context_is_uniform() -> None:
    prior = bach_prior()
    options = ("I", "IV", "V", HOLD)
    assert [prior.probability("no-such-chord", o, options) for o in options] == [0.25] * 4


def test_bach_prior_matches_bach_habits() -> None:
    prior = bach_prior()
    after_v = ("I", "vi", "IV", "ii")
    assert prior.probability("V", "I", after_v) > 0.5  # authentic motion dominates
    assert prior.probability("V", "IV", after_v) < 0.1  # retrogression is rare
    assert prior.probability("^", "I", ("I", "V", "IV")) > 0.8  # pieces open on the tonic


def test_fit_on_bach_sample_counts_every_position() -> None:
    scores = [chorale(n) for n in SAMPLE[:6]]
    scores = [s for s in scores if len(s.voices) == 4]
    prior = NumeralPrior.fit(scores, errors="skip")
    encodable = []
    for s in scores:
        try:
            encodable.append(ProgressionVoicing(s).encode(s)[0])
        except ValueError:
            continue
    total = sum(sum(row.values()) for row in prior.counts.values())
    assert total == sum(len(e) for e in encodable)
    assert sum(prior.counts["^"].values()) == len(encodable)


def test_fit_empty_corpus_is_uniform() -> None:
    prior = NumeralPrior.fit([])
    assert prior.counts == {}
    assert prior.probability("^", "I", ("I", "V")) == 0.5


# ---------------------------------------------------------------- genome with a prior


@pytest.mark.parametrize("name", SAMPLE[:8])
def test_prior_genome_draws_valid_genotypes(name: str) -> None:
    s = chorale(name)
    if len(s.voices) != 4:
        pytest.skip("not four voices")
    try:
        genome = ProgressionVoicing(s, prior=bach_prior())
    except ValueError as exc:
        pytest.skip(str(exc))
    rng = Random(0)
    for draw in (genome.random, genome.harmonic):
        g = draw(rng)
        for i, n in enumerate(g[0]):
            assert n in genome.numerals(i)
        score = genome.decode(g)
        assert len(score.voices) == 4


@pytest.mark.parametrize("name", SAMPLE[:4])
def test_prior_holds_chords_like_bach(name: str) -> None:
    s = chorale(name)
    if len(s.voices) != 4:
        pytest.skip("not four voices")
    try:
        plain, biased = ProgressionVoicing(s), ProgressionVoicing(s, prior=bach_prior())
    except ValueError as exc:
        pytest.skip(str(exc))

    def holds(genome: ProgressionVoicing) -> float:
        rng = Random(1)
        draws = [genome.random(rng)[0] for _ in range(30)]
        return sum(n == HOLD for d in draws for n in d) / sum(len(d) for d in draws)

    # Bach holds the chord under about a third of melody notes; uniform random draws
    # hold only when the hold is drawn among the several allowed numerals.
    assert holds(biased) > holds(plain)


# ---------------------------------------------------------------- PhraseCadence


def _sample_scores() -> list[Score]:
    out = []
    for n in SAMPLE:
        s = chorale(n)
        if len(s.voices) == 4:
            out.append(s)
    return out


def test_bach_rarely_fails_phrase_cadence() -> None:
    n = v = 0
    for s in _sample_scores():
        r = PhraseCadence()(s)
        n += r.opportunities
        v += len(r.violations)
    assert n > 50
    assert v / n < 0.15


@pytest.mark.parametrize("name", SAMPLE[:10])
def test_phrase_cadence_bounds_and_locations(name: str) -> None:
    s = chorale(name)
    ctx = Context(s)
    r = PhraseCadence().check(ctx)
    # The melody's last fermata is the final cadence (FinalCadence), even when the
    # lower voices move on under it (BWV 38.6).
    assert r.opportunities <= max(0, len(ctx.fermatas) - 1)
    offsets = [vt.offset for vt in ctx.verticalities]
    for viol in r.violations:
        assert viol.offset in offsets
        assert viol.message.startswith("phrase cadence approached from ")


@pytest.mark.parametrize("name", SAMPLE[:10])
@pytest.mark.parametrize("by", ["m2", "-M3", "P5"])
def test_phrase_cadence_transposition_invariant(name: str, by: str) -> None:
    s = chorale(name)
    try:
        t = s + Interval(by)
    except ValueError:
        pytest.skip("transposition overflows")
    a, b = PhraseCadence()(s), PhraseCadence()(t)
    assert (a.opportunities, len(a.violations)) == (b.opportunities, len(b.violations))
    assert [v.offset for v in a.violations] == [v.offset for v in b.violations]


def test_phrase_cadence_is_in_chorale_rules_once() -> None:
    names = [r.name for r in chorale_rules()]
    assert names.count("phrase-cadence") == 1
    assert "phrase-cadence" not in [r.name for r in chorale_rules(interior_cadences=False)]
    assert chorale_rules(phrase_cadence=2.0).weights[-1] == 2.0
    with pytest.raises(KeyError):
        chorale_rules(interior_cadences=False, phrase_cadence=2.0)


PITCHES = st.sampled_from([Pitch(p) for p in ("C3", "E3", "G3", "B3", "D4", "F4", "A4", "C5")])


@st.composite
def fermata_scores(draw: st.DrawFn) -> Score:
    """Random homorhythmic scores of 1-4 voices with fermatas sprinkled in."""
    n_voices = draw(st.integers(1, 4))
    length = draw(st.integers(1, 10))
    marks = draw(st.lists(st.booleans(), min_size=length, max_size=length))
    voices = []
    for _ in range(n_voices):
        ps = draw(st.lists(PITCHES, min_size=length, max_size=length))
        voices.append(
            Voice([Note(p, Duration(1, 4), fermata=m) for p, m in zip(ps, marks, strict=True)])
        )
    key = draw(st.sampled_from(["C major", "A minor", "F major"]))
    return Score(voices, key=key)


@settings(suppress_health_check=[HealthCheck.too_slow])
@given(fermata_scores())
def test_phrase_cadence_never_crashes(s: Score) -> None:
    r = PhraseCadence()(s)
    assert 0 <= len(r.violations) <= r.opportunities
    assert 0 <= r.score <= 1
