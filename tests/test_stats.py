"""Tests for viewpoints, n-gram models, likelihood rules and style models."""

import json
import math
import pickle
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from musicai.fitness import (
    Context,
    Durations,
    Likelihood,
    MelodicIntervals,
    NGramModel,
    RomanNumerals,
    RuleSet,
    ScaleDegrees,
    StyleModel,
    Voicings,
    chorale_rules,
    default_viewpoints,
)
from musicai.score import Score, Voice
from musicai.theory import Offset

ALPHABET = ["a", "b", "c", "d"]
sequences = st.lists(st.lists(st.sampled_from(ALPHABET), max_size=12), min_size=1, max_size=6)


def _chorale(soprano: str, alto: str, tenor: str, bass: str, key: str = "C major") -> Score:
    return Score(Voice(soprano) | Voice(alto) | Voice(tenor) | Voice(bass), key=key)


CADENCE = _chorale("E5h D5h C5w", "C5h B4h G4w", "G4h G4h E4w", "C3h G2h C3w")
CORPUS = [
    CADENCE,
    _chorale("C5h B4h C5w", "E4h D4h E4w", "G3h G3h G3w", "C3h G2h C3w"),
    _chorale("G4h F4h E4w", "E4h D4h C4w", "C4h B3h G3w", "C3h G2h C2w"),
    _chorale("E5q D5q C5h", "G4q G4q E4h", "C4q B3q G3h", "C3q G2q C3h"),
    _chorale("A4h G#4h A4w", "E4h E4h E4w", "C4h B3h C4w", "A2h E3h A2w", key="A minor"),
    _chorale("C5h B4h A4w", "E4h E4h E4w", "A3h G#3h C4w", "A2h E3h A2w", key="A minor"),
]


# ------------------------------------------------------------------------------ n-grams


class TestNGramModel:
    @given(sequences, st.integers(1, 4), st.lists(st.sampled_from([*ALPHABET, "zz"]), max_size=4))
    def test_distribution_sums_to_one(
        self, seqs: list[list[str]], order: int, context: list[str]
    ) -> None:
        m = NGramModel.fit(seqs, order)
        total = sum(m.probability(w, context) for w in m.vocabulary)
        total += m.probability("\x00unseen", context)
        assert math.isclose(total, 1.0, rel_tol=1e-9)

    @given(sequences, st.integers(1, 4))
    def test_round_trip(self, seqs: list[list[str]], order: int) -> None:
        m = NGramModel.fit(seqs, order)
        again = NGramModel.from_dict(json.loads(json.dumps(m.to_dict())))
        assert again == m
        for seq in seqs:
            assert again.surprisals(seq) == m.surprisals(seq)

    @given(sequences, st.integers(1, 4))
    def test_probabilities_positive(self, seqs: list[list[str]], order: int) -> None:
        m = NGramModel.fit(seqs, order)
        for seq in seqs:
            assert all(b >= 0 and math.isfinite(b) for b in m.surprisals(seq))

    def test_context_helps(self) -> None:
        m = NGramModel.fit([["a", "b"] * 10], order=2)
        assert m.probability("b", ["a"]) > m.probability("b")
        assert m.probability("a", ["a"]) < m.probability("a")

    def test_short_context_is_padded(self) -> None:
        m = NGramModel.fit([["a", "b", "c"]], order=3)
        assert m.probability("a", []) == m.probability("a", ["<s>", "<s>"])

    def test_empty_training(self) -> None:
        m = NGramModel.fit([], order=2)
        assert m.probability("x") == 1.0
        assert math.isnan(m.cross_entropy([]))

    @pytest.mark.parametrize("order", [0, -1])
    def test_bad_order(self, order: int) -> None:
        with pytest.raises(ValueError, match="order"):
            NGramModel.fit([["a"]], order)
        with pytest.raises(ValueError, match="order"):
            NGramModel(order, {}, frozenset())


# ---------------------------------------------------------------------------- viewpoints


