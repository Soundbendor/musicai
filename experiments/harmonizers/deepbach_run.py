"""R3 step 4: DeepBach retrained on half A, soprano fixed.

Uses the upstream code unchanged (``reference/deepbach``, Ghadjeres/DeepBach, MIT) with
its default sizes and sampling settings. Two things differ. The training pieces are
R2's half A. The key metadata is the notated key signature, not DeepBach's floating-key
analysis, which would read the alto, tenor and bass of the test chorale: harmonizers
here get the soprano, key signature, meter and fermatas only.

Usage (``musicai-judge`` env, one GPU)::

    python experiments/harmonizers/deepbach_run.py train
    python experiments/harmonizers/deepbach_run.py sample --chorale 0      # 0-19, ten seeds each
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import pickle
import random
import sys
from pathlib import Path

import music21
import numpy as np
import torch
from convert import from_columns

from musicai.io import load_chorale

HERE = Path(__file__).parent.resolve()
ROOT = HERE.parents[1]
R2 = HERE.parent / "representation" / "results"
WORK = ROOT / "logs" / "deepbach_A"  # tensor cache and weights (git-ignored)
OUT = HERE / "results" / "deepbach_A"
RELEASE = ROOT / "logs" / "deepbach_released" / "x" / "resources"
sys.path.insert(0, str(ROOT / "reference" / "deepbach"))

from DatasetManager.chorale_dataset import ChoraleDataset  # noqa: E402
from DatasetManager.helpers import SLUR_SYMBOL  # noqa: E402
from DatasetManager.metadata import FermataMetadata, KeyMetadata, TickMetadata  # noqa: E402
from DeepBach.model_manager import DeepBach  # noqa: E402
from DeepBach.voice_model import VoiceModel  # noqa: E402

# upstream predates music21 7, which dropped Stream.flat
music21.stream.Stream.flat = property(lambda self: self.flatten())
# upstream predates weights_only loading. Files written here are loaded in full; the
# downloaded release is only ever loaded with weights_only=True (see ``released``)
_load = torch.load
torch.load = functools.partial(_load, weights_only=False)

SEEDS = 10
ITERATIONS = 500
SIZES = {
    "note_embedding_dim": 20,
    "meta_embedding_dim": 20,
    "num_layers": 2,
    "lstm_hidden_size": 256,
    "dropout_lstm": 0.5,
    "linear_hidden_size": 256,
}


class SignatureKey(KeyMetadata):
    """The notated key signature throughout, in place of a floating-key analysis."""

    def evaluate(self, chorale, subdivision):
        signatures = chorale.parts[0].recurse().getElementsByClass(music21.key.KeySignature)
        sharps = signatures[0].sharps if signatures else 0
        # transposition can give signatures past seven accidentals: use the enharmonic one
        if abs(sharps) > 7:
            sharps -= 12 if sharps > 0 else -12
        length = int(chorale.duration.quarterLength * subdivision)
        return np.full((length,), self.get_index(sharps), dtype=np.int32)


def split():
    return json.loads((R2 / "split.json").read_text())


def pieces():
    return (music21.corpus.parse(n) for n in split()["A"])


def dataset():
    return ChoraleDataset(
        corpus_it_gen=pieces,
        name="r3_half_A",
        voice_ids=[0, 1, 2, 3],
        metadatas=[FermataMetadata(), TickMetadata(subdivision=4), SignatureKey()],
        sequences_size=8,
        subdivision=4,
        cache_dir=str(WORK / "cache"),
    )


def build():
    """The dataset (made once, then cached) and the four voice models."""
    data = dataset()
    path = Path(data.filepath)
    if path.exists():
        data = torch.load(path)
        data.corpus_it_gen = pieces
    else:
        tensors = data.tensor_dataset  # builds the vocabularies too
        torch.save(data, path)
        assert tensors is not None
    return data, DeepBach(dataset=data, **SIZES)


def keep_best():
    """Save a voice model only when its validation loss improves.

    Upstream saves after every epoch, so the last one stays; on half A the validation
    loss turns up after a few epochs.
    """
    loss_and_acc, save = VoiceModel.loss_and_acc, VoiceModel.save

    def watched(self, dataloader, optimizer=None, phase="train"):
        loss, acc = loss_and_acc(self, dataloader, optimizer=optimizer, phase=phase)
        if phase == "test":
            self.latest = float(loss)
        return loss, acc

    def save_if_better(self):
        if self.latest < getattr(self, "best", float("inf")):
            self.best = self.latest
            save(self)

    VoiceModel.loss_and_acc, VoiceModel.save = watched, save_if_better


def train(epochs, batch):
    (WORK / "models").mkdir(parents=True, exist_ok=True)
    (WORK / "cache").mkdir(parents=True, exist_ok=True)
    os.chdir(WORK)  # upstream saves to ./models
    random.seed(0)
    np.random.seed(0)
    torch.manual_seed(0)
    _, model = build()
    keep_best()
    model.train(batch_size=batch, num_epochs=epochs)


def soprano(data, piece):
    """The soprano's tick tensor in the half-A vocabulary, and the notes it lacks."""
    known = dict(data.note2index_dicts[0])
    names = dict(data.index2note_dicts[0])
    size = len(known)
    tensor = data.part_to_tensor(piece.parts[0], 0, 0.0, piece.flatten().highestTime)
    added = {i: n for n, i in data.note2index_dicts[0].items() if i >= size}
    data.note2index_dicts[0], data.index2note_dicts[0] = known, names
    for index, name in added.items():
        midi = music21.pitch.Pitch(name).midi
        same = [i for n, i in known.items() if _midi(n) == midi]
        tensor[tensor == index] = same[0] if same else known.get("OOR", 0)
    return tensor[0], sorted(added.values())


