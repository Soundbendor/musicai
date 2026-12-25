"""Audit 4: fitness rules, form rules, 2011 rules and statistics on edge cases (2026-12).

Tests marked ``xfail`` assert the correct behavior for a reproduced bug. The reason names
the finding id in ``logs/audit4/fitness.md``.
"""

import json
import math
from pathlib import Path

import pytest

from musicai import fitness
from musicai.fitness import (
    FinalCadence,
    HiddenPerfects,
    LeadingToneDoubling,
    LeadingToneResolution,
    LeapSize,
    PhraseCadence,
    PhraseEnding,
    RuleSet,
    SixFour,
    Spacing,
    chorale_rules,
    form,
    revisited,
)
from musicai.fitness import donnelly2011 as d2011
from musicai.fitness.context import Context
from musicai.fitness.core import RuleResult, Violation
from musicai.fitness.form import FinalDownbeat, TargetLength
from musicai.fitness.stats import (
    MelodicIntervals,
    NGramModel,
    RomanNumerals,
    ScaleDegrees,
    StyleModel,
    Voicings,
)
from musicai.score import Score, Voice
from musicai.score.events import Note
from musicai.theory import Duration, Key, KeyMap, Meter, MeterMap, Offset, Pitch


def satb(s: str, a: str, t: str, b: str, key: str = "C major") -> Score:
    return Score([Voice(s), Voice(a), Voice(t), Voice(b)], key=key)


def messages(result: RuleResult) -> list[str]:
    return [v.message for v in result.violations]


# ---------------------------------------------------------------- core


def test_report_str_shows_the_score_used_for_an_empty_rule() -> None:
    report = RuleSet([LeapSize()], empty=0.0).evaluate(Score([Voice("C4w")]))
    assert report.scores == (0.0,)
    assert report.fitness == 0.0


def test_report_str_agrees_with_scores_for_an_empty_rule() -> None:
    report = RuleSet([LeapSize()], empty=0.0).evaluate(Score([Voice("C4w")]))
    line = next(ln for ln in str(report).splitlines() if "leap" in ln.lower())
    assert "1.000" not in line


@pytest.mark.parametrize("empty", [math.nan, 5.0, -1.0])
def test_ruleset_rejects_empty_outside_unit_interval(empty: float) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        RuleSet([LeapSize()], empty=empty)


def test_negative_severity_is_rejected_or_clamped() -> None:
    try:
        violation = Violation("x", Offset(0), (), "m", severity=-3.0)
    except ValueError:
        return
    assert 0.0 <= RuleResult("x", 2, (violation,)).score <= 1.0


def test_large_severity_is_clamped_at_zero() -> None:
    violation = Violation("x", Offset(0), (), "m", severity=5.0)
    assert RuleResult("x", 2, (violation,)).score == 0.0


def test_chorale_rules_accepts_sum_aggregate() -> None:
    assert chorale_rules("sum").aggregate == "sum"


# ---------------------------------------------------------------- chorale rules


def test_spacing_flags_wide_uncrossed_upper_voices() -> None:
    # Textbook: adjacent upper voices stay within an octave. Alto C6 over tenor G3.
    result = Spacing()(satb("C6w", "C6w", "G3w", "C3w"))
    assert len(result.violations) == 1


def test_spacing_flags_wide_crossed_upper_voices() -> None:
    # Soprano C4 lies two octaves below alto C6: more than an octave apart either way.
    result = Spacing()(satb("C4w", "C6w", "B5w", "C3w"))
    assert any(set(v.voices) == {0, 1} for v in result.violations)


@pytest.mark.parametrize(
    ("label", "score", "clean"),
    [
        ("V-I", satb("B4h C5h", "G4h G4h", "D4h E4h", "G3h C3h"), True),
        ("IV-I plagal", satb("C5h C5h", "A4h G4h", "F4h E4h", "F3h C3h"), True),
        ("vii-I", satb("D5h C5h", "B4h C5h", "F4h E4h", "D3h C3h"), True),
        ("vi-I", satb("C5h C5h", "A4h G4h", "E4h E4h", "A2h C3h"), False),
        (
            "Picardy third",
            satb("G#4h A4h", "E4h E4h", "B3h C#4h", "E3h A2h", "A minor"),
            True,
        ),
        ("minor v-i", satb("G4h A4h", "E4h E4h", "B3h C4h", "E3h A2h", "A minor"), False),
    ],
)
def test_final_cadence_table(label: str, score: Score, clean: bool) -> None:
    result = FinalCadence()(score)
    assert (not result.violations) is clean, (label, messages(result))


