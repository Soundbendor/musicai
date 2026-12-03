# Judge validation: Bach against corrupted Bach (ten test chorales)

Mean bits (lower is more Bach-like). *Wins*: chorales where Bach scores better than every corruption. J-net counts note onsets of the alto, tenor and bass.

| Judge | Bach | bass-octave | chord-tone | alto-step | random | Wins | Passes |
|---|---|---|---|---|---|---|---|
| J-net seed0 | 1.768 | 2.485 | 7.137 | 3.886 | 10.291 | 10/10 | yes |
| J-net seed1 | 1.736 | 2.494 | 7.309 | 3.971 | 10.520 | 10/10 | yes |
| J-net seed2 | 1.716 | 2.528 | 7.257 | 3.953 | 10.398 | 10/10 | yes |
| J-ngram (B) | 3.436 | 4.528 | 7.694 | 5.164 | 9.364 | 10/10 | yes |
| fitness model (A) | 3.506 | 4.552 | 7.749 | 5.175 | 9.386 | 10/10 | yes |
