"""Tests for the chorale rules, rule sets and reports."""

import pickle

import pytest

from musicai.fitness import (
    AugmentedLeap,
    CompleteChord,
    Context,
    FinalCadence,
    HarmonicFunction,
    Harmony,
    HiddenPerfects,
    LeadingToneDoubling,
    LeadingToneResolution,
    LeapRecovery,
    LeapSize,
    OpeningChord,
    ParallelPerfects,
    PhraseCadence,
    PhraseEnding,
    Rule,
    RuleResult,
    RuleSet,
    SeventhResolution,
    SixFour,
    Spacing,
    Violation,
    VoiceCrossing,
    VoiceOverlap,
    VoiceRanges,
    chorale_rules,
)
from musicai.score import Score, Voice, VoiceRange
from musicai.theory import Interval, Offset, Pitch


def satb(s: str, a: str, t: str, b: str, *, key: str = "C major", meter: str = "4/4") -> Score:
    return Score(Voice(s) | Voice(a) | Voice(t) | Voice(b), key=key, meter=meter)


#: A clean I–IV–V–I cadence in C.
CLEAN = satb("E5q F5q D5q C5q^", "C5q C5q B4q C5q^", "G4q A4q G4q E4q^", "C3q F3q G3q C3q^")


# ---------------------------------------------------------------- results and reports
def test_rule_result_score() -> None:
    v = Violation("x", Offset(0), (0,), "m")
    assert RuleResult("x", 4, (v,)).score == 0.75
    assert RuleResult("x", 0, ()).score == 1.0
    heavy = Violation("x", Offset(0), (0,), "m", severity=10)
    assert RuleResult("x", 4, (heavy,)).score == 0.0  # capped at n


def test_clean_cadence_scores_one() -> None:
    report = chorale_rules().evaluate(CLEAN)
    assert report.fitness == 1.0
    assert report.violations == ()
    assert report.penalty == 0
    assert chorale_rules(aggregate="penalty")(CLEAN) == 1.0


def test_report_access_and_text() -> None:
    report = chorale_rules().evaluate(CLEAN)
    assert report["parallel-perfects"].rule == "parallel-perfects"
    assert len(report) == 19
    assert len(report.scores) == 19
    assert next(iter(report)).rule == "range"
    text = str(report)
    assert "fitness" in text
    assert "parallel-perfects" in text


def test_aggregates_differ() -> None:
    bad = satb("G4q A4q", "C4q D4q", "E3q F3q", "C3q D3q")
    ratio = chorale_rules().evaluate(bad)
    penalty = chorale_rules(aggregate="penalty").evaluate(bad)
    assert ratio.penalty == penalty.penalty > 0
    assert penalty.fitness == 1 / (1 + penalty.penalty)
    assert ratio.fitness == pytest.approx(ratio.weighted_sum / 19)


def test_ruleset_validation() -> None:
    with pytest.raises(ValueError, match="unique"):
        RuleSet([LeapSize(), LeapSize()])
    with pytest.raises(ValueError, match="non-negative"):
        RuleSet({LeapSize(): -1})
    with pytest.raises(TypeError):
        RuleSet(["leap"])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="aggregate"):
        RuleSet([LeapSize()], aggregate="mean")
    with pytest.raises(KeyError):
        chorale_rules(no_such_rule=1)
    with pytest.raises(KeyError):
        chorale_rules().with_weight("nope", 1)


def test_ruleset_weights_and_repr() -> None:
    rules = chorale_rules(parallel_perfects=4, aggregate="penalty")
    assert rules.aggregate == "penalty"
    assert dict(zip([r.name for r in rules], rules.weights, strict=True))["parallel-perfects"] == 4
    assert rules.with_weight("parallel-perfects", 1).aggregate == "penalty"
    assert "parallel-perfects: 4" in repr(rules)
    assert RuleSet({LeapSize(): 0}).evaluate(CLEAN).fitness == 1.0


def test_values_pickle() -> None:
    v = Violation("leap-size", Offset(1, 4), (2,), "leap")
    assert pickle.loads(pickle.dumps(v)) == v
    r = RuleResult("leap-size", 3, (v,))
    assert pickle.loads(pickle.dumps(r)) == r
    report = chorale_rules().evaluate(CLEAN)
    assert pickle.loads(pickle.dumps(report)).fitness == report.fitness
    assert pickle.loads(pickle.dumps(ParallelPerfects())) == ParallelPerfects()


def test_rules_are_hashable_values() -> None:
    assert LeapSize() == LeapSize()
    assert LeapSize(Interval("M9")) != LeapSize()
    assert len({LeapSize(), LeapSize(), Spacing()}) == 2
    assert all(isinstance(r, Rule) for r in chorale_rules())


