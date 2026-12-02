"""Audit: invariances and robustness of musicai.fitness (bug hunt, 2026-12)."""

import math
from collections import Counter
from collections.abc import Iterable
from functools import cache

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from musicai.fitness import (
    Context,
    MelodicIntervals,
    NGramModel,
    RuleSet,
    ScaleDegrees,
    StyleModel,
    Violation,
    chorale_rules,
    default_viewpoints,
)
from musicai.score import Note, Rest, Score, Voice
from musicai.theory import Duration, Interval, Key
from tests.strategies import whole_pitches

RULES = chorale_rules()
SAMPLE = [
    "bach/bwv269",
    "bach/bwv347",
    "bach/bwv153.1",
    "bach/bwv86.6",
    "bach/bwv267",
    "bach/bwv281",
    "bach/bwv17.7",
    "bach/bwv40.8",
    "bach/bwv38.6",
    "bach/bwv248.12-2",
    "bach/bwv1.6",
    "bach/bwv10.7",
    "bach/bwv101.7",
    "bach/bwv102.7",
    "bach/bwv103.6",
    "bach/bwv104.6",
    "bach/bwv108.6",
    "bach/bwv11.6",
    "bach/bwv110.7",
    "bach/bwv111.6",
    "bach/bwv113.8",
    "bach/bwv114.7",
    "bach/bwv115.6",
    "bach/bwv116.6",
    "bach/bwv117.4",
    "bach/bwv119.9",
    "bach/bwv12.7",
    "bach/bwv121.6",
    "bach/bwv122.6",
    "bach/bwv123.6",
]


@cache
def chorale(name: str) -> Score:
    pytest.importorskip("music21")
    from musicai.io import load_chorale  # noqa: PLC0415

    try:
        return load_chorale(name)
    except Exception as exc:
        pytest.skip(f"{name}: {exc}")


def four_voice(name: str) -> Score:
    s = chorale(name)
    if len(s.voices) != 4:
        pytest.skip("not four voices")
    return s


Key3 = tuple[str, object, tuple[int, ...]]


def signature(report_violations: Iterable[Violation]) -> Counter[Key3]:
    return Counter((v.rule, v.offset, tuple(v.voices)) for v in report_violations)


def keep(vs: Iterable[Violation]) -> list[Violation]:
    """Drop range violations, which depend on absolute pitch."""
    return [v for v in vs if v.rule != "range"]


# ---------------------------------------------------------------- reports


@pytest.mark.parametrize("name", SAMPLE)
class TestChoraleReports:
    def test_report_is_consistent(self, name: str) -> None:
        s = four_voice(name)
        report = RULES.evaluate(s)
        assert 0 <= report.fitness <= 1
        weight = {r.name: w for r, w in zip(RULES.rules, RULES.weights, strict=True)}
        assert report.penalty == pytest.approx(sum(weight[v.rule] for v in report.violations))
        end = s.duration
        n_voices = len(s.voices)
        for v in report.violations:
            assert v.offset.value >= 0
            assert v.offset.value <= end.value
            assert all(0 <= k < n_voices for k in v.voices)
            assert v.message
        for score in report.scores:
            assert 0 <= score <= 1

    def test_transposition_invariance(self, name: str) -> None:
        s = four_voice(name)
        base = RULES.evaluate(s)
        for i in (Interval("M2"), Interval("-m3")):
            try:
                t = s + i
            except ValueError:
                continue
            moved = RULES.evaluate(t)
            assert signature(keep(moved.violations)) == signature(keep(base.violations)), i

    def test_deterministic(self, name: str) -> None:
        s = four_voice(name)
        a = RULES.evaluate(s)
        b = RULES.evaluate(Score(s.parts, meter=s.meter_map, key=s.key_map))
        assert signature(a.violations) == signature(b.violations)
        assert a.fitness == b.fitness

    def test_context_shapes(self, name: str) -> None:
        s = four_voice(name)
        ctx = Context(s)
        n = len(ctx.verticalities)
        for seq in (ctx.keys, ctx.pitches, ctx.full, ctx.on_beat, ctx.chords, ctx.harmonies):
            assert len(seq) == n
        assert len(ctx.functions) == n
        assert len(ctx.nonchord) == n
        for row, nct in zip(ctx.pitches, ctx.nonchord, strict=True):
            assert len(row) == len(s.voices)
            assert all(0 <= k < len(row) for k in nct)

    def test_time_scaling_invariance(self, name: str) -> None:
        s = four_voice(name)
        if str(s.meter) != "4/4" or s.meter_map.changes:
            pytest.skip("4/4 only")
        doubled = Score(
            [v * 2 for v in s.voices],
            meter="4/2",
            pickup=s.meter_map.pickup * 2 if s.meter_map.pickup else None,
            key=s.key,
        )
        a = RULES.evaluate(s)
        b = RULES.evaluate(doubled)
        sig_a = Counter((v.rule, v.offset.value * 2, tuple(v.voices)) for v in a.violations)
        sig_b = Counter((v.rule, v.offset.value, tuple(v.voices)) for v in b.violations)
        assert sig_a == sig_b


