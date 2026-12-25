"""Private models behind :mod:`musicai.analysis`.

``keyfinding`` chooses local keys, ``chordfinding`` reads one chord per beat, and
``chordweights`` holds the fitted weights of the chord model. Nothing here is public: use
:func:`musicai.analysis.analyze` and :func:`musicai.analysis.local_keys`.
"""