# ---------------------------------------------------------------- context
def test_context_basics() -> None:
    ctx = Context(CLEAN)
    assert len(ctx.verticalities) == 4
    assert ctx.full == (True,) * 4
    assert ctx.on_beat == (True,) * 4
    assert ctx.functions == (
        HarmonicFunction.TONIC,
        HarmonicFunction.SUBDOMINANT,
        HarmonicFunction.DOMINANT,
        HarmonicFunction.TONIC,
    )
    assert ctx.fermatas == (3,)
    assert ctx.last_full == 3
    assert ctx.leading_tone(0).name == "B"


def test_context_without_key_defaults_to_c_major() -> None:
    ctx = Context(Score(Voice("C5w") | Voice("C3w")))
    assert ctx.keys[0].tonic.name == "C"


def test_harmonies_set_aside_passing_tone() -> None:
    # The alto's D4 passes between E4 and C4 off the beat.
    s = satb("C5q C5q", "E4e D4e C4q", "G3q A3q", "C3q F3q")
    ctx = Context(s)
    i = 1  # the off-beat verticality
    chord = ctx.chords[i]
    assert chord is not None
    assert chord.quality is None
    assert ctx.harmonies[i] is not None
    assert ctx.nonchord[i] == (1,)


def test_harmonies_set_aside_suspension() -> None:
    # 4-3 suspension over the dominant: the soprano's C5 is held over G and falls to B4.
    s = satb("C5q C5q B4h", "E4q D4q D4h", "G3q G3q G3h", "C3q G2q G2h")
    ctx = Context(s)
    chord, harmony = ctx.chords[1], ctx.harmonies[1]
    assert chord is not None
    assert chord.quality is None
    assert harmony is not None
    assert harmony.root is not None
    assert harmony.root.name == "G"
    assert 0 in ctx.nonchord[1]
    assert len(Harmony()(s)) == 0


def test_function_of_diminished_leading_tone_chord() -> None:
    s = satb("D5q C5q", "F4q E4q", "B3q G3q", "B2q C3q")
    assert Context(s).functions[0] is HarmonicFunction.DOMINANT


# ---------------------------------------------------------------- individual rules
def test_voice_ranges() -> None:
    r = VoiceRanges()(satb("C6q", "C4q", "C3q", "C3q"))
    assert [v.voices for v in r] == [(0,)]
    assert r.opportunities == 4
    narrow = VoiceRanges(ranges=(VoiceRange("C4", "C5"),) * 2)
    assert narrow(Score(Voice("C4q") | Voice("C4q"))).score == 1.0
    assert VoiceRanges()(Score(Voice("C4q") | Voice("C3q"))).opportunities == 0  # not 4 voices


def test_leap_size() -> None:
    assert len(LeapSize()(Score([Voice("C4q C5q")]))) == 0
    assert len(LeapSize()(Score([Voice("C4q D5q")]))) == 1
    assert len(LeapSize(Interval("M9"))(Score([Voice("C4q D5q")]))) == 0
    assert LeapSize()(Score([Voice("C4q rq D5q")])).opportunities == 0  # a rest breaks it


def test_augmented_leap() -> None:
    assert len(AugmentedLeap()(Score([Voice("C4q C#4q")]))) == 0  # chromatic semitone
    assert len(AugmentedLeap()(Score([Voice("B3q F4q")]))) == 0  # d5 allowed by default
    assert len(AugmentedLeap(diminished=True)(Score([Voice("B3q F4q")]))) == 1
    assert len(AugmentedLeap(diminished=True)(Score([Voice("C4q Cb5q")]))) == 0  # d8 exempt


def test_leap_recovery() -> None:
    assert LeapRecovery()(Score([Voice("C4q A4q B4q")])).score == 0.0
    assert LeapRecovery()(Score([Voice("C4q A4q G4q")])).score == 1.0
    assert LeapRecovery()(Score([Voice("C4q G4q A4q")])).opportunities == 0  # a fifth
    assert LeapRecovery()(Score([Voice("C3q C4q D4q")])).opportunities == 0  # octave
    assert len(LeapRecovery(octaves=True)(Score([Voice("C3q C4q D4q")]))) == 1
    assert LeapRecovery()(Score([Voice("C4q A4q rq B4q")])).opportunities == 0