# ---------------------------------------------------------------- robustness on odd input


@st.composite
def small_scores(draw: st.DrawFn) -> Score:
    n_voices = draw(st.integers(1, 5))
    length = draw(st.integers(1, 8))
    voices = []
    for _ in range(n_voices):
        evs: list[Note | Rest] = []
        for _ in range(length):
            if draw(st.integers(0, 6)) == 0:
                evs.append(Rest(Duration(1, 4)))
            else:
                p = draw(whole_pitches.filter(lambda p: 2 <= p.octave <= 5))
                evs.append(Note(p, Duration(1, 4), fermata=draw(st.integers(0, 9)) == 0))
        voices.append(Voice(evs))
    key = draw(st.sampled_from(["C major", "A minor", "Eb major", "F# minor", "D dorian"]))
    meter = draw(st.sampled_from(["4/4", "3/4", "6/8", "2/2"]))
    return Score(voices, key=key, meter=meter)


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(small_scores())
def test_rules_never_crash(s: Score) -> None:
    report = RULES.evaluate(s)
    assert 0 <= report.fitness <= 1
    assert report.penalty >= 0
    assert math.isfinite(report.fitness)
    penalty = chorale_rules(aggregate="penalty").evaluate(s)
    assert 0 < penalty.fitness <= 1


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(small_scores())
def test_context_never_crashes(s: Score) -> None:
    ctx = Context(s)
    _ = (ctx.harmonies, ctx.functions, ctx.motions, ctx.fermatas, ctx.pairs, ctx.leading_tone)
    _ = ctx.last_full


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(small_scores())
def test_viewpoints_never_crash(s: Score) -> None:
    for vp in default_viewpoints():
        for seq in vp.sequences(Context(s)):
            for tok in seq:
                assert isinstance(tok.symbol, str)
                assert tok.symbol


def test_empty_ruleset() -> None:
    rs = RuleSet([])
    s = Score([Voice("C4w")])
    assert rs.evaluate(s).fitness == rs.empty


def test_rests_only() -> None:
    s = Score([Voice("rw"), Voice("rw"), Voice("rw"), Voice("rw")])
    assert 0 <= RULES.evaluate(s).fitness <= 1


def test_single_chord() -> None:
    s = Score([Voice("C5w"), Voice("E4w"), Voice("G3w"), Voice("C3w")], key="C major")
    report = RULES.evaluate(s)
    assert 0 <= report.fitness <= 1


@pytest.mark.parametrize(
    ("upper", "lower", "parallel"),
    [
        ("G4q A4q", "C4q D4q", True),  # P5 -> P5
        ("C5q D5q", "C4q D4q", True),  # P8 -> P8
        ("G4q A4q", "C4q E4q", False),  # P5 -> P4... not parallel
        ("G4q G4q", "C4q C4q", False),  # repeated, not motion
        ("A4q G4q", "D4q C4q", True),
        ("G4q D5q", "C4q G4q", True),  # P5 -> P5 by leap
        ("D5q C5q", "G4q F4q", True),
        ("E5q D5q", "A4q G4q", True),
        ("G4q F#4q", "C4q B3q", True),
        ("F4q G4q", "Bb3q C4q", True),
        ("G4q Ab4q", "C4q Db4q", True),
        ("G4q A4q", "C3q D3q", True),  # compound P12 -> P12
        ("G4q Ab4q", "C4q D4q", False),  # P5 -> d5
        ("Gb4q Ab4q", "C4q D4q", False),  # d5 -> P5 (unequal fifths)
    ],
)
def test_parallel_perfects_table(upper: str, lower: str, parallel: bool) -> None:
    from musicai.fitness import ParallelPerfects  # noqa: PLC0415

    s = Score([Voice(upper), Voice(lower)], key="C major")
    result = ParallelPerfects().check(Context(s))
    assert bool(result.violations) == parallel, (upper, lower)


