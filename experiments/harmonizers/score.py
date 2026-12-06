"""R3 step 6: score every harmonization, as written and homorhythmic, with every judge.

Sources: Bach and the conversion controls, R2's runs of ``rules``, ``AC-rules`` and
``pareto-AC``, and each baseline directory under ``results/``. Writes
``results/judged.json``; ``compare.py`` summarizes and tests it.

Usage (``musicai-judge`` env, one GPU)::

    python experiments/harmonizers/score.py
"""

from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import torch
from convert import homorhythmic

from musicai.fitness import StyleModel
from musicai.io import load_chorale

HERE = Path(__file__).parent
OUT = HERE / "results"
R2 = HERE.parent / "representation" / "results"
sys.path.insert(0, str(HERE.parent / "judge"))
from net import judge_bits, load  # noqa: E402
from run import measure  # noqa: E402
from validate import ngram_bits  # noqa: E402

OURS = ("rules", "AC-rules", "pareto-AC")
BASELINES = {
    "DP": "dp",
    "DeepBach-A": "deepbach_A",
    "Coconet-A": "coconet_A",
    "DeepBach released (leaked)": "deepbach_released",
    "Coconet port released (leaked)": "coconet_released",
}


def harmonizations(test):
    """Yield (source, chorale, seed, score)."""
    for name in test:
        yield "Bach", name, 0, load_chorale(name)
        for label in ("respelled", "piano-roll"):
            path = OUT / "controls" / f"{label}-{name.split('/')[-1]}.pkl"
            yield f"Bach {label}", name, 0, pickle.loads(path.read_bytes())
    for path in sorted((R2 / "runs").glob("*.json")):
        run = json.loads(path.read_text())
        if run["config"] in OURS:
            data = (R2 / "scores" / f"{run['task']:03d}.pkl").read_bytes()
            yield run["config"], run["chorale"], run["seed"], pickle.loads(data)
    for label, folder in BASELINES.items():
        runs = sorted((OUT / folder / "runs").glob("*.json"))
        if len(runs) != 200:
            raise SystemExit(f"{label}: {len(runs)} of 200 runs")
        for path in runs:
            run = json.loads(path.read_text())
            data = (OUT / folder / "scores" / f"{run['task']:03d}.pkl").read_bytes()
            yield label, run["chorale"], run["seed"], pickle.loads(data)


def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    nets = [load(str(p), device) for p in sorted(R2.glob("jnet_seed*.pt"))]
    assert len(nets) == 3, "expected R2's three J-net seeds"
    ngram = StyleModel.load(R2 / "ngram_B.json")
    style = StyleModel.load(R2 / "style_A.json")
    test = json.loads((R2 / "split.json").read_text())["test"]
    rows = []
    skipped = []
    for source, chorale, seed, score in harmonizations(test):
        try:
            homo = homorhythmic(score)
        except ValueError:  # a lower voice starts with a rest: no homorhythmic form
            skipped.append((source, chorale, seed))
            homo = None
        for form, s in (("written", score), ("homorhythmic", homo)):
            if s is None:
                continue
            judged = [judge_bits(n, s, device) for n in nets]
            row = {"source": source, "chorale": chorale, "seed": seed, "form": form}
            row.update(measure(s, style))
            row["ngram_B"] = ngram_bits(ngram, s)
            ok = all(j is not None for j in judged)
            row["jnet"] = sum(j["onsets"] for j in judged) / 3 if ok else None
            rows.append(row)
        if len(rows) % 200 == 0:
            print(len(rows), flush=True)
    (OUT / "judged.json").write_text(json.dumps(rows))
    print(f"{len(rows)} rows; {len(skipped)} runs without a homorhythmic form:")
    for k in sorted({x[0] for x in skipped}):
        print(" ", k, sum(1 for x in skipped if x[0] == k))


if __name__ == "__main__":
    main()