@pytest.mark.parametrize("third", ["F4h", "F#4h"])
def test_final_cadence_rejects_supertonic_to_tonic(third: str) -> None:
    # Textbook: a final cadence is authentic (V or vii to I) or plagal (IV to I).
    result = FinalCadence()(satb("D5h C5h", "A4h G4h", f"{third} E4h", "D3h C3h"))
    assert result.violations


def _fermata_voice(spec: list[tuple[str, tuple[int, int], bool]]) -> Voice:
    return Voice([Note(Pitch(p), Duration(*d), fermata=f) for p, d, f in spec])


def _moving_under_final_fermata() -> Score:
    half, whole = (1, 2), (1, 1)
    return Score(
        [
            _fermata_voice([("D5", half, False), ("C5", whole, True)]),
            _fermata_voice([("B4", half, False), ("G4", half, False), ("G4", half, False)]),
            _fermata_voice([("G4", half, False), ("E4", half, False), ("E4", half, False)]),
            _fermata_voice([("G3", half, False), ("G3", half, False), ("C3", half, False)]),
        ],
        key="C major",
    )


def test_phrase_cadence_skips_the_final_fermata() -> None:
    assert PhraseCadence()(_moving_under_final_fermata()).opportunities == 0


def test_phrase_ending_skips_the_final_fermata() -> None:
    # The only fermata is on the melody's last note, so there is no interior phrase.
    result = PhraseEnding()(_moving_under_final_fermata())
    assert result.opportunities == 0, messages(result)


def test_six_four_passing_between_same_harmony_is_not_counted() -> None:
    result = SixFour()(satb("E5h E5h", "C5h C5h", "G4h G4h", "C3h G3h"))
    assert (result.opportunities, result.violations) == (0, ())


def test_six_four_without_a_following_harmony_is_not_an_opportunity() -> None:
    # Nothing follows, so the resolution cannot be judged: no opportunity.
    assert SixFour()(satb("E5w", "C5w", "G4w", "G3w")).opportunities == 0


def test_hidden_fifth_needs_a_soprano_leap() -> None:
    # Textbook: similar motion into a perfect fifth is faulty when the soprano leaps.
    leap = HiddenPerfects()(Score([Voice("E4h C5h"), Voice("C3h F3h")]))
    step = HiddenPerfects()(Score([Voice("B4h C5h"), Voice("D3h F3h")]))
    assert len(leap.violations) == 1
    assert not step.violations


def test_leading_tone_in_minor_is_the_raised_seventh() -> None:
    good = satb("G#4h A4h", "E4h E4h", "B3h C4h", "E3h A2h", "A minor")
    bad = satb("G#4h E4h", "E4h C4h", "B3h A3h", "E3h A2h", "A minor")
    assert not LeadingToneResolution()(good).violations
    assert len(LeadingToneResolution()(bad).violations) == 1


def test_doubled_leading_tone_in_diminished_triad_is_flagged() -> None:
    assert len(LeadingToneDoubling()(satb("B4w", "F4w", "D4w", "B2w")).violations) == 1


# ---------------------------------------------------------------- form rules


def test_final_downbeat_accepts_a_downbeat_ending() -> None:
    score = Score([Voice("G4q G4q G4h C5w"), Voice("G3w C3w")])
    assert not FinalDownbeat()(score).violations


def test_final_downbeat_respects_a_pickup() -> None:
    score = Score([Voice("G4q C5w"), Voice("G3q C3w")], pickup=Duration(1, 4))
    assert score.meter_map.locate(Offset(1, 4)) == (1, Duration(0, 1))
    assert not FinalDownbeat()(score).violations


def test_final_downbeat_names_the_right_voices() -> None:
    score = Score([Voice("rw"), Voice("C4q C4h."), Voice("rq C3h.")])
    voices = {v.voices for v in FinalDownbeat()(score).violations}
    assert voices == {(1,), (2,)}


