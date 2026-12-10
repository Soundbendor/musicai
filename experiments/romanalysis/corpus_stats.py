"""Corpus statistics over the step-2 Roman-numeral labels for the 20 R2 test chorales.

Reads the label files written by ``run_chorales.py`` (no re-analysis, no musicai import)
and writes ``results/corpus_stats.md``: chord-root distribution, seventh-chord share,
secondary-function targets, root motion between diatonic neighbors, the chord before each
cadence, harmonic rhythm, and key use. These are descriptive counts of the *labels*, which
are themselves unverified (no accuracy yet; see PLAN.md step 3).

Usage::

    python experiments/romanalysis/corpus_stats.py
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).parent
LABELS = HERE / "results" / "labels"
OUT = HERE / "results" / "corpus_stats.md"

LINE = re.compile(r"^@(\S+) (\S+ \S+): (.+?)(?:  \[([A-Z]+)\])?$")
ROOT = re.compile(r"^([#b]?)([ivIV]+|[°o+ø]*)")
DEGREES = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7}
SEVENTH_FIGURES = {"7", "65", "43", "42", "2"}


def parse(path: Path) -> list[tuple[Fraction, str, str, str | None]]:
    """Return (offset, key, numeral, cadence) per harmony; '?' marks no reading."""
    rows = []
    for line in path.read_text().splitlines():
        m = LINE.match(line.strip())
        if m is None:
            raise ValueError(f"{path.name}: unparsed line {line!r}")
        offset, key, numeral, cadence = m.groups()
        rows.append((Fraction(offset), key, numeral.strip(), cadence))
    return rows


def primary(numeral: str) -> tuple[str, str]:
    """Split a label into (degree token, rest); the rest holds quality and figure."""
    head = numeral.split("/", maxsplit=1)[0]
    m = re.match(r"^([#b]?[ivIV]+)(.*)$", head)
    if m is None:
        return head, ""
    return m.group(1), m.group(2)


def degree_of(root: str) -> int | None:
    """Scale degree (1-7) of a primary root, ignoring case and quality marks."""
    base = re.sub(r"^[#b]", "", root).lower().rstrip("°o+ø")
    return DEGREES.get(base)


def motion(a: int, b: int) -> str:
    """Name the root motion from degree a to degree b (both 1-7)."""
    step = (b - a) % 7
    if step == 0:
        return "repeat"
    if step in (3, 4):  # up a fifth or down a fourth
        return "up 5th/down 4th"
    if step in (2, 5):  # up a third (+2) or down a third (+5)
        return "third"
    return "step"


def main() -> None:  # noqa: PLR0912, PLR0915 - one pass over several tables
    files = sorted(LABELS.glob("*.txt"))
    roots: Counter[str] = Counter()
    sevenths = total = unknown = 0
    secondary_targets: Counter[str] = Counter()
    secondary = 0
    motions: Counter[str] = Counter()
    pre_cadence: Counter[str] = Counter()
    durations: list[Fraction] = []
    modes: Counter[str] = Counter()
    key_changes = 0
    chorales_per_mode: Counter[str] = Counter()

    for path in files:
        rows = parse(path)
        keys = [key for _, key, _, _ in rows]
        key_changes += sum(a != b for a, b in pairwise(keys))
        mode = rows[0][1].split()[-1]
        chorales_per_mode[mode] += 1
        for (off, key, numeral, cad), nxt in zip(rows, [*rows[1:], None], strict=False):
            total += 1
            modes[key.split()[-1]] += 1
            if nxt is not None:
                durations.append(nxt[0] - off)
            if numeral == "?":
                unknown += 1
                continue
            if "/" in numeral:
                secondary += 1
                secondary_targets[numeral.split("/")[1]] += 1
            root, fig = primary(numeral)
            if "/" not in numeral:
                roots[root] += 1
                if re.search(r"7|65|43|42|2$", fig) and fig not in ("", "6", "64", "6/", "6/4"):
                    sevenths += 1
            if cad in ("PAC", "IAC", "HC", "PC", "DC"):
                pre_cadence[numeral] += 1
        # Root motion between adjacent primary (non-secondary, labeled) harmonies in one key
        prev = None
        for _, key, numeral, _ in rows:
            if numeral in ("?",) or "/" in numeral:
                prev = None
                continue
            d = degree_of(primary(numeral)[0])
            if prev is not None and d is not None and prev[0] == key:
                motions[motion(prev[1], d)] += 1
            prev = (key, d) if d is not None else None

    def pct(n: int, d: int) -> str:
        return f"{100 * n / d:.1f}%" if d else "n/a"

    labeled = total - unknown
    prim = sum(roots.values())
    lines = [
        "# Corpus statistics over the step-2 labels",
        "",
        "Descriptive counts over the label files in `results/labels/` (20 R2 test chorales).",
        "The labels are not yet verified (step 3 needs the Czarnecki analyses), so read these as",
        "properties of the analyzer's output, not of Bach.",
        "",
        f"- Chorales: {len(files)}; first key by mode: "
        + ", ".join(f"{m} {n}" for m, n in chorales_per_mode.most_common())
        + ".",
        f"- Harmonies: {total}; no reading: {unknown} ({pct(unknown, total)})",
        f"- Secondary functions: {secondary} of {labeled} labeled ({pct(secondary, labeled)})",
        f"- Seventh chords among primary labels: {sevenths} of {prim} ({pct(sevenths, prim)})",
        f"- Key changes within chorales: {key_changes}",
        "",
        "## Primary chord roots",
        "",
        "| Root | Count | Share |",
        "|---|---|---|",
    ]
    prim_total = sum(roots.values())
    for root, n in roots.most_common():
        lines.append(f"| {root} | {n} | {pct(n, prim_total)} |")
    lines += ["", "## Secondary-function targets", "", "| Target | Count |", "|---|---|"]
    for target, n in secondary_targets.most_common():
        lines.append(f"| {target} | {n} |")
    lines += [
        "",
        "## Root motion between adjacent diatonic labels (same key)",
        "",
        "| Motion | Count | Share |",
        "|---|---|---|",
    ]
    m_total = sum(motions.values())
    for name, n in motions.most_common():
        lines.append(f"| {name} | {n} | {pct(n, m_total)} |")
    lines += [
        "",
        "## Labels carrying a cadence tag (the chord at a fermata)",
        "",
        "| Label | Count |",
        "|---|---|",
    ]
    for numeral, n in pre_cadence.most_common():
        lines.append(f"| {numeral} | {n} |")
    if durations:
        median = float(statistics.median(durations))
        lines += [
            "",
            "## Harmonic rhythm: not reported",
            "",
            f"Label changes are a median {median:.2f} quarter notes apart, "
            "which is far too fast for chorales. Check the offsets in the loader, or whether",
            "the analyzer splits runs at every verticality, before reporting rhythm.",
        ]
    lines += ["", "## Key mode of labeled harmonies", ""]
    for mode, n in modes.most_common():
        lines.append(f"- {mode}: {n}")
    OUT.write_text("\n".join(lines) + "\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
