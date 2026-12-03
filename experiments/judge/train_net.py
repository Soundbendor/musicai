"""Train J-net on half B of the training chorales (``prepare.py`` writes the split).

Every chorale is used in every transposition that keeps it inside the token range
(-6 to +6 semitones). One chorale in ten of half B is held back for early stopping, by
mean bits of the lower voices.

Usage (``musicai-judge`` env, one GPU)::

    python experiments/judge/train_net.py --seed 0
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

import torch
from net import (
    HOLD,
    PAD,
    ChoraleTransformer,
    Config,
    flatten,
    grid,
    token_bits,
    transpose,
)
from torch import nn

from musicai.io import load_chorale

HERE = Path(__file__).parent
OUT = HERE / "results"


def load_grids(names):
    out = {}
    for n in names:
        try:
            g = grid(load_chorale(n))
        except Exception:  # unreadable or ungriddable files are skipped
            g = None
        if g is not None:
            out[n] = g
    return out


def examples(grids, context):
    """All transpositions of every grid, flattened to (tokens, voices, bars)."""
    seqs = []
    for rows, pos in grids.values():
        for k in range(-6, 7):
            moved = transpose(rows, k)
            if moved is not None:
                seqs.append(flatten(moved, pos))
    return [s for s in seqs if len(s[0]) > 8]


def batch(seqs, size, context, rng, device):
    """Random crops starting at a step boundary, padded to the longest."""
    picks = [seqs[rng.randrange(len(seqs))] for _ in range(size)]
    crops = []
    for tokens, voices, bars in picks:
        n = len(tokens)
        start = 4 * rng.randrange(max(1, (n - context - 1) // 4 + 1)) if n > context + 1 else 0
        end = min(n, start + context + 1)
        crops.append((tokens[start:end], voices[start:end], bars[start:end]))
    width = max(len(c[0]) for c in crops)
    t = torch.full((size, width), PAD, dtype=torch.long)
    v = torch.zeros((size, width), dtype=torch.long)
    b = torch.zeros((size, width), dtype=torch.long)
    for i, (tok, vo, ba) in enumerate(crops):
        t[i, : len(tok)] = torch.tensor(tok)
        v[i, : len(vo)] = torch.tensor(vo)
        b[i, : len(ba)] = torch.tensor(ba)
    return t.to(device), v.to(device), b.to(device)


def lower_bits(model, grids, device):
    bits = []
    for rows, pos in grids.values():
        bits += [x for voice, x in token_bits(model, rows, pos, device) if voice > 0]
    return sum(bits) / len(bits)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--steps", type=int, default=20000)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--eval-every", type=int, default=500)
    ap.add_argument("--patience", type=int, default=6)
    args = ap.parse_args()
    torch.manual_seed(args.seed)
    rng = random.Random(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    split = json.loads((OUT / "split.json").read_text())
    names = list(split["B"])
    random.Random(0).shuffle(names)  # the same held-back tenth for every seed
    held = max(1, len(names) // 10)
    val_grids, train_grids = load_grids(names[:held]), load_grids(names[held:])
    cfg = Config()
    seqs = examples(train_grids, cfg.context)
    print(
        f"{len(train_grids)} train and {len(val_grids)} validation chorales "
        f"({len(seqs)} transposed sequences); device {device}",
        flush=True,
    )
    model = ChoraleTransformer(cfg).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.05)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, args.lr, total_steps=args.steps)
    loss_fn = nn.CrossEntropyLoss(ignore_index=PAD)
    best, bad, history = math.inf, 0, []
    path = OUT / f"jnet_seed{args.seed}.pt"
    t0 = time.time()
    for step in range(1, args.steps + 1):
        model.train()
        t, v, b = batch(seqs, args.batch, cfg.context, rng, device)
        logits = model(t[:, :-1], v[:, 1:], b[:, 1:])
        loss = loss_fn(logits.reshape(-1, logits.shape[-1]), t[:, 1:].reshape(-1))
        opt.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        if step % args.eval_every == 0:
            val = lower_bits(model, val_grids, device)
            history.append({"step": step, "train_nats": loss.item(), "val_bits": val})
            print(
                f"step {step}: train {loss.item():.3f} nats, val {val:.4f} bits "
                f"({time.time() - t0:.0f}s)",
                flush=True,
            )
            if val < best - 1e-4:
                best, bad = val, 0
                torch.save({"config": cfg.__dict__, "state": model.state_dict()}, path)
            else:
                bad += 1
                if bad >= args.patience:
                    break
    (OUT / f"jnet_seed{args.seed}.json").write_text(
        json.dumps({"best_val_bits": best, "history": history, "hold": HOLD}, indent=1)
    )
    print(f"best validation {best:.4f} bits per lower-voice token -> {path}", flush=True)


if __name__ == "__main__":
    main()