class TestViewpoints:
    def test_scale_degrees_split_at_rests(self) -> None:
        s = Score([Voice("C4q D4q re re E4q")], key="C major")
        seqs = ScaleDegrees().sequences(Context(s))
        assert [[t.symbol for t in q] for q in seqs] == [["1", "2"], ["3"]]
        assert seqs[1][0].offset == Offset(3, 4)
        assert seqs[1][0].voices == (0,)

    def test_scale_degrees_follow_key(self) -> None:
        assert ScaleDegrees().symbols(Score([Voice("G4q A4q")], key="G major")) == [("1", "2")]

    def test_melodic_intervals(self) -> None:
        seqs = MelodicIntervals(voices=(-1,)).sequences(Context(CADENCE))
        assert [t.symbol for t in seqs[0]] == ["-P4", "P4"]
        assert seqs[0][0].voices == (3,)
        assert seqs[0][0].offset == Offset(1, 2)

    def test_single_note_has_no_interval(self) -> None:
        assert MelodicIntervals().symbols(Score([Voice("C4w")])) == []

    def test_voices_out_of_range_rejected(self) -> None:
        with pytest.raises(ValueError, match="voice index 7 is out of range"):
            MelodicIntervals(voices=(7,)).symbols(CADENCE)

    def test_labels(self) -> None:
        assert MelodicIntervals().label == "melodic-interval"
        assert MelodicIntervals(voices=(0, -1)).label == "melodic-interval[0,-1]"
        assert MelodicIntervals(voices=(-1,), name="bass-motion").label == "bass-motion"
        assert RomanNumerals().label == "roman-numeral"

    def test_durations(self) -> None:
        assert Durations().symbols(Score([Voice("C4h re E4e")])) == [("1/2", "r1/8", "1/8")]

    def test_roman_numerals_collapse_repeats(self) -> None:
        s = _chorale("E5q E5q D5h", "C5q C5q B4h", "G4q G4q G4h", "C3q C3q G2h")
        seqs = RomanNumerals().sequences(Context(s))
        assert [t.symbol for t in seqs[0]] == ["I", "V"]
        assert seqs[0][0].voices == (0, 1, 2, 3)

    def test_roman_numeral_unknown(self) -> None:
        s = _chorale("C5w", "B4w", "F4w", "C3w")
        assert RomanNumerals().symbols(s) == [("?",)]

    def test_voicings(self) -> None:
        assert Voicings().symbols(CADENCE) == [("3-8-5", "5-3-8", "8-5-3")]

    def test_voicings_skip_incomplete(self) -> None:
        s = Score(Voice("C5h C5h") | Voice("E4h re") | Voice("C3h C3h"))
        assert Voicings().symbols(s) == [("8-3",)]

    def test_monophony_has_no_voicings(self) -> None:
        assert Voicings().symbols(Score([Voice("C4q")])) == []
        assert RomanNumerals().symbols(Score([Voice("re")])) == [("?",)]

    def test_viewpoints_hashable(self) -> None:
        assert len(set(default_viewpoints())) == len(default_viewpoints())


# ------------------------------------------------------------------------------- rules


class TestLikelihood:
    def test_located_violations(self) -> None:
        model = NGramModel.fit([["-P4", "P4"]] * 10, order=2)
        rule = Likelihood(MelodicIntervals(voices=(-1,)), model, threshold=2.0)
        odd = _chorale("E5h D5h C5w", "C5h B4h G4w", "G4h G4h E4w", "C3h D3h C3w")
        result = rule(odd)
        assert result.opportunities == 2
        assert [(v.offset, v.voices) for v in result] == [(Offset(1, 2), (3,)), (Offset(1), (3,))]
        assert rule(CADENCE).score == 1.0

    def test_mixes_with_chorale_rules(self) -> None:
        style = StyleModel.fit(CORPUS, order=2, folds=3)
        rules = RuleSet([*chorale_rules(), *style.rules()])
        assert len(rules) == len(chorale_rules()) + len(default_viewpoints())
        assert 0 <= rules(CADENCE) <= 1
        assert "style-voicing" in [r.rule for r in rules.evaluate(CADENCE)]

    def test_pickles(self) -> None:
        style = StyleModel.fit(CORPUS, order=2, folds=2)
        rules = style.rule_set(aggregate="penalty")
        again = pickle.loads(pickle.dumps(rules))
        assert again(CADENCE) == rules(CADENCE)

    def test_repr(self) -> None:
        rule = Likelihood(Voicings(), NGramModel.fit([["x"]], 1), 1.5)
        assert repr(rule) == "Likelihood('voicing', threshold=1.50)"


