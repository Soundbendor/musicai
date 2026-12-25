"""Choose each chorale's local keys from its sonorities, tuned against When-in-Rome.

A hidden Markov model over the 24 major and minor keys with one step per quarter note.
The tables (pitch class, chord degree and quality, chord at a fermata, final chord, each
by mode) are counts from the analyses. Eight weights on those terms and on the costs of
changing key or leaving the written signature are tuned by coordinate search. Tables and
weights come from training chorales only. The development score is 5-fold cross-validated.

    python experiments/romanalysis/cache_chorales.py
    python experiments/romanalysis/keyfind.py            # development chorales
    python experiments/romanalysis/keyfind.py --test     # held-out chorales
    python experiments/romanalysis/keyfind.py --tables   # the package's tables and weights

``--tables`` fits on the development chorales and prints ``_PC``, ``_CHORD``, ``_FERMATA``,
``_FINAL`` and the weights as they stand in ``src/musicai/_analysis/keyfinding.py``.
``--shipped`` keeps the package's weights instead of tuning them (with ``--test`` and
``--tables``).
"""

from __future__ import annotations

import argparse
import json
import math
import textwrap
from bisect import bisect_right
from pathlib import Path

import numpy as np

from musicai._analysis import keyfinding
from musicai.theory import Key

CACHE = Path(__file__).parent / "logs" / "chorales.jsonl"
MODES = ("major", "minor")
QUALITIES = {
    (0, 4, 7): 0,
    (0, 3, 7): 1,
    (0, 3, 6): 2,
    (0, 4, 8): 3,
    (0, 4, 7, 10): 4,
    (0, 3, 7, 10): 5,
    (0, 4, 7, 11): 6,
    (0, 3, 6, 10): 7,
    (0, 3, 6, 9): 8,
}
OTHER = len(QUALITIES)
NAMES = ("pc", "chord", "fermata", "final", "change", "distance", "mode", "signature")
START = (1.0, 1.0, 1.0, 1.0, 6.0, 1.0, 1.0, 1.0)
GRID = (0.0, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0)
# The weights the package ships, in the order of NAMES.
SHIPPED = (
    keyfinding._W_PC,
    keyfinding._W_CHORD,
    keyfinding._W_FERMATA,
    keyfinding._W_FINAL,
    keyfinding.CHANGE_COST,
    keyfinding._W_DISTANCE,
    keyfinding._W_MODE,
    keyfinding._W_SIGNATURE,
)

# Key state k = tonic pitch class + 12 * mode.
TONIC = np.arange(24) % 12
MODE = np.arange(24) // 12


def _fifths(tonic: int, mode: int) -> int:
    return (((tonic + 3 * mode) * 7) + 5) % 12 - 5


def _circle(a: int, b: int) -> int:
    return min((a - b) % 12, (b - a) % 12)


FIFTHS = [_fifths(int(t), int(m)) for t, m in zip(TONIC, MODE, strict=True)]
DISTANCE = np.array([[_circle(a, b) for b in FIFTHS] for a in FIFTHS], dtype=float)
DIFFERENT_MODE = (MODE[:, None] != MODE[None, :]).astype(float)


def _quality(root: int, pcs: list[int]) -> int:
    return QUALITIES.get(tuple(sorted((p - root) % 12 for p in pcs)), OTHER)


