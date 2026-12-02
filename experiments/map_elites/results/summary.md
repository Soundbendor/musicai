# MAP-Elites: harmonic rhythm x motion

8 x 8 grid, 30,000 evaluations per run, fitness = chorale rules (ratio). *Clean cells* hold a harmonization with no chorale-rule violations.

| Chorale | Genome | Cells filled | Clean cells | QD score | Seconds |
|---|---|---|---|---|---|
| bwv269 | fixed | 18 / 64 | 6 | 17.98 | 1163 |
| bwv269 | progression | 21 / 64 | 12 | 20.93 | 992 |
| bwv281 | fixed | 18 / 64 | 14 | 17.98 | 605 |
| bwv281 | progression | 26 / 64 | 18 | 25.97 | 430 |
| bwv347 | fixed | 11 / 64 | 0 | 10.97 | 1354 |
| bwv347 | progression | 16 / 64 | 7 | 15.99 | 1183 |

## Where the archives sit

Cells are (harmonic rhythm bin, motion bin): harmonic rhythm is chord changes per melody
note (0 to 1, eight bins), motion is the lower voices' mean melodic motion (0 to 6
semitones, eight bins of 0.75). Bach's cell comes from the same descriptors on his
harmonization.

| Chorale | Bach (HR, motion) | Fixed-rhythm motion range | Progression motion range |
|---|---|---|---|
| bwv269 | 0.82, 2.01 → cell (6, 2) | 3.44 to 5.27 | 0.64 to 2.69 |
| bwv281 | 0.83, 2.25 → cell (6, 2) | 3.50 to 5.29 | 0.53 to 3.12 |
| bwv347 | 0.82, 2.46 → cell (6, 3) | 4.38 to 5.28 | 0.72 to 2.63 |

## Reading

The two genomes explore disjoint halves of the map. The note-by-note genome never finds
lower voices that move less than 3.4 semitones per note on average: its mutations pick
pitches independently, so smooth lines are rare and the rules alone do not reward them
enough for MAP-Elites to hold on to them. Bach's voices move 2.0 to 2.5 semitones, a region
it never reaches. Choosing chords first and voicing them by nearest motion puts the
progression genome in the band from 0.5 to 3.1, which includes Bach's cell for every
chorale (with a clean elite there for bwv281). It also fills more cells (16 to 26 of 64
against 11 to 18) and more clean cells (7 to 18 against 0 to 14), and on bwv347, where the
fixed genome found no clean harmonization at all, it finds seven.

Harmonic rhythm spreads widely for both (bins 0 to 7), so MAP-Elites does supply what the
single-objective runs lacked: harmonizations that change chord on most notes, as Bach's
do (0.82), next to slow, tonic-heavy ones. The picks in `gallery.json` (slow-harmony,
fast-harmony, still, active) are rendered in `results/scores`.
