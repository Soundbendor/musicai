"""Score variants of the library's chord reading piece by piece, for paired comparisons.

Counts agreement with the analysts (root, chord), chord changes (the over-segmentation
measure is predicted changes per analyst change) and augmented sixths, on the held-out
chorales or on the DCML sample of ``eval_chords_dcml`` (CC BY-NC-SA: evaluation only,
nothing is fitted to it). One JSON line per piece goes to ``--out``.

    python experiments/romanalysis/eval_segments.py chorales --variant shipped --out a.jsonl
    python experiments/romanalysis/eval_segments.py dcml-test --variant no-sixths --out b.jsonl
    python experiments/romanalysis/eval_segments.py --compare a.jsonl b.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

from chordfind import tally
from eval_chords_dcml import HELD_OUT, Piece
from eval_wir import fill_unread, sample
from keyfind_dcml import ROOT, _onset, global_key, local_key

from musicai._analysis import chordfinding
from musicai._analysis.keyfinding import find_keys
from musicai.fitness.context import Context
from musicai.io import load_chorale
from musicai.io.dcml import read_table
from musicai.theory import Chord, Interval

FIELDS = ("n", "root", "pcs", "hit", "pred", "gold", "missed7", "added7")
SIXTHS = ("It", "Fr", "Ger")
Variant = Callable[[Context, tuple], tuple]


def label_of(chord: Chord | None) -> tuple[int, frozenset[int]] | None:
    """Return (root, pitch classes), with the analysts' root for an augmented sixth.

    When-in-Rome and DCML give ``It6`` and ``Ger65`` the raised fourth as root and ``Fr43``
    the second degree.
    """
    if chord is None:
        return None
    pcs = frozenset(int(p.midi % 12) for p in chord.pitches)
    if chord.root is not None:
        root = next(p.midi % 12 for p in chord.pitches if p.pitch_name == chord.root)
        return int(root), pcs
    bass = chord.bass.pitch_name
    for interval in ("A4", "A6"):
        hit = [p for p in chord.pitches if p.pitch_name == bass + Interval(interval)]
        if hit and bass + Interval("A6") in chord.pitch_names:
            return int(hit[0].midi % 12), pcs
    return None


def is_sixth(chord: Chord | None) -> bool:
    """Whether a reading is an augmented sixth."""
    return chord is not None and chord.root is None and label_of(chord) is not None


def shipped(ctx: Context, keys: tuple) -> tuple:
    """Return the library's reading."""
    return chordfinding.find_chords(ctx, keys)


def no_sixths(ctx: Context, keys: tuple) -> tuple:
    """Return the reading without the augmented-sixth step."""
    keep = chordfinding._with_sixths
    chordfinding._with_sixths = lambda chords, *_: chords  # type: ignore[assignment]
    try:
        return chordfinding.find_chords(ctx, keys)
    finally:
        chordfinding._with_sixths = keep


def _runs(labels: list) -> list[list]:
    """Return [first index, label] for each run of equal labels (unread slots continue)."""
    runs: list[list] = []
    for i, label in enumerate(labels):
        if label is not None and (not runs or runs[-1][1] != label):
            runs.append([i, label])
    return runs


def _aba(ctx: Context, labels: list, weak: bool) -> list:
    """Absorb B in A-B-A when B is shorter than both neighbors (and, with ``weak``, starts
    on a weaker beat than the A before it)."""
    onsets = [v.offset.quarter_length for v in ctx.verticalities]
    meter = ctx.score.meter_map
    out = list(labels)
    k = 1
    while True:
        runs = _runs(out)
        if k + 1 >= len(runs):
            return out
        (a, before), (b, here), (c, after) = runs[k - 1], runs[k], runs[k + 1]
        end = onsets[runs[k + 2][0]] if k + 2 < len(runs) else onsets[-1] + 1
        short = onsets[c] - onsets[b] < min(onsets[b] - onsets[a], end - onsets[c])
        if weak:
            at = ctx.verticalities
            short = short and meter.beat_strength(at[b].offset) > meter.beat_strength(at[a].offset)
        if before == after and here != before and short:
            for i in range(b, c):
                if out[i] is not None:
                    out[i] = before
        else:
            k += 1


def _aba_bass(ctx: Context, labels: list) -> list:
    """Like the weak-beat A-B-A rule, but only over a bass that does not move."""
    out = _aba(ctx, labels, True)
    low = []
    for i in range(len(labels)):
        pitches = chordfinding._sounding(ctx, i)
        low.append(min(p.midi for p in pitches) if pitches else None)
    runs = _runs(labels)
    for k, (start, _) in enumerate(runs[1:], 1):
        stop = runs[k + 1][0] if k + 1 < len(runs) else len(labels)
        span = range(start, stop)
        held = {low[i] for i in span if low[i] is not None} == {low[start - 1]}
        if not held and any(out[i] != labels[i] for i in span):
            for i in span:
                out[i] = labels[i]
    return out


