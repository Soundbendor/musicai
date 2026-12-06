"""R3 step 4: Coconet retrained on half A, soprano fixed.

The network is the MIT PyTorch port's (``reference/coconet-pytorch``, lukewys). Training
and sampling are written here to follow the paper more closely than the port's scripts:
orderless-NADE masks (the number of known cells uniform), loss over the unknown cells
only, scaled by cells / unknown; random 128-step crops; transposition by -3..3; fresh
random numbers at every Gibbs step (the port's ``pred`` reseeds each call). Batch size,
steps and learning-rate schedule are the port's ``train.py``. A tenth of half A is held
out and the checkpoint with the lowest loss on it is kept.

Usage (``musicai-judge`` env, one GPU)::

    python experiments/harmonizers/coconet_run.py train        # resumes if interrupted
    python experiments/harmonizers/coconet_run.py sample       # 20 chorales x 10 seeds
"""

from __future__ import annotations

import argparse
import importlib.machinery
import json
import pickle
import random
import sys
import time
import types
from pathlib import Path

import numpy as np
import torch
from convert import columns, from_columns, piano_roll

from musicai.io import load_chorale
from musicai.score import Note

HERE = Path(__file__).parent.resolve()
ROOT = HERE.parents[1]
R2 = HERE.parent / "representation" / "results"
WORK = ROOT / "logs" / "coconet_A"  # weights (git-ignored)
OUT = HERE / "results" / "coconet_A"
sys.path.insert(0, str(ROOT / "reference" / "coconet-pytorch"))
# the port imports its audio and plotting tools at module level; none are used here
for _name in ("matplotlib", "matplotlib.pyplot", "mido", "soundfile", "pretty_midi"):
    _stub = types.ModuleType(_name)
    _stub.__spec__ = importlib.machinery.ModuleSpec(_name, None)
    sys.modules.setdefault(_name, _stub)

from coconet import Net  # noqa: E402
from hparams import MIN_MIDI_PITCH, I, P, T  # noqa: E402

SEEDS = 10


def split():
    return json.loads((R2 / "split.json").read_text())


def roll(score):
    """(4, steps) of MIDI numbers, -1 for rests; None if off the grid or not four voices."""
    if len(score.voices) != I:
        return None
    try:
        lower = columns(score)
        soprano = []
        for e in score.voices[0].events:
            midi = int(e.pitches[0].semitones) if isinstance(e, Note) else -1
            soprano.extend([midi] * round(float(e.duration.value) * 16))
    except ValueError:
        return None
    rows = [soprano] + [[-1 if p is None else p for p, _ in c] for c in lower]
    n = min(len(r) for r in rows)
    return np.array([r[:n] for r in rows])


def training_data():
    rolls = {n: roll(load_chorale(n)) for n in split()["A"]}
    names = sorted(n for n, r in rolls.items() if r is not None)
    random.Random(0).shuffle(names)
    held = len(names) // 10

    def crops(chosen, shifts):
        out = []
        for n in chosen:
            r = rolls[n]
            for s in shifts:
                x = np.where(r < 0, -1, r + s - MIN_MIDI_PITCH)
                sounding = ((x >= 0) & (x < P)).all(axis=0)
                starts = range(x.shape[1] - T + 1)
                out.extend(x[:, i : i + T] for i in starts if sounding[i : i + T].all())
        return np.stack(out)

    return crops(names[held:], range(-3, 4)), crops(names[:held], [0])


def loss_of(model, batch, generator):
    """The paper's loss: cross-entropy over unknown cells, scaled by cells / unknown."""
    n = batch.shape[0]
    cells = I * T
    known = torch.randint(0, cells, (n, 1), device=batch.device, generator=generator)
    order = torch.rand(n, cells, device=batch.device, generator=generator).argsort(1).argsort(1)
    mask = (order < known).float()
    x = torch.nn.functional.one_hot(batch, P).float()
    logits = model(x, mask.view(n, I, T))
    nll = torch.nn.functional.cross_entropy(
        logits.reshape(-1, P), batch.reshape(-1), reduction="none"
    ).view(n, cells)
    unknown = 1 - mask
    return ((nll * unknown).sum(1) / unknown.sum(1)).mean()