def test_parallel_perfects_is_voice_order_free() -> None:
    from musicai.fitness import ParallelPerfects  # noqa: PLC0415

    a = Score([Voice("C5q D5q"), Voice("E4q F4q"), Voice("G3q G3q"), Voice("C3q D3q")])
    b = Score([Voice("C5q D5q"), Voice("G3q G3q"), Voice("E4q F4q"), Voice("C3q D3q")])
    ra = ParallelPerfects().check(Context(a))
    rb = ParallelPerfects().check(Context(b))
    assert len(ra.violations) == len(rb.violations)


# ---------------------------------------------------------------- statistics


@given(
    st.lists(st.lists(st.sampled_from("abcde"), min_size=1, max_size=12), min_size=1, max_size=8),
    st.integers(1, 4),
    st.lists(st.sampled_from("abcdefz"), min_size=0, max_size=10),
)
def test_ngram_surprisals_finite(seqs: list[list[str]], order: int, probe: list[str]) -> None:
    m = NGramModel.fit(seqs, order=order)
    out = m.surprisals(probe)
    assert len(out) == len(probe)
    assert all(math.isfinite(b) and b > 0 for b in out)
    if probe:
        assert m.cross_entropy([probe]) == pytest.approx(sum(out) / len(out))
    assert NGramModel.from_dict(m.to_dict()).surprisals(probe) == out


@given(
    st.lists(st.lists(st.sampled_from("abcd"), min_size=1, max_size=10), min_size=1, max_size=6),
    st.integers(1, 4),
    st.lists(st.sampled_from("abcd"), max_size=4),
)
def test_ngram_distribution(seqs: list[list[str]], order: int, context: list[str]) -> None:
    m = NGramModel.fit(seqs, order=order)
    vocab = sorted(m.vocabulary)
    total = sum(m.probability(s, context) for s in vocab)
    unseen = m.probability("never-seen", context)
    assert total + unseen == pytest.approx(1.0)
    assert 0 < unseen < 1


def _tunes() -> list[Score]:
    texts = [
        "C4q D4q E4q F4q G4h E4h",
        "E4q D4q C4q D4q E4h C4h",
        "G4q F4q E4q D4q C4w",
        "C4q E4q G4q E4q D4h C4h",
        "D4q E4q F4q E4q D4h C4h",
    ]
    return [Score([Voice(t)], key="C major") for t in texts]


@given(st.sampled_from(["M2", "-m3", "P4", "-P5", "A1"]))
def test_style_is_transposition_invariant(i: str) -> None:
    style = StyleModel.fit(_tunes(), [ScaleDegrees(), MelodicIntervals()], order=2, folds=2)
    probe = Score([Voice("C4q E4q D4q F4q E4w")], key="C major")
    moved = probe + Interval(i)
    a = style.cross_entropy(probe)
    b = style.cross_entropy(moved)
    assert a.keys() == b.keys()
    for k in a:
        assert a[k] == pytest.approx(b[k]), k


def test_style_on_empty_and_rest_scores() -> None:
    style = StyleModel.fit(_tunes(), [ScaleDegrees(), MelodicIntervals()], order=2, folds=2)
    for s in (Score([Voice("rw")], key="C major"), Score([Voice("C4w")], key="C major")):
        xent = style.cross_entropy(s)
        for v in xent.values():
            assert math.isnan(v) or math.isfinite(v)
        report = style.rule_set().evaluate(s)
        assert 0 <= report.fitness <= 1


