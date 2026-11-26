# MusicAI decisions log

Newest last. Each entry: date, decision, reason. [PROPOSAL.md](PROPOSAL.md) is updated to match.

| # | Date | Decision | Reason |
|---|---|---|---|
| 1 | 2026-11-25 | **Start from scratch.** Nothing is reused from the 2021–24 `Soundbendor/musicai` code (the notation model, MusicXML parser or viewer). The old repo is kept read-only in `reference/musicai-2023/` only to learn from its mistakes. | New vision, and clean authorship and licensing. |
| 2 | 2026-11-25 | **Niche: genetic algorithms and genetic programming** over a theory-level representation. Tokens, HMMs and embeddings are fitness and export backends, not the core. | No reusable music-aware EC toolkit exists, and it fits the lab (EvoMUSART). |
| 3 | 2026-11-25 | **Audience:** lab projects first, then public release, with numpy/pandas-grade docs. | Requested by PI. |
| 4 | 2026-11-25 | **Notation-level, not MIDI-level:** spelled pitches, chord spellings, meter. | Some tasks (chorales) need them. |
| 5 | 2026-11-25 | **Representation close to theory and scores**, with dunder-method arithmetic and rich Enums. Compact numpy forms are exports only. | PI's design. It sets MusicAI apart from music21 and suits evolution. |
| 6 | 2026-11-25 | **Point/vector (affine) typing** in time and pitch: Offset/Duration, Pitch/Interval, PitchClass/PCInterval, ScaleDegree/Steps. | Separates meaningful from meaningless arithmetic in a principled way. |
| 7 | 2026-11-25 | **`Pitch + int` is a `TypeError`.** Use `transpose(interval)`, `transpose(semitones, spelling=...)` or `transpose_diatonic(steps, key)`. | Removes the ambiguity between semitones and steps. Spelling stays explicit. |
| 8 | 2026-11-25 | **No enharmonic equality:** `Cs4 != Db4`. Use `is_enharmonic()` / `.midi` for sound. Ordering is (midi, diatonic number), consistent with `==`. | Spelling is the identity of a notated pitch. |
| 9 | 2026-11-25 | **`Voice * k` scales durations** (augmentation or diminution). Repetition is `.repeat(n)`. `+` concatenates and `\|` stacks in parallel. | Consistent with `Duration * k`. List-style repetition makes `v * 1.5` meaningless. |
| 10 | 2026-11-25 | **Fully immutable, hashable objects** (values and containers), with builders for construction. | Free GA copying with structural sharing, safe fitness caching, deduplication. |
| 11 | 2026-11-25 | **Name stays MusicAI** (`musicai` is free on PyPI, checked 2026-11-25). | The old version was never released. |
| 12 | 2026-11-25 | **Demo: Bach chorale four-part harmonization.** | Builds on donnelly2011evolving. The corpus is in music21. |
| 13 | 2026-11-25 | ~~Superseded by 18.~~ **Who builds it:** M0–M1 (repo, docs skeleton, the `theory` algebra) are built here first. M2–M4 (score, I/O, evo, fitness) then go to student projects or a thesis, against the fixed M1 spec and tests. | The core algebra needs one consistent design hand, and later layers split well into student-sized pieces. |
| 14 | 2026-11-25 | ~~Superseded by 19.~~ **No microtonal accidentals in v1** (triple flat … triple sharp, 12-TET). `Accidental.alter` and a pitch's chromatic value are exact `Fraction`s from the start, so microtones can be added later without an API break. | Keeps v1 small without ruling out non-Western or microtonal work. |
| 15 | 2026-11-25 | **Repository:** the old repo is renamed `Soundbendor/musicai-2023` and archived (private). The rewrite lives at `Soundbendor/musicai` (private until release), with this folder as its root and `reference/` git-ignored. | Frees the name, and keeps the old history available read-only. |
| 16 | 2026-11-25 | **License: BSD 3-Clause**, "The MusicAI Developers". | Same as numpy, pandas and scipy, the norm in scientific Python. |
| 17 | 2026-11-25 | **Duration units: whole notes** (`QUARTER == Duration(1, 4)`). music21 quarter lengths are converted in the `io` adapters. | Values match note names (quarter = 1/4, eighth = 1/8), so the arithmetic reads like theory. |
| 18 | 2026-11-25 | **Built here, with no strict timeline.** Not attached to a student project, and all milestones M0–M5 are done in this workspace. | PI decision. |
| 19 | 2026-11-25 | **Microtonal accidentals are in v1.** Quarter-tone members first (half and sesqui sharp and flat), with exact `Fraction` alters, and room for further Enum groups (72-EDO arrows, maqam, makam). Details in PROPOSAL 3.2 (neutral quality, `.semitones` as a `Fraction`, `.midi` plus `.cents_deviation`, `Tuning`) are proposals still to be confirmed. | PI decision. Keeps the library usable for non-Western and contemporary music. |
| 20 | 2026-11-25 | **Pitch and interval chromatic values are exact `Fraction`s** of a semitone (`.semitones`). | Microtones stay exact, with one numeric type. |
| 21 | 2026-11-25 | **`Quality` gains neutral** (n2, n3, n6, n7), plus quarter-tone augmented and diminished variants. | Microtonal intervals stay spelled. |
| 22 | 2026-11-25 | **`.midi` is an `int` (nearest key), with `.cents_deviation` beside it**. The exact value is `.semitones`. | One stable type for MIDI and pitch-bend export. |
| 23 | 2026-11-25 | **`PitchClass`/`PCSet` are 12-TET only.** Microtonal pitches raise unless mapped explicitly. | Z12 set theory stays clean. |
| 24 | 2026-11-25 | **Several tunings behind one `Tuning` protocol, 12-TET at A4 = 440 by default.** Built in: n-EDO, regular temperaments (Pythagorean, meantones), well temperaments (Werckmeister III, Kirnberger III, Vallotti, Young), key-relative just intonation and Scala `.scl`/`.kbm`. | Spelling is kept, so tunings that tell enharmonics apart work properly. That matters for Bach, and MIDI-level tools can't do it. |
| 25 | 2026-11-25 | **Python ≥ 3.13**, tested on 3.13–3.15. | Follows SPEC 0 (scientific Python's support window, used by numpy and pandas). Easy to lower later. |
| 26 | 2026-11-25 | **Docs are built in CI (Sphinx, warnings as errors) and kept as an artifact, not published** until release. | The repo is private. Publishing waits for M5. |
| 27 | 2026-11-25 | **Tooling:** hatchling build, ruff (lint and format, numpy docstring convention), mypy strict, pytest with doctests of `src/` and `docs/*.md`, Hypothesis (`dev`/`ci` profiles), GitHub Actions (lint, 3.13–3.15 test matrix, docs). Local env: conda `musicai` (Python 3.13). | The numpy/pandas engineering standard from day one. |