@pytest.mark.parametrize("target", [0, -4])
def test_target_length_rejects_nonpositive_targets(target: int) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        TargetLength(target)(Score([Voice("C4w")]))  # type: ignore[arg-type]


@pytest.mark.parametrize("target", [1, 2, 8, 100])
def test_target_length_score_stays_in_unit_interval(target: int) -> None:
    result = TargetLength(target)(Score([Voice("C4w C4w")]))  # type: ignore[arg-type]
    assert 0.0 <= result.score <= 1.0


# ---------------------------------------------------------------- donnelly2011


def test_2011_parallel_fifths_flagged_when_uncrossed() -> None:
    result = d2011.ParallelFifths()(Score([Voice("G4h A4h"), Voice("C4h D4h")]))
    assert len(result.violations) == 1


def test_2011_parallel_fourths_are_not_fifths_when_uncrossed() -> None:
    result = d2011.ParallelFifths()(Score([Voice("F4h G4h"), Voice("C4h D4h")]))
    assert not result.violations


def test_2011_parallel_fifths_read_by_part_order_when_crossed() -> None:
    """A4-F11 (kept): the 2011 rule does not reorder crossed parts by pitch."""
    crossed_fifths = Score([Voice("C4h D4h"), Voice("G4h A4h")])
    assert not d2011.ParallelFifths()(crossed_fifths).violations
    crossed_fourths = Score([Voice("C4h D4h"), Voice("F4h G4h")])
    assert len(d2011.ParallelFifths()(crossed_fourths).violations) == 1


def test_2011_parallel_octaves_do_not_depend_on_part_order() -> None:
    for top, bottom in (("C5h D5h", "C4h D4h"), ("C4h D4h", "C5h D5h")):
        assert len(d2011.ParallelOctaves()(Score([Voice(top), Voice(bottom)])).violations) == 1


def test_2011_voice_range_counts_only_checked_voices() -> None:
    result = d2011.VoiceRange2011()(Score([Voice("C9w") for _ in range(5)]))
    assert result.opportunities == len(result.violations) == 4


def test_2011_voice_range_four_voice_count_is_every_note() -> None:
    score = satb("E5h D5h", "C5h B4h", "G4h G4h", "C3h G2h")
    assert d2011.VoiceRange2011()(score).opportunities == 8


def test_2011_voice_range_with_fewer_ranges_than_voices() -> None:
    rule = d2011.VoiceRange2011(ranges=d2011.PAPER_RANGES[:1])
    result = rule(Score([Voice("E5q C9q"), Voice("C9q C9q")]))
    assert (result.opportunities, len(result.violations)) == (2, 1)


# ---------------------------------------------------------------- chord events (A4-F18)


def test_leap_rules_read_the_top_pitch_of_a_chord() -> None:
    score = Score([Voice("C4q <C4 E4>q G5q")])
    size = LeapSize()(score)
    assert size.opportunities == 2
    assert [v.message for v in size.violations] == ["leap of a m10"]
    height = d2011.LeapHeight()(score)
    assert height.opportunities == 2
    assert [v.message for v in height.violations] == ["leap of 15 semitones"]
    assert MelodicIntervals().symbols(score) == [("M3", "m10")]


def test_leap_rules_agree_on_a_voice_of_chords_only() -> None:
    score = Score([Voice("<C4 E4>q <D4 F4>q")])
    assert LeapSize()(score).opportunities == 1
    assert d2011.LeapHeight()(score).opportunities == 1
    assert MelodicIntervals().symbols(score) == [("m2",)]


def test_rest_breaks_leap_size_but_not_2011_leap_height() -> None:
    score = Score([Voice("C4q rq E6q")])
    assert LeapSize()(score).opportunities == 0
    assert [v.message for v in d2011.LeapHeight()(score).violations] == ["leap of 28 semitones"]


def test_context_melodies_split_at_rests_and_skip_silent_voices() -> None:
    ctx = Context(Score([Voice("C4q rq rq D4q <D4 A4>q"), Voice("rw rq")]))
    assert [[str(p) for _, p in run] for run in ctx.melodies[0]] == [["C4"], ["D4", "A4"]]
    assert ctx.melodies[1] == ()