def test_crossing_and_overlap() -> None:
    assert len(VoiceCrossing()(Score(Voice("C4q") | Voice("C4q")))) == 0  # unison is fine
    up = VoiceOverlap()(Score(Voice("E4q F4q") | Voice("C4q F4q")))
    assert [v.message for v in up] == ["voice 1 moves above the previous note of voice 0"]
    held = Score(Voice("E4h") | Voice("C4q D4q"))
    assert len(VoiceOverlap()(held)) == 0


def test_spacing() -> None:
    assert len(Spacing()(satb("E5q", "C4q", "G3q", "C3q"))) == 1
    wide_bass = satb("G4q", "E4q", "C4q", "C2q")
    assert len(Spacing()(wide_bass)) == 0
    assert len(Spacing(bass=Interval("P12"))(wide_bass)) == 1


def test_parallel_perfects() -> None:
    octaves = Score(Voice("C5q D5q") | Voice("C4q D4q"))
    assert [v.message for v in ParallelPerfects()(octaves)] == [
        "parallel octaves between voices 0 and 1"
    ]
    contrary = Score(Voice("G4q D5q") | Voice("C4q G3q"))  # P5 to P12 by contrary motion
    assert len(ParallelPerfects()(contrary)) == 1
    held = Score(Voice("G4q G4q") | Voice("C4q C4q"))
    assert ParallelPerfects()(held).opportunities == 0
    d5_p5 = Score(Voice("F4q G4q") | Voice("B3q C4q"))
    assert len(ParallelPerfects()(d5_p5)) == 0


def test_hidden_perfects() -> None:
    step = Score(Voice("B4q C5q") | Voice("E4q E4q") | Voice("G3q C3q"))
    assert len(HiddenPerfects()(step)) == 0  # contrary motion
    by_step = Score(Voice("B4q C5q") | Voice("E4q E4q") | Voice("G2q C3q"))
    assert len(HiddenPerfects()(by_step)) == 0  # soprano moves by step
    assert HiddenPerfects()(Score([Voice("C4q D4q")])).opportunities == 0


def test_harmony() -> None:
    assert len(Harmony()(CLEAN)) == 0
    cluster = satb("D5q", "C5q", "B4q", "C3q")
    assert len(Harmony()(cluster)) == 1


def test_leading_tone_rules() -> None:
    good = satb("B4q C5q", "D4q E4q", "G3q G3q", "G2q C3q")
    assert len(LeadingToneResolution()(good)) == 0
    assert LeadingToneResolution()(good).opportunities == 1
    inner = satb("D5q C5q", "B4q G4q", "G3q E4q", "G2q C3q")  # alto falls: fine
    assert len(LeadingToneResolution()(inner)) == 0
    assert len(LeadingToneResolution(voices="all")(inner)) == 1
    with pytest.raises(ValueError, match="voices"):
        LeadingToneResolution(voices="inner")(inner)
    assert len(LeadingToneDoubling()(good)) == 0


def test_seventh_resolution_holds_common_tone() -> None:
    held = satb("F4q F4q", "D4q D4q", "B3q A3q", "G2q D3q")  # V7 to ii: F stays
    assert SeventhResolution()(held).opportunities == 0


def test_opening_and_final_chords() -> None:
    assert len(OpeningChord()(CLEAN)) == 0
    assert FinalCadence()(CLEAN).opportunities == 2
    plagal = satb("C5q C5q^", "A4q G4q^", "F4q E4q^", "F3q C3q^")
    assert len(FinalCadence()(plagal)) == 0
    weak = satb("E5q C5q^", "C5q G4q^", "E4q E4q^", "A3q C3q^")  # vi–I
    assert [v.message for v in FinalCadence()(weak)] == [
        "the final chord is approached from A minor"
    ]
    assert OpeningChord()(Score([Voice("rq")])).opportunities == 0


def test_phrase_ending() -> None:
    s = satb("E5q^ E5q D5q C5q^", "C5q C5q B4q C5q^", "G4q G4q G4q E4q^", "E3q C3q G3q C3q^")
    r = PhraseEnding()(s)
    assert r.opportunities == 1
    assert [v.message for v in r] == ["phrase ends on C major"]  # first inversion