def test_style_save_load(tmp_path: object) -> None:
    from pathlib import Path  # noqa: PLC0415

    style = StyleModel.fit(_tunes(), default_viewpoints(), order=3, folds=2)
    path = Path(str(tmp_path)) / "m.json"
    style.save(path)
    back = StyleModel.load(path)
    probe = Score([Voice("C4q E4q D4q F4q E4w")], key="C major")
    assert back.thresholds == style.thresholds
    assert back.cross_entropy(probe) == style.cross_entropy(probe)


@pytest.mark.parametrize("name", SAMPLE[:8])
def test_viewpoints_on_chorales_are_key_relative(name: str) -> None:
    s = four_voice(name)
    try:
        t = s + Interval("M2")
    except ValueError:
        pytest.skip("transposition overflows")
    for vp in default_viewpoints():
        a = [[tok.symbol for tok in seq] for seq in vp.sequences(Context(s))]
        b = [[tok.symbol for tok in seq] for seq in vp.sequences(Context(t))]
        assert a == b, vp.label


def test_chord_identification_vs_pitch_spelling() -> None:
    # A dominant seventh spelled with an enharmonic seventh is not a dominant seventh.
    s = Score([Voice("F4w"), Voice("D4w"), Voice("B3w"), Voice("G2w")], key="C major")
    t = Score([Voice("E#4w"), Voice("D4w"), Voice("B3w"), Voice("G2w")], key="C major")
    a, b = Context(s).chords[0], Context(t).chords[0]
    assert a is not None
    assert a.quality is not None
    assert b is None or b.quality != a.quality


def test_key_change_respected() -> None:
    from musicai.theory import KeyMap, Offset  # noqa: PLC0415

    km = KeyMap(Key("C major"), changes={Offset(1): Key("G major")})
    s = Score([Voice("C5w D5w")], key=km)
    ctx = Context(s)
    assert ctx.keys[0] == Key("C major")
    assert ctx.keys[1] == Key("G major")


ordinary = whole_pitches.filter(lambda p: abs(p.alter) <= 1 and 2 <= p.octave <= 5)


@st.composite
def ordinary_scores(draw: st.DrawFn) -> Score:
    """Like small_scores, but single sharps and flats only (past findings T3 and T4)."""
    n_voices = draw(st.integers(1, 5))
    length = draw(st.integers(1, 10))
    voices = []
    for _ in range(n_voices):
        evs: list[Note | Rest] = []
        for _ in range(length):
            d = draw(st.sampled_from([Duration(1, 8), Duration(1, 4), Duration(1, 2)]))
            if draw(st.integers(0, 6)) == 0:
                evs.append(Rest(d))
            else:
                evs.append(Note(draw(ordinary), d, fermata=draw(st.integers(0, 9)) == 0))
        voices.append(Voice(evs))
    key = draw(
        st.sampled_from(["C major", "A minor", "Eb major", "F# minor", "D dorian", "B major"])
    )
    meter = draw(st.sampled_from(["4/4", "3/4", "6/8", "2/2", "5/4"]))
    return Score(voices, key=key, meter=meter)


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(ordinary_scores())
def test_rules_never_crash_ordinary(s: Score) -> None:
    report = RULES.evaluate(s)
    assert 0 <= report.fitness <= 1
    for v in report.violations:
        assert 0 <= v.offset.value <= s.duration.value
        assert all(0 <= k < len(s.voices) for k in v.voices)


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(ordinary_scores())
def test_analysis_never_crashes_ordinary(s: Score) -> None:
    ctx = Context(s)
    _ = (ctx.harmonies, ctx.functions, ctx.motions, ctx.fermatas, ctx.pairs, ctx.leading_tone)
    for vp in default_viewpoints():
        for seq in vp.sequences(ctx):
            assert all(tok.symbol for tok in seq)


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(ordinary_scores(), st.sampled_from(["M2", "-m3", "P4"]))
def test_rules_transposition_invariant_ordinary(s: Score, i: str) -> None:
    try:
        t = s + Interval(i)
    except ValueError:
        return
    a = signature(keep(RULES.evaluate(s).violations))
    b = signature(keep(RULES.evaluate(t).violations))
    assert a == b