class Piece:
    """One piece cut into quarter-note steps."""

    def __init__(
        self,
        name: str,
        pcs: np.ndarray,
        chords: list,
        gold: np.ndarray,
        signature: np.ndarray,
        fermatas: list[int],
        test: bool = False,
    ) -> None:
        self.name, self.test = name, test
        self.pcs, self.chords, self.gold = pcs, chords, gold
        self.signature, self.fermatas = signature, fermatas

    @classmethod
    def from_record(cls, record: dict) -> Piece:
        """Build a chorale from one line of the cache."""
        # A sonority sounds until its own stop time, so a rest is silence and the last
        # sonority counts its written length. musicai._analysis.keyfinding counts the same way.
        rows, stops = record["rows"], record["stops"]
        end = max(stops)
        steps = math.ceil(end)
        total = np.zeros((steps, 12))
        weight: list[dict] = [{} for _ in range(steps)]
        for (onset, pcs, _, chord, _), stop in zip(rows, stops, strict=True):
            for step in range(int(onset), math.ceil(stop)):
                span = min(stop, step + 1) - max(onset, step)
                total[step, pcs] += span
                if chord is not None:
                    label = (chord[0], _quality(*chord))
                    weight[step][label] = weight[step].get(label, 0.0) + span
        gold = record["gold"]
        onsets = [r[0] for r in gold]
        keys = [gold[max(bisect_right(onsets, step) - 1, 0)] for step in range(steps)]
        return cls(
            record["name"],
            total,
            [max(w, key=w.__getitem__) if w else None for w in weight],
            np.array([r[1] + 12 * MODES.index(r[2]) for r in keys]),
            np.full(steps, Key(record["signature"]).signature),
            sorted({int(f) for f in record["fermatas"] if f < end}),
            record["test"],
        )


def fit_tables(pieces: list[Piece]) -> dict[str, np.ndarray]:
    """Return add-one smoothed log probabilities counted from the analyses."""
    counts = {name: table + 1 for name, table in count_tables(pieces).items()}
    out = {"pc": np.log(counts["pc"] / counts["pc"].sum(axis=1, keepdims=True))}
    for table in ("chord", "fermata", "final"):
        out[table] = np.log(counts[table] / counts[table].sum(axis=(1, 2), keepdims=True))
    return out


def count_tables(pieces: list[Piece]) -> dict[str, np.ndarray]:
    """Return the raw counts behind :func:`fit_tables`."""
    counts = {
        "pc": np.zeros((2, 12)),
        "chord": np.zeros((2, 12, OTHER + 1)),
        "fermata": np.zeros((2, 12, OTHER + 1)),
        "final": np.zeros((2, 12, OTHER + 1)),
    }
    for piece in pieces:
        for step, key in enumerate(piece.gold):
            mode, tonic = divmod(int(key), 12)
            counts["pc"][mode] += np.roll(piece.pcs[step], -tonic)
            chord = piece.chords[step]
            if chord is not None:
                counts["chord"][mode, (chord[0] - tonic) % 12, chord[1]] += 1
        for table, steps in (("fermata", piece.fermatas), ("final", [len(piece.gold) - 1])):
            for step in steps:
                chord = piece.chords[step]
                if chord is not None:
                    mode, tonic = divmod(int(piece.gold[step]), 12)
                    counts[table][mode, (chord[0] - tonic) % 12, chord[1]] += 1
    return counts


def package_source(counts: dict[str, np.ndarray], weights: tuple[float, ...]) -> str:
    """Return the tables and weights as the constants of ``musicai._analysis.keyfinding``."""
    rows = ",\n".join(
        "    (" + ", ".join(str(round(float(v))) for v in row) + ")" for row in counts["pc"]
    )
    out = [f"_PC = (\n{rows},\n)"]
    for table in ("chord", "fermata", "final"):
        modes = []
        for mode in range(2):
            items = [
                f"({d}, {q}): {int(n)}"
                for d in range(12)
                for q in range(OTHER + 1)
                if (n := counts[table][mode, d, q])
            ]
            body = textwrap.fill(
                ", ".join(items) + ",", 88, initial_indent=" " * 8, subsequent_indent=" " * 8
            )
            modes.append("    {\n" + body + "\n    },")
        out.append(f"# fmt: off\n_{table.upper()} = (\n" + "\n".join(modes) + "\n)\n# fmt: on")
    w = dict(zip(NAMES, weights, strict=True))
    out.append(
        f"_W_PC, _W_CHORD, _W_FERMATA, _W_FINAL = "
        f"{w['pc']}, {w['chord']}, {w['fermata']}, {w['final']}"
    )
    out.append(
        f"_W_DISTANCE, _W_MODE, _W_SIGNATURE = {w['distance']}, {w['mode']}, {w['signature']}"
    )
    out.append(f"CHANGE_COST = {w['change']}")
    return "\n".join(out)