# ---------------------------------------------------------------- statistics


def test_roman_numerals_merge_a_repeated_harmony() -> None:
    score = satb("E5w E5w", "C5w C5w", "G4w G4w", "C3w C3w")
    assert RomanNumerals().symbols(score) == [("I",)]


def test_roman_numerals_keep_both_tonics_across_a_key_change() -> None:
    keys = KeyMap(Key("C major"), changes={Offset(1): Key("G major")})
    score = Score(
        [Voice("E5w D5w"), Voice("C5w B4w"), Voice("G4w G4w"), Voice("C3w G2w")], key=keys
    )
    assert RomanNumerals().symbols(score) == [("I", "I")]


def test_ngram_order_below_one_is_rejected() -> None:
    with pytest.raises(ValueError, match="order must be at least 1"):
        NGramModel.fit([["a"]], order=0)


def test_ngram_without_data_is_uniform_over_nothing() -> None:
    model = NGramModel.fit([], order=2)
    assert model.probability("a") == 1.0
    assert model.cross_entropy([["a", "b"]]) == 0.0


def test_ngram_from_dict_with_empty_counts_does_not_divide_by_zero() -> None:
    data = {"order": 1, "vocabulary": [], "counts": [[[], {}]]}
    try:
        model = NGramModel.from_dict(data)
    except ValueError:
        return
    assert 0.0 <= model.probability("a") <= 1.0


def test_ngram_model_is_hashable() -> None:
    assert isinstance(hash(NGramModel.fit([["a"]], order=1)), int)


def test_viewpoint_rejects_a_missing_voice() -> None:
    with pytest.raises(ValueError, match="voice index 7 is out of range for a score with 1 voice"):
        ScaleDegrees(voices=(7,)).symbols(Score([Voice("C4q")]))
    with pytest.raises(ValueError, match="voice index -2"):
        MelodicIntervals(voices=(0, -2)).symbols(Score([Voice("C4q D4q")]))


def test_viewpoint_end_indices_fit_any_voice_count() -> None:
    three = Score([Voice("E5q D5q"), Voice("C5q B4q"), Voice("C3q G2q")])
    assert MelodicIntervals(voices=(0,)).symbols(three) == [("-M2",)]
    assert MelodicIntervals(voices=(-1,)).symbols(three) == [("-P4",)]
    assert MelodicIntervals(voices=(0, -1)).symbols(Score([Voice("C4q D4q")])) == [("M2",)]


def test_style_model_fit_rejects_a_missing_voice() -> None:
    with pytest.raises(ValueError, match="voice index 3"):
        StyleModel.fit(_tunes(), [ScaleDegrees(voices=(3,))], folds=2)


def test_four_voice_model_reads_a_three_voice_score_by_its_viewpoints() -> None:
    four = [
        satb("E5h D5h C5w", "C5h B4h G4w", "G4h G4h E4w", "C3h G2h C3w"),
        satb("C5h B4h C5w", "E4h D4h E4w", "G3h G3h G3w", "C3h G2h C3w"),
    ]
    three = Score([Voice("E5h D5h C5w"), Voice("G4h G4h E4w"), Voice("C3h G2h C3w")])
    portable = StyleModel.fit(four, [MelodicIntervals(voices=(-1,), name="bass")], folds=2)
    assert portable.cross_entropy(three)["bass"] >= 0.0
    fixed = StyleModel.fit(four, [MelodicIntervals(voices=(3,), name="bass")], folds=2)
    with pytest.raises(ValueError, match="voice index 3 is out of range"):
        fixed.cross_entropy(three)


def test_chorale_rules_passes_empty_to_the_rule_set() -> None:
    assert chorale_rules().empty == 1.0
    rules = chorale_rules("penalty", empty=0.5, leap_size=2)
    assert (rules.empty, rules.aggregate) == (0.5, "penalty")
    with pytest.raises(ValueError, match="empty must be between 0 and 1"):
        chorale_rules(empty=2.0)
    with pytest.raises(TypeError):
        chorale_rules("ratio", True)  # type: ignore[call-arg]