def _same_root(ctx: Context, labels: list) -> list:
    """Give neighboring runs on one root the fuller chord when one contains the other."""
    out = list(labels)
    runs = _runs(out)
    for k in range(1, len(runs)):
        (a, before), (_, here) = runs[k - 1], runs[k]
        if before[0] != here[0]:
            continue
        x, y = chordfinding.pcs_of(before), chordfinding.pcs_of(here)
        if x < y or y < x:
            full = here if x < y else before
            stop = runs[k + 1][0] if k + 1 < len(runs) else len(out)
            for i in range(a, stop):
                if out[i] is not None:
                    out[i] = full
            runs[k][1] = full
    return out


def smoothed(rule: Callable[[Context, list], list]) -> Variant:
    """Return the library's reading with ``rule`` applied to the decoded labels."""

    def variant(ctx: Context, keys: tuple) -> tuple:
        keep = chordfinding._with_sixths

        def step(chords: list, sounding: list, labels: list, keys_: tuple) -> list:
            new = rule(ctx, labels)
            chords = list(chords)
            for i, (old, label) in enumerate(zip(labels, new, strict=True)):
                if label != old:
                    again = chordfinding._spelled(label, sounding[i])
                    chords[i] = again if again is not None else chords[i - 1]
            return keep(chords, sounding, new, keys_)

        chordfinding._with_sixths = step  # type: ignore[assignment]
        try:
            return chordfinding.find_chords(ctx, keys)
        finally:
            chordfinding._with_sixths = keep

    return variant


VARIANTS: dict[str, Variant] = {
    "shipped": shipped,
    "no-sixths": no_sixths,
    "aba": smoothed(lambda ctx, labels: _aba(ctx, labels, False)),
    "aba-weak": smoothed(lambda ctx, labels: _aba(ctx, labels, True)),
    "aba-bass": smoothed(_aba_bass),
    "same-root": smoothed(_same_root),
}


def count(ctx: Context, chords: tuple, gold: list, marks: list) -> dict[str, int]:
    """Count one piece: ``gold`` is the analysts' timeline, ``marks`` its augmented sixths."""
    onsets = [v.offset.quarter_length for v in ctx.verticalities]
    line = fill_unread([(t, label_of(c)) for t, c in zip(onsets, chords, strict=True)])
    end = max(gold[-1][0], line[-1][0]) + 1
    t = dict.fromkeys(FIELDS, 0)
    tally(t, line, gold, end)
    mine = sample([(o, is_sixth(c)) for o, c in zip(onsets, chords, strict=True)], end)
    theirs = sample(marks, end)
    t["sixth_pred"] = sum(bool(m) for m in mine)
    t["sixth_gold"] = sum(bool(g) for g in theirs)
    t["sixth_both"] = sum(bool(m) and bool(g) for m, g in zip(mine, theirs, strict=True))
    t["labels"] = len(chordfinding_runs(line))
    t["gold_labels"] = len(chordfinding_runs([e for e in gold if e[1] is not None]))
    return t


def chordfinding_runs(line: list) -> list:
    """Return the timeline with repeated labels merged."""
    out: list = []
    for t, label in line:
        if label is not None and (not out or out[-1][1] != label):
            out.append((t, label))
    return out


def chorales(variant: Variant):
    """Yield (name, counts) for each held-out chorale."""
    cache = Path(__file__).parent / "logs" / "chorales.jsonl"
    for text in cache.read_text().splitlines():
        record = json.loads(text)
        if not record["test"]:
            continue
        ctx = Context(load_chorale(record["name"]))
        gold = [(Fraction(r[0]), (r[3], frozenset(r[4]))) for r in record["gold"]]
        marks = [(Fraction(r[0]), str(r[6]).startswith(SIXTHS)) for r in record["gold"]]
        yield record["name"], count(ctx, variant(ctx, find_keys(ctx)), gold, marks)


