import collections
import csv
import json
import os
import pathlib
import re
import sys

# A local clone of the DCML Distant Listening Corpus: set MUSICAI_DCML_DIR to its root.
ROOT = pathlib.Path(os.environ.get("MUSICAI_DCML_DIR", "DCML-DistantListeningCorpus"))
OUT = pathlib.Path(sys.argv[1])
GRACE_TAGS = [
    "acciaccatura",
    "appoggiatura",
    "grace4",
    "grace8",
    "grace16",
    "grace32",
    "grace64",
    "grace8after",
    "grace16after",
    "grace32after",
    "grace4after",
]
ORN = {
    "tremolo": re.compile(r"<Tremolo>"),
    "trill": re.compile(r'<Spanner type="Trill"'),
    "mordent": re.compile(r"[Mm]ordent"),
    "turn": re.compile(r"<Articulation>[^<]*turn|Turn"),
    "tie": re.compile(r"<Tie>"),
}
gr = collections.Counter()  # (corpus, gracenote value) from notes tables
per_corpus = collections.defaultdict(collections.Counter)
for f in ROOT.glob("*/notes/*.notes.tsv"):
    c = f.relative_to(ROOT).parts[0]
    with f.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            g = row.get("gracenote") or ""
            per_corpus[c]["notes"] += 1
            if g:
                per_corpus[c]["gracenote:" + g] += 1
            if row.get("tied") not in (None, "", "0"):
                per_corpus[c]["tied"] += 1
for f in ROOT.glob("*/MS3/*.mscx"):
    c = f.relative_to(ROOT).parts[0]
    txt = f.read_text(encoding="utf-8", errors="replace")
    per_corpus[c]["files_mscx"] += 1
    for t in GRACE_TAGS:
        n = len(re.findall(rf"<{t}/>", txt))
        if n:
            per_corpus[c]["mscx_" + t] += n
    for k, rx in ORN.items():
        n = len(rx.findall(txt))
        if n:
            per_corpus[c]["mscx_" + k] += n
OUT.write_text(json.dumps({k: dict(v) for k, v in sorted(per_corpus.items())}, indent=1))
print("corpora", len(per_corpus))