def _midi(name):
    try:
        return music21.pitch.Pitch(name).midi if name[0] in "ABCDEFG" else None
    except music21.pitch.PitchException:
        return None


def lower_columns(data, tensor):
    """Generated ticks as lower-voice columns; count symbols that are not music."""
    columns, odd = [], 0
    for v in (1, 2, 3):
        column, current = [], None
        for index in tensor[v].tolist():
            name = data.index2note_dicts[v][index]
            if name == SLUR_SYMBOL:
                column.append((current, False))
                continue
            if name[0] in "ABCDEFG":
                current = name.replace("-", "b")
            else:
                odd += name != "rest"
                current = None
            column.append((current, True))
        columns.append(column)
    return columns, odd


def released():
    """The published weights and vocabulary, with the notated key signature as input.

    The download is untrusted, so nothing in it is unpickled beyond tensors and the
    upstream classes named here.
    """
    torch.load = functools.partial(_load, weights_only=True)
    os.chdir(RELEASE)
    known = [
        ChoraleDataset,
        FermataMetadata,
        KeyMetadata,
        TickMetadata,
        music21.corpus.chorales.Iterator,
    ]
    name = "ChoraleDataset([0, 1, 2, 3],bach_chorales,['fermata', 'tick', 'key'],8,4)"
    with torch.serialization.safe_globals(known):
        data = torch.load(RELEASE / "dataset_cache" / "datasets" / name)
    data.metadatas = [FermataMetadata(), TickMetadata(subdivision=4), SignatureKey()]
    return data, DeepBach(dataset=data, **SIZES)


def sample(only, published):
    if published:
        data, model = released()
        out = HERE / "results" / "deepbach_released"
    else:
        os.chdir(WORK)
        data, model = build()
        out = OUT
    model.load()
    model.cuda()
    for sub in ("runs", "scores"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    for c, name in enumerate(split()["test"]):
        if only is not None and c != only:
            continue
        piece = music21.corpus.parse(name)
        top, unknown = soprano(data, piece)
        metadata = data.get_metadata_tensor(piece)
        length = len(top)
        template = load_chorale(name)
        # upstream's default is 500 iterations for 64 ticks: keep that many per tick
        iterations = round(ITERATIONS * length / 64)
        for seed in range(SEEDS):
            task = c * SEEDS + seed
            random.seed(seed)
            np.random.seed(seed)
            torch.manual_seed(seed)
            start = data.random_score_tensor(length)
            start[0] = top
            with torch.no_grad():
                _, tensor, _ = model.generation(
                    num_iterations=iterations,
                    sequence_length_ticks=length,
                    tensor_chorale=start,
                    tensor_metadata=metadata[:, :length],
                    voice_index_range=[1, 4],
                    random_init=True,
                )
            assert torch.equal(tensor[0].long(), top.long()), "soprano changed"
            columns, odd = lower_columns(data, tensor)
            score = from_columns(template, columns)
            row = {
                "task": task,
                "chorale": name,
                "seed": seed,
                "odd_symbols": odd,
                "unknown_soprano": unknown,
                "ticks": length,
            }
            (out / "runs" / f"{task:03d}.json").write_text(json.dumps(row))
            (out / "scores" / f"{task:03d}.pkl").write_bytes(pickle.dumps(score))
            print(json.dumps(row), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("phase", choices=["train", "sample"])
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--chorale", type=int, help="one test chorale (0-19); default all")
    ap.add_argument("--released", action="store_true", help="sample with the published weights")
    a = ap.parse_args()
    if a.phase == "train":
        train(a.epochs, a.batch)
    else:
        sample(a.chorale, a.released)


if __name__ == "__main__":
    main()