def dcml(variant: Variant, test: bool, per_corpus: int, change_cost: float):
    """Yield (name, counts) for the sampled pieces of the dev or held-out corpora."""
    for corpus in sorted(p for p in ROOT.iterdir() if (p / "harmonies").is_dir()):
        if (corpus.name in HELD_OUT) != test:
            continue
        paths = sorted((corpus / "harmonies").glob("*.harmonies.tsv"))
        for path in paths[:: max(len(paths) // per_corpus, 1)][:per_corpus]:
            name = path.name.removesuffix(".harmonies.tsv")
            try:
                ctx = Piece(corpus, name)
                gold, marks = [], []
                for r in read_table(path):
                    on = _onset(r)
                    if on is None:
                        continue
                    label = None
                    if r.get("chord_tones") and r.get("root") is not None:
                        tonic = local_key(r["localkey"], global_key(r["globalkey"]))[0]
                        tones = [int(x) for x in r["chord_tones"].split(",")]
                        label = (
                            (tonic + 7 * int(r["root"])) % 12,
                            frozenset((tonic + 7 * x) % 12 for x in tones),
                        )
                    gold.append((on, label))
                    marks.append((on, r.get("chord_type") in SIXTHS))
                order = sorted(range(len(gold)), key=lambda k: gold[k][0])
                gold, marks = [gold[k] for k in order], [marks[k] for k in order]
                counts = count(ctx, variant(ctx, find_keys(ctx, change_cost)), gold, marks)
            except Exception as e:  # report and go on, the corpora are uneven
                print(f"  skipped {corpus.name}/{name}: {type(e).__name__}: {str(e)[:80]}")
                continue
            yield f"{corpus.name}/{name}", counts


def summary(rows: dict[str, dict[str, int]]) -> dict[str, float]:
    """Return pooled figures for a set of pieces."""
    t = {k: sum(r[k] for r in rows.values()) for k in next(iter(rows.values()))}
    return {
        "root": t["root"] / t["n"],
        "chord": t["pcs"] / t["n"],
        "change_P": t["hit"] / max(t["pred"], 1),
        "change_R": t["hit"] / max(t["gold"], 1),
        "pred/gold": t["pred"] / max(t["gold"], 1),
        "labels/gold": t["labels"] / max(t["gold_labels"], 1),
        "sixth_P": t["sixth_both"] / max(t["sixth_pred"], 1),
        "sixth_R": t["sixth_both"] / max(t["sixth_gold"], 1),
        "sixth_gold": t["sixth_gold"],
        "sixth_pred": t["sixth_pred"],
    }


def load(path: Path) -> dict[str, dict[str, int]]:
    """Read a results file."""
    return {r["name"]: r["counts"] for r in map(json.loads, path.read_text().splitlines())}


def compare(a: Path, b: Path) -> None:
    """Print pooled figures of two runs and a paired bootstrap interval of b minus a."""
    one, two = load(a), load(b)
    names = sorted(one.keys() & two.keys())
    one, two = {n: one[n] for n in names}, {n: two[n] for n in names}
    sa, sb = summary(one), summary(two)
    rng = random.Random(0)
    print(f"{len(names)} pieces | {a.name} | {b.name} | difference [95% paired bootstrap]")
    for k in ("root", "chord", "change_P", "change_R", "pred/gold", "labels/gold"):
        diffs = []
        for _ in range(2000):
            pick = [rng.choice(names) for _ in names]
            da = summary({str(i): one[n] for i, n in enumerate(pick)})[k]
            db = summary({str(i): two[n] for i, n in enumerate(pick)})[k]
            diffs.append(db - da)
        diffs.sort()
        low, high = diffs[50], diffs[1949]
        gap = sb[k] - sa[k]
        print(f"{k:12} | {sa[k]:.4f} | {sb[k]:.4f} | {gap:+.4f} [{low:+.4f}, {high:+.4f}]")
    for k in ("sixth_gold", "sixth_pred", "sixth_P", "sixth_R"):
        print(f"{k:12} | {sa[k]:.3f} | {sb[k]:.3f}")
    changed = sum(one[n] != two[n] for n in names)
    print(f"pieces with any count changed: {changed}")


def main() -> None:
    """Score one variant on one set, or compare two results files."""
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("set", nargs="?", choices=("chorales", "dcml-dev", "dcml-test"))
    args.add_argument("--variant", default="shipped", choices=sorted(VARIANTS))
    args.add_argument("--out", type=Path)
    args.add_argument("--per-corpus", type=int, default=3)
    args.add_argument("--change-cost", type=float, default=6.0)
    args.add_argument("--compare", nargs=2, type=Path)
    opts = args.parse_args()
    if opts.compare:
        compare(*opts.compare)
        return
    variant = VARIANTS[opts.variant]
    if opts.set == "chorales":
        pieces = chorales(variant)
    else:
        pieces = dcml(variant, opts.set == "dcml-test", opts.per_corpus, opts.change_cost)
    rows = {}
    with opts.out.open("w") as f:
        for name, counts in pieces:
            rows[name] = counts
            f.write(json.dumps({"name": name, "counts": counts}) + "\n")
            f.flush()
    print(opts.set, opts.variant, {k: round(v, 4) for k, v in summary(rows).items()})


if __name__ == "__main__":
    main()
