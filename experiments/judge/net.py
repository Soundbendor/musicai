"""J-net: a small transformer over four-voice chorales, used as a held-out judge.

A score becomes a grid with one token per voice per sixteenth note: the MIDI pitch of a
note's onset, ``HOLD`` while it sounds, ``REST`` for silence. Steps are flattened soprano,
alto, tenor, bass, step after step, and each token also carries its voice and its position
in the bar. The model predicts every token from the ones before it. A harmonization is
judged by the mean bits of its alto, tenor and bass tokens (the soprano is given), so
lower is more like the chorales the model was trained on.

Needs the ``musicai-judge`` conda env (PyTorch). See ``PLAN.md``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from fractions import Fraction

import torch
from torch import nn

from musicai.score import Note, Rest, Score
from musicai.theory import Offset

PAD, REST, HOLD = 0, 1, 2
LOW, HIGH = 28, 96  # MIDI range of the pitch tokens (E1 to C7)
VOCAB = 3 + HIGH - LOW + 1
STEPS_PER_WHOLE = 16
VOICES = 4


def pitch_token(midi: int) -> int:
    return 3 + midi - LOW


def grid(score: Score) -> tuple[list[list[int]], list[int]] | None:
    """Return the token grid (steps x 4) and the bar position of each step, or None.

    None means the score cannot be put on a sixteenth grid (not four voices, a tuplet,
    an event shorter than a sixteenth, or a pitch outside the token range).
    """
    if len(score.voices) != VOICES:
        return None
    columns = []
    for voice in score.voices:
        col: list[int] = []
        for e in voice.events:
            steps = Fraction(e.duration.value) * STEPS_PER_WHOLE
            if steps.denominator != 1 or steps < 1:
                return None
            if isinstance(e, Note):
                midi = int(e.pitch.semitones)
                if not LOW <= midi <= HIGH or e.pitch.semitones != midi:
                    return None
                col += [pitch_token(midi)] + [HOLD] * (int(steps) - 1)
            elif isinstance(e, Rest):
                col += [REST] * int(steps)
            else:  # a chord inside one voice
                return None
        columns.append(col)
    n = max(len(c) for c in columns)
    for c in columns:
        c.extend([REST] * (n - len(c)))
    mm = score.meter_map
    positions = []
    for i in range(n):
        _, within = mm.locate(_offset(i))
        positions.append(int(Fraction(within.value) * STEPS_PER_WHOLE) % 64)
    return [[columns[v][i] for v in range(VOICES)] for i in range(n)], positions


def _offset(step: int) -> Offset:
    return Offset(Fraction(step, STEPS_PER_WHOLE))


def transpose(rows: list[list[int]], semitones: int) -> list[list[int]] | None:
    """Shift every pitch token; None if a pitch leaves the token range."""
    out = []
    for row in rows:
        new = []
        for t in row:
            moved = t + semitones if t >= 3 else t
            if not 0 <= moved < VOCAB or (t >= 3 and moved < 3):
                return None
            new.append(moved)
        out.append(new)
    return out


def flatten(rows: list[list[int]], positions: list[int]) -> tuple[list[int], list[int], list[int]]:
    """Tokens, voice ids and bar positions, step by step (S, A, T, B)."""
    tokens, voices, pos = [], [], []
    for row, p in zip(rows, positions, strict=True):
        for v, t in enumerate(row):
            tokens.append(t)
            voices.append(v)
            pos.append(p)
    return tokens, voices, pos


@dataclass
class Config:
    d_model: int = 192
    heads: int = 6
    layers: int = 4
    dropout: float = 0.2
    context: int = 512  # tokens (128 sixteenths, eight 4/4 bars)
    extra: dict[str, float] = field(default_factory=dict)


class ChoraleTransformer(nn.Module):
    def __init__(self, cfg: Config) -> None:
        super().__init__()
        self.cfg = cfg
        self.tok = nn.Embedding(VOCAB, cfg.d_model)
        self.voice = nn.Embedding(VOICES, cfg.d_model)
        self.bar = nn.Embedding(64, cfg.d_model)
        self.pos = nn.Embedding(cfg.context, cfg.d_model)
        layer = nn.TransformerEncoderLayer(
            cfg.d_model,
            cfg.heads,
            4 * cfg.d_model,
            cfg.dropout,
            batch_first=True,
            norm_first=True,
        )
        self.body = nn.TransformerEncoder(layer, cfg.layers)
        self.norm = nn.LayerNorm(cfg.d_model)
        self.head = nn.Linear(cfg.d_model, VOCAB)

    def forward(
        self, tokens: torch.Tensor, voices: torch.Tensor, bars: torch.Tensor
    ) -> torch.Tensor:
        """Logits for the token after each position (inputs are already shifted)."""
        n = tokens.shape[1]
        idx = torch.arange(n, device=tokens.device)
        x = self.tok(tokens) + self.voice(voices) + self.bar(bars) + self.pos(idx)[None]
        mask = nn.Transformer.generate_square_subsequent_mask(n, device=tokens.device)
        h = self.body(x, mask=mask, is_causal=True)
        return self.head(self.norm(h))


def _windows(n: int, context: int) -> list[tuple[int, int, int]]:
    """(start, end, first scored) windows covering targets 1..n-1 with overlap."""
    if n <= context:
        return [(0, n, 1)]
    out, start, scored = [], 0, 1
    half = context // 2
    while True:
        end = min(start + context, n)
        out.append((start, end, scored))
        if end == n:
            return out
        scored = end
        start = end - half


@torch.no_grad()
def token_bits(
    model: ChoraleTransformer, rows: list[list[int]], positions: list[int], device: str
) -> list[tuple[int, float]]:
    """(voice, bits) for every token after the first, under ``model``."""
    model.eval()
    tokens, voices, bars = flatten(rows, positions)
    out: list[tuple[int, float]] = []
    t = torch.tensor(tokens, device=device)
    v = torch.tensor(voices, device=device)
    b = torch.tensor(bars, device=device)
    # Input at i predicts target at i+1, so the target's voice and bar go with input i+1.
    for start, end, scored in _windows(len(tokens), model.cfg.context + 1):
        inp = slice(start, end - 1)
        logits = model(t[None, inp], v[None, start + 1 : end], b[None, start + 1 : end])[0]
        logp = torch.log_softmax(logits.float(), -1)
        for k in range(max(scored, start + 1), end):
            j = k - start - 1
            out.append((voices[k], -logp[j, tokens[k]].item() / math.log(2)))
    return out


def judge_bits(model: ChoraleTransformer, score: Score, device: str) -> dict[str, float] | None:
    """Mean bits of the alto, tenor and bass tokens, all of them and onsets only.

    None if the score has no grid. ``onsets`` counts only tokens that start a note, so it
    measures the pitches chosen; ``all`` also counts holds and rests (the rhythm).
    """
    g = grid(score)
    if g is None:
        return None
    rows, positions = g
    tokens, _, _ = flatten(rows, positions)
    scored = token_bits(model, rows, positions, device)
    lower = [(tokens[k + 1], b) for k, (v, b) in enumerate(scored) if v > 0]
    onsets = [b for t, b in lower if t >= 3]
    return {
        "all": sum(b for _, b in lower) / len(lower),
        "onsets": sum(onsets) / len(onsets) if onsets else math.nan,
    }


def load(path: str, device: str) -> ChoraleTransformer:
    """Load a model saved by ``train_net.py``."""
    saved = torch.load(path, map_location=device)
    model = ChoraleTransformer(Config(**saved["config"])).to(device)
    model.load_state_dict(saved["state"])
    return model.eval()