def train(steps, batch):
    WORK.mkdir(parents=True, exist_ok=True)
    device = "cuda"
    torch.manual_seed(0)
    fit, held = training_data()
    fit, held = torch.from_numpy(fit).long(), torch.from_numpy(held).long()
    print(f"{len(fit)} training crops, {len(held)} held out", flush=True)
    model = Net(64, 128).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=5e-5)
    step, best = 0, float("inf")
    last = WORK / "last.pt"
    if last.exists():
        saved = torch.load(last, map_location=device, weights_only=True)
        model.load_state_dict(saved["model"])
        optimizer.load_state_dict(saved["optimizer"])
        step, best = saved["step"], saved["best"]
    g = torch.Generator(device).manual_seed(step + 1)
    rng = np.random.default_rng(step + 1)
    check = held[:: max(1, len(held) // 256)][:256].to(device)
    t = time.time()
    model.train()
    while step < steps:
        for group in optimizer.param_groups:
            group["lr"] = 5e-5 * 0.75 ** (step // 5000)
        x = fit[rng.integers(0, len(fit), batch)].to(device)
        loss = loss_of(model, x, g)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        step += 1
        if step % 1000 == 0 or step == steps:
            model.eval()
            same = torch.Generator(device).manual_seed(0)
            with torch.no_grad():
                parts = [loss_of(model, c, same) for c in check.split(batch)]
            value = float(torch.stack(parts).mean())
            model.train()
            if value < best:
                best = value
                torch.save(model.state_dict(), WORK / "best.pt")
            state = {"model": model.state_dict(), "optimizer": optimizer.state_dict()}
            torch.save({**state, "step": step, "best": best}, last)
            print(
                f"step {step} train {loss.item():.3f} held {value:.3f} best {best:.3f} "
                f"{time.time() - t:.0f}s",
                flush=True,
            )


@torch.no_grad()
def harmonize(model, soprano, seeds, device):
    """Blocked Gibbs with the port's annealing, the soprano always known (one per seed)."""
    length = len(soprano)
    n = len(seeds)
    g = torch.Generator(device).manual_seed(seeds[0])
    y = torch.randint(0, P, (n, I, length), device=device, generator=g)
    y[:, 0] = soprano.to(device)
    steps = 2 * I * length
    for i in range(steps):
        share = max(0.001, 0.999 - i * (0.999 - 0.001) / (0.75 * steps))
        context = (torch.rand(n, I, length, device=device, generator=g) >= share).float()
        context[:, 0] = 1
        logits = model(torch.nn.functional.one_hot(y, P).float(), context)
        probs = torch.softmax(logits, -1).view(-1, P)
        draw = torch.multinomial(probs, 1, generator=g).view(n, I, length)
        y = torch.where(context.bool(), y, draw)
    return y.cpu().numpy() + MIN_MIDI_PITCH


def sample(weights, out):
    device = "cuda"
    model = Net(64, 128).to(device)
    model.load_state_dict(torch.load(weights, map_location=device, weights_only=True))
    model.eval()
    for sub in ("runs", "scores"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    for c, name in enumerate(split()["test"]):
        template = load_chorale(name)
        top = roll(template)[0]
        # the network has no rest symbol: a soprano rest is shown as the note before it
        for i in range(len(top)):
            if top[i] < 0:
                top[i] = top[i - 1]
        soprano = torch.from_numpy(top - MIN_MIDI_PITCH).long()
        y = harmonize(model, soprano, [c * SEEDS + s for s in range(SEEDS)], device)
        for seed in range(SEEDS):
            task = c * SEEDS + seed
            lower = [[(int(p), True) for p in y[seed, v]] for v in range(1, I)]
            score = from_columns(template, piano_roll(template, lower))
            row = {"task": task, "chorale": name, "seed": seed, "ticks": len(top)}
            (out / "runs" / f"{task:03d}.json").write_text(json.dumps(row))
            (out / "scores" / f"{task:03d}.pkl").write_bytes(pickle.dumps(score))
        print(name, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("phase", choices=["train", "sample"])
    ap.add_argument("--steps", type=int, default=80000)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--weights", type=Path, default=WORK / "best.pt")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    if a.phase == "train":
        train(a.steps, a.batch)
    else:
        sample(a.weights, a.out)


if __name__ == "__main__":
    main()
