# Judge validation: Bach against corrupted Bach (20 test chorales)

Mean bits (lower is more Bach-like). *Wins*: chorales where Bach scores better than every corruption; a judge passes with wins on at least 90% of the chorales and `random` rated worst. J-net counts note onsets of the alto, tenor and bass.

| Judge | Bach | bass-octave | chord-tone | alto-step | random | Wins | Passes |
|---|---|---|---|---|---|---|---|
| J-net seed0 | 1.706 | 2.587 | 7.375 | 3.812 | 10.585 | 20/20 | yes |
| J-net seed1 | 1.722 | 2.646 | 7.519 | 4.029 | 10.752 | 20/20 | yes |
| J-net seed2 | 1.661 | 2.586 | 7.410 | 3.873 | 10.738 | 20/20 | yes |
| J-ngram (B) | 3.406 | 4.594 | 7.607 | 5.196 | 9.508 | 20/20 | yes |
| fitness model (A) | 3.448 | 4.617 | 7.526 | 5.210 | 9.392 | 20/20 | yes |