# Interior phrase endings (the first fermata), each followed by a final C major chord.
CADENCES = [
    # (case, soprano, alto, tenor, bass, cadential?)
    ("V-I authentic", "D5q C5q^ C5h", "B4q G4q G4h", "G4q E4q E4h", "G2q C3q C3h", True),
    ("V/V-V in G", "A4q B4q^ C5h", "F#4q G4q G4h", "D4q D4q E4h", "D3q G2q C3h", True),
    ("vii°-I", "D5q C5q^ C5h", "F4q E4q G4h", "B3q C4q E4h", "D3q C3q C3h", True),
    ("IV-I plagal", "C5q C5q^ C5h", "A4q G4q G4h", "F4q E4q E4h", "F3q C3q C3h", True),
    ("I-V half", "C5q B4q^ C5h", "G4q G4q G4h", "E4q D4q E4h", "C3q G2q C3h", True),
    ("IV-V half", "C5q B4q^ C5h", "A4q G4q G4h", "F4q D4q E4h", "F3q G3q C3h", True),
    ("V-vi deceptive", "D5q C5q^ C5h", "B4q A4q G4h", "G4q E4q E4h", "G2q A2q C3h", True),
    ("iii-I", "B4q C5q^ C5h", "G4q G4q G4h", "E4q E4q E4h", "E3q C3q C3h", False),
    ("vi-V", "C5q B4q^ C5h", "A4q G4q G4h", "E4q D4q E4h", "A2q G2q C3h", False),
]


@pytest.mark.parametrize(("case", "s", "a", "t", "b", "ok"), CADENCES, ids=[c[0] for c in CADENCES])
def test_phrase_cadence(case: str, s: str, a: str, t: str, b: str, ok: bool) -> None:
    r = PhraseCadence()(satb(s, a, t, b))
    assert r.opportunities == 1
    assert (not r.violations) == ok, [v.message for v in r]


def test_phrase_cadence_deceptive_in_minor() -> None:
    s = satb("B4q C5q^ A4h", "G#4q A4q E4h", "D4q C4q C4h", "E3q F3q A2h", key="A minor")
    r = PhraseCadence()(s)
    assert (r.opportunities, len(r.violations)) == (1, 0)


def test_phrase_cadence_message_and_scope() -> None:
    r = PhraseCadence()(satb(*CADENCES[-2][1:5]))
    assert [v.message for v in r] == [
        "phrase cadence approached from E minor (root falls a major third to C major)"
    ]
    # The final fermata belongs to FinalCadence; no fermata means nothing to check.
    assert PhraseCadence()(satb("B4q C5q^", "G4q G4q^", "E4q E4q^", "E3q C3q^")).opportunities == 0
    assert PhraseCadence()(satb("B4q C5q", "G4q G4q", "E4q E4q", "E3q C3q")).opportunities == 0
    assert PhraseCadence() in chorale_rules().rules
    assert PhraseCadence() not in chorale_rules(interior_cadences=False).rules


def test_violations_are_sorted_and_located() -> None:
    bad = satb("G4q A4q B4q", "C4q D4q E4q", "E3q F3q G3q", "C3q D3q E3q")
    vs = chorale_rules().evaluate(bad).violations
    assert list(vs) == sorted(vs, key=lambda v: (v.offset, v.rule, v.voices))
    assert all(isinstance(v.offset, Offset) for v in vs)


def test_motions_skip_rests_and_chords() -> None:
    ctx = Context(Score([Voice("C4q rq E4q <C4 E4>q F4q")]))
    assert [str(m.interval) for m in ctx.motions[0]] == []  # rests and chords break motion
    pitches = Context(Score([Voice("<C4 E4>q")])).pitches
    assert pitches == ((Pitch("E4"),),)


def test_complete_chord() -> None:
    assert len(CompleteChord()(CLEAN)) == 0
    bare = satb("E5q C5q^", "C5q G4q^", "E4q E4q^", "C3q C3q^")
    assert [v.message for v in CompleteChord()(bare)] == ["only 2 pitch names: C E"]
    off_beat = satb("E5e E5e C5q^", "C5e C5e G4q^", "G4e E4e E4q^", "C3e C3e C3q^")
    assert len(CompleteChord()(off_beat)) == 0  # the bare third falls off the beat


def test_six_four() -> None:
    passing = satb("C5q B4q C5q", "G4q G4q G4q", "E4q D4q E4q", "C3q D3q E3q")  # I V64 I6
    assert SixFour()(passing).opportunities == 1
    assert len(SixFour()(passing)) == 0
    pedal = satb("E5q F5q E5q", "C5q C5q C5q", "G4q A4q G4q", "C3q C3q C3q")  # I IV64 I
    assert len(SixFour()(pedal)) == 0
    assert SixFour()(CLEAN).opportunities == 0


def test_function_is_a_deprecated_alias() -> None:
    import musicai.fitness as fitness  # noqa: PLC0415

    with pytest.warns(DeprecationWarning, match="HarmonicFunction"):
        assert fitness.Function is HarmonicFunction
    with pytest.raises(AttributeError):
        _ = fitness.NoSuchName