# ------------------------------------------------------------------------------- style


class TestStyleModel:
    def test_fit(self) -> None:
        style = StyleModel.fit(CORPUS, order=2, folds=3)
        labels = [v.label for v in default_viewpoints()]
        assert list(style.thresholds) == labels
        assert list(style.heldout) == labels
        assert all(t > 0 for t in style.thresholds.values())
        assert style.model("voicing").order == 2
        with pytest.raises(KeyError):
            style.model("nope")
        assert repr(style).startswith("StyleModel(")

    def test_corpus_scores_about_the_quantile(self) -> None:
        style = StyleModel.fit(CORPUS, order=2, folds=3, quantile=0.9)
        rules = style.rule_set()
        scores = [rules(s) for s in CORPUS]
        assert sum(scores) / len(scores) >= 0.85

    def test_typical_beats_odd(self) -> None:
        style = StyleModel.fit(CORPUS, [MelodicIntervals(voices=(-1,))], order=2, folds=2)
        odd = _chorale("E5h D5h C5w", "C5h B4h G4w", "G4h G4h E4w", "C3h F#3h C3w")
        label = "melodic-interval[-1]"
        assert style.cross_entropy(CADENCE)[label] < style.cross_entropy(odd)[label]

    def test_cross_entropy_nan_without_tokens(self) -> None:
        style = StyleModel.fit(CORPUS, [Voicings()], order=1, folds=2)
        assert math.isnan(style.cross_entropy(Score([Voice("C4q")]))["voicing"])

    def test_save_load(self, tmp_path: Path) -> None:
        style = StyleModel.fit(CORPUS, order=3, folds=2, seed=3)
        path = tmp_path / "style.json"
        style.save(path)
        again = StyleModel.load(path)
        assert again.thresholds == style.thresholds
        assert again.heldout == style.heldout
        assert again.viewpoints == style.viewpoints
        assert again.cross_entropy(CADENCE) == style.cross_entropy(CADENCE)

    def test_seed_changes_folds_not_model(self) -> None:
        a = StyleModel.fit(CORPUS, order=2, folds=2, seed=0)
        b = StyleModel.fit(CORPUS, order=2, folds=2, seed=1)
        assert a.model("voicing") == b.model("voicing")

    @pytest.mark.parametrize("folds", [1, 7])
    def test_bad_folds(self, folds: int) -> None:
        with pytest.raises(ValueError, match="folds"):
            StyleModel.fit(CORPUS, folds=folds)

    @pytest.mark.parametrize("quantile", [0, 1.5])
    def test_bad_quantile(self, quantile: float) -> None:
        with pytest.raises(ValueError, match="quantile"):
            StyleModel.fit(CORPUS, quantile=quantile)

    def test_duplicate_labels(self) -> None:
        with pytest.raises(ValueError, match="unique"):
            StyleModel.fit(CORPUS, [Voicings(), Voicings()], folds=2)

    def test_bad_dict(self) -> None:
        with pytest.raises(ValueError, match="style model"):
            StyleModel.from_dict({"format": "other"})
        d = StyleModel.fit(CORPUS, [Voicings()], order=1, folds=2).to_dict()
        d["entries"][0]["viewpoint"]["kind"] = "mystery"
        with pytest.raises(ValueError, match="mystery"):
            StyleModel.from_dict(d)