def _signature_cost(written: int) -> np.ndarray:
    # A Dorian signature has one flat fewer than the minor key it stands for.
    return np.array(
        [
            min(_circle(f, written), _circle(f + 1, written) + 0.5 if m else 12)
            for f, m in zip(FIFTHS, MODE, strict=True)
        ]
    )


def terms(piece: Piece, tables: dict[str, np.ndarray]) -> tuple[np.ndarray, ...]:
    """Return the piece's unweighted (steps, 24) emission terms and its signature cost."""
    steps = len(piece.gold)
    pc = np.stack([piece.pcs @ np.roll(tables["pc"][MODE[k]], TONIC[k]) for k in range(24)], axis=1)
    chord, fermata, final = (np.zeros((steps, 24)) for _ in range(3))
    places = (
        (chord, "chord", range(steps)),
        (fermata, "fermata", piece.fermatas),
        (final, "final", [steps - 1]),
    )
    for out, table, where in places:
        for step in where:
            label = piece.chords[step]
            if label is not None:
                out[step] = tables[table][MODE, (label[0] - TONIC) % 12, label[1]]
    cost = {int(f): _signature_cost(int(f)) for f in set(piece.signature)}
    signature = np.stack([cost[int(f)] for f in piece.signature])
    return pc, chord, fermata, final, signature


def decode(parts: tuple[np.ndarray, ...], weights: tuple[float, ...]) -> np.ndarray:
    """Return the most probable key of each step."""
    pc, chord, fermata, final, signature = parts
    w_pc, w_chord, w_fermata, w_final, change, distance, mode, w_signature = weights
    emit = w_pc * pc + w_chord * chord + w_fermata * fermata + w_final * final
    emit = emit - w_signature * signature
    move = -(change + distance * DISTANCE + mode * DIFFERENT_MODE)
    np.fill_diagonal(move, 0.0)
    score = emit[0]
    back = np.zeros(emit.shape, dtype=int)
    for step in range(1, len(emit)):
        total = score[:, None] + move
        back[step] = total.argmax(axis=0)
        score = total.max(axis=0) + emit[step]
    path = np.empty(len(emit), dtype=int)
    path[-1] = score.argmax()
    for step in range(len(emit) - 1, 0, -1):
        path[step - 1] = back[step, path[step]]
    return path


def mirex(gold: int, got: int) -> float:
    """Return the MIREX key score: fifth .5, relative .3, parallel .2."""
    (gm, gt), (m, t) = divmod(gold, 12), divmod(got, 12)
    if gold == got:
        return 1.0
    if gm == m and (t - gt) % 12 in (5, 7):
        return 0.5
    if gm != m and (t - gt) % 12 == (9 if gm == 0 else 3):
        return 0.3
    return 0.2 if gm != m and t == gt else 0.0


def _changes(path: np.ndarray) -> list[int]:
    return [i for i in range(1, len(path)) if path[i] != path[i - 1]]


def _matched(a: list[int], b: list[int]) -> int:
    """Count one-to-one matches within one step."""
    free = list(b)
    n = 0
    for x in a:
        near = [y for y in free if abs(x - y) <= 1]
        if near:
            free.remove(min(near, key=lambda y: abs(x - y)))
            n += 1
    return n