def test_fitness_package_exports_form_rules_and_rule_set_builders() -> None:
    assert fitness.TargetLength is form.TargetLength
    assert fitness.EndTogether is form.EndTogether
    assert fitness.FinalDownbeat is form.FinalDownbeat
    assert fitness.revisited_rules is revisited.revisited_rules
    assert fitness.donnelly2011_rules is d2011.donnelly2011_rules
    assert fitness.OpeningChord.__module__ == "musicai.fitness.rules"


def _tunes() -> list[Score]:
    return [Score([Voice(t)]) for t in ("C4q D4q E4q C4q", "E4q D4q C4h", "G4q E4q D4q C4q")]


def test_style_model_validates_folds_and_labels() -> None:
    with pytest.raises(ValueError, match="folds must be between"):
        StyleModel.fit(_tunes(), [ScaleDegrees()], folds=1)
    with pytest.raises(ValueError, match="labels must be unique"):
        StyleModel.fit(_tunes(), [ScaleDegrees(), ScaleDegrees()], folds=2)


def test_style_model_dict_is_strict_json() -> None:
    model = StyleModel.fit(_tunes(), [Voicings()], order=2, folds=2)
    json.dumps(model.to_dict(), allow_nan=False)


# ---------------------------------------------------------------- audit 4 fixes


def test_spacing_message_reports_the_distance_of_crossed_voices() -> None:
    result = Spacing()(satb("C4w", "C6w", "B5w", "C3w"))
    assert messages(result) == ["voices 0 and 1 are a P15 apart"]


def test_final_cadence_accepts_minor_plagal() -> None:
    score = satb("A4h A4h", "F4h E4h", "D4h C4h", "D3h A2h", "A minor")
    assert not FinalCadence()(score).violations


def test_phrase_ending_still_checks_an_interior_fermata() -> None:
    half = (1, 2)
    score = Score(
        [
            _fermata_voice([("D5", half, True), ("C5", half, True)]),
            _fermata_voice([("G4", half, False), ("G4", half, False)]),
            _fermata_voice([("D4", half, False), ("E4", half, False)]),
            _fermata_voice([("B3", half, False), ("C3", half, False)]),
        ],
        key="C major",
    )
    result = PhraseEnding()(score)
    assert (result.opportunities, len(result.violations)) == (1, 1)


def test_final_downbeat_follows_a_meter_change() -> None:
    meters = MeterMap(Meter("3/4"), changes={2: Meter("4/4")})
    on = Score([Voice("C4h. C4w"), Voice("C3h. C3w")], meter=meters)
    assert on.meter_map.locate(Offset(3, 4))[1] == Duration(0, 1)
    assert not FinalDownbeat()(on).violations
    off = Score([Voice("C4h. C4q C4h."), Voice("C3h. C3q C3h.")], meter=meters)
    assert len(FinalDownbeat()(off).violations) == 2


def test_violation_rejects_nan_severity() -> None:
    with pytest.raises(ValueError, match="severity must be non-negative"):
        Violation("x", Offset(0), (), "m", severity=math.nan)


def test_roman_numerals_merge_a_chord_held_across_a_key_change() -> None:
    keys = KeyMap(Key("C major"), changes={Offset(1): Key("C minor")})
    score = Score(
        [Voice("E5w E5w"), Voice("C5w C5w"), Voice("G4w G4w"), Voice("C3w C3w")], key=keys
    )
    assert RomanNumerals().symbols(score) == [("I",)]


def test_style_model_without_tokens_round_trips(tmp_path: Path) -> None:
    model = StyleModel.fit(_tunes(), [ScaleDegrees(), Voicings()], order=2, folds=2)
    path = tmp_path / "style.json"
    model.save(path)
    loaded = StyleModel.load(path)
    assert loaded.thresholds == model.thresholds
    assert loaded.thresholds["voicing"] == math.inf
    assert math.isnan(loaded.heldout["voicing"])


def test_ngram_models_that_are_equal_hash_alike() -> None:
    a, b = (NGramModel.fit([["a", "b"]], order=2) for _ in range(2))
    assert a == b
    assert hash(a) == hash(b)
