# Judge validation: Bach against corrupted Bach (20 test chorales)

Mean bits (lower is more Bach-like). *Wins*: chorales where Bach scores better than every corruption; a judge passes with wins on at least 90% of the chorales and `random` rated worst. J-net counts note onsets of the alto, tenor and bass.

| Judge | Bach | bass-octave | chord-tone | alto-step | random | Wins | Passes |
|---|---|---|---|---|---|---|---|
| J-net seed0 | 1.706 | 2.587 | 7.375 | 3.812 | 10.585 | 20/20 | yes |
| J-net seed1 | 1.722 | 2.646 | 7.519 | 4.029 | 10.752 | 20/20 | yes |
| J-net seed2 | 1.661 | 2.586 | 7.410 | 3.873 | 10.738 | 20/20 | yes |
| J-ngram (B) | 3.400 | 4.589 | 7.587 | 5.171 | 9.480 | 20/20 | yes |
| fitness model (A) | 3.443 | 4.611 | 7.516 | 5.199 | 9.364 | 20/20 | yes |