def score(pieces: list[Piece], paths: list[np.ndarray]) -> dict[str, float]:
    """Return time-weighted key accuracy and modulation-boundary precision and recall."""
    steps = exact = tonic = partial = hits = found = true = 0
    for piece, path in zip(pieces, paths, strict=True):
        steps += len(path)
        exact += int((path == piece.gold).sum())
        tonic += int((path % 12 == piece.gold % 12).sum())
        partial += sum(mirex(int(g), int(p)) for g, p in zip(piece.gold, path, strict=True))
        a, b = _changes(path), _changes(piece.gold)
        hits += _matched(a, b)
        found += len(a)
        true += len(b)
    return {
        "key": exact / steps,
        "tonic": tonic / steps,
        "mirex": partial / steps,
        "change_precision": hits / found if found else 0.0,
        "change_recall": hits / true if true else 0.0,
        "change_ratio": found / true if true else 0.0,
    }


def tune(pieces: list[Piece], tables: dict[str, np.ndarray], rounds: int = 3) -> tuple[float, ...]:
    """Return the weights that maximize the mean of exact-key accuracy and MIREX score."""
    parts = [terms(p, tables) for p in pieces]

    def value(weights: tuple[float, ...]) -> float:
        s = score(pieces, [decode(t, weights) for t in parts])
        return s["key"] + s["mirex"]

    weights = START
    best = value(weights)
    for _ in range(rounds):
        before = best
        for i in range(len(weights)):
            for v in GRID:
                trial = (*weights[:i], v, *weights[i + 1 :])
                got = value(trial)
                if got > best:
                    weights, best = trial, got
        if best == before:
            break
    return weights


def baselines(pieces: list[Piece]) -> dict[str, dict[str, float]]:
    """Return the scores of the two key-signature baselines."""
    major, final = [], []
    for piece in pieces:
        tonic = (int(piece.signature[0]) * 7) % 12
        major.append(np.full(len(piece.gold), tonic))
        last = piece.chords[-1]
        minor = (tonic + 9) % 12
        use_minor = last is not None and last[0] in (minor, (minor + 7) % 12)
        final.append(np.full(len(piece.gold), minor + 12 if use_minor else tonic))
    return {"signature, major": score(pieces, major), "signature + final": score(pieces, final)}


def _show(name: str, s: dict[str, float]) -> None:
    print(f"{name:20s}" + " ".join(f"{k}={v:.3f}" for k, v in s.items()))


def main() -> None:
    """Tune on the development chorales and report."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="score the held-out chorales")
    parser.add_argument(
        "--tables", action="store_true", help="print the package's tables and weights"
    )
    parser.add_argument(
        "--shipped", action="store_true", help="use the package's weights instead of tuning"
    )
    args = parser.parse_args()
    pieces = [Piece.from_record(json.loads(line)) for line in CACHE.read_text().splitlines()]
    dev = [p for p in pieces if not p.test]
    if args.tables:
        weights = SHIPPED if args.shipped else tune(dev, fit_tables(dev))
        print(package_source(count_tables(dev), weights))
        return
    if args.test:
        held = [p for p in pieces if p.test]
        tables = fit_tables(dev)
        weights = SHIPPED if args.shipped else tune(dev, tables)
        print(f"{len(held)} held-out chorales; weights", dict(zip(NAMES, weights, strict=True)))
        for name, s in baselines(held).items():
            _show(name, s)
        _show("model", score(held, [decode(terms(p, tables), weights) for p in held]))
        return
    paths: list = [None] * len(dev)
    for fold in range(5):
        train = [p for i, p in enumerate(dev) if i % 5 != fold]
        tables = fit_tables(train)
        weights = tune(train, tables)
        print(f"fold {fold}:", dict(zip(NAMES, weights, strict=True)), flush=True)
        for i in range(fold, len(dev), 5):
            paths[i] = decode(terms(dev[i], tables), weights)
    print(f"{len(dev)} development chorales")
    for name, s in baselines(dev).items():
        _show(name, s)
    _show("model (5-fold)", score(dev, paths))


if __name__ == "__main__":
    main()
