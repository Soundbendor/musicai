# Fux, Gradus ad Parnassum (1725): rule extraction from the Latin, for a species grader

Source: `sources/fux_latin_1725.djvu.txt` (archive.org OCR, 28,711 lines). Every entry gives the line number in that
file, so `sed -n 'Np' <file>` shows the line. Ranges like 3368-3373 are inclusive.

OCR caveat: long s is read as f, ligatures and accidentals are garbled, page headers sit inside sentences, and most
music examples are noise. Latin quotes are a few words each. Tags:
- **clear**: the sentence is readable and agrees with the text around it.
- **unclear OCR**: a word or sentence is garbled, or the meaning depends on a figure that is not in the text.

Scope actually read: the end of Liber I (2960-3080: consonance list and the four cardinal rules), the Liber II
dialogue for Lectiones I-V (3109-6800, read in full, prose only). The tricinium and later books (6800-28711) were
keyword-scanned, not read line by line. The Mizler German text was not read, so no Mizler claim is verified here.

---

## 1. General rules (all species)

### Classification
- Consonances are unison, third, fifth, sixth, octave, and their compounds (2986-2988). clear
- Perfect consonances: unison, fifth, octave. Imperfect: third, sixth (2990-2991). clear
- Dissonances: second, fourth, false fifth, tritone, seventh, with their compounds (2992-2993). clear
- The tritone (augmented fourth, three whole tones) and the false fifth are dissonant (2546-2549, 3592-3595). clear
- Consonance is what sounds smooth; dissonance is what sounds harsh (2971-2975). clear

### Motion
- Similar (recto) motion: parts move the same way, by step or by leap (3007-3009). clear
- Contrary motion: one part rises as the other falls (3026-3027). clear
- Oblique motion: one part moves, the other stays put (3054-3055). clear
- Cardinal rule 1, perfect to perfect: contrary or oblique only (3068-3070). clear
- Cardinal rule 2, perfect to imperfect: any of the three motions (3071-3073). clear
- Cardinal rule 3, imperfect to perfect: contrary or oblique only (3074-3076). clear
- Cardinal rule 4, imperfect to imperfect: any of the three motions (3077-3078). clear
- Oblique motion is allowed in all four progressions (3079-3080). clear
- The three motions and the four rules are "the law and the prophets" (3081-3082). clear
- Use contrary or oblique motion where possible; similar motion needs more care because the error risk is higher
  (3251-3256). clear
- Imperfect to perfect by similar motion is forbidden because two fifths would follow in a row, one exposed and one
  hidden (3527-3530). clear
- Hidden fifths can come from diminishing a leap: an octave or fifth leap, filled in, can expose two fifths (3558-3570). clear

### Leaps
- A major sixth leap is forbidden (3954-3956; restated 7555-7556). clear
- A tritone leap, such as fa to mi (augmented fourth), is forbidden; Fux calls it bad-sounding ("male sonantem ...
  nefas est") (3741-3754, 3765). clear
- A minor sixth leap is permitted ("qui licitus est") (4581-4582). clear
- A seventh leap is raised as a question. Fux decides by the principle that the line should be easy to sing (7555-7557). unclear OCR
- A leap into an octave from a more remote consonance is not tolerated in composition of several voices (4007-4010).
  Two-voice use is implied to be allowed. unclear OCR
- A leap to or from a unison is bad (4128-4133). The exception is a cantus firmus leap that cannot be changed, and it is
  tolerated there (4143-4144). clear
- A third leap into a unison is discussed as an error (3980-3983). unclear OCR
- No explicit "leap then step back the other way" rule was found in the Latin species chapters (keyword scan of
  2900-9000). See the conflicts section.

### Unison and octave
- Unison is used only at the beginning and end in this species (phrase "in hac specie contrapuncti excepta ... principio
  & fine", 3992-4005). unclear OCR
- Unisons are heard as "absorbed" because they are equal in proportion, so they are used sparingly (3992-3994). clear
- The octave battuta (lower part rises a step, upper part falls a step, on the downbeat) is called prohibited (3960-3961),
  but Fux says he could not find the reason for the prohibition (3962-3963). He then leaves it to the student's free
  choice, saying it sometimes matters (4005-4008). unclear OCR
- Octave by contrary motion is approved in the examples (3967-3979). clear

### Parallels and hidden perfect consonances
- Two perfect consonances of the same kind in a row are forbidden. Regula 1 (perfect to perfect) covers the case
  (3068-3070, 3527-3530). clear
- Two octaves in a row can be "saved" if the first note is taken as passing (4452-4457; 4489-4492). unclear OCR
- A third leap does not save two fifths or two octaves in the two-voice species. The middle note in arsis is treated as
  absent (4348-4354). clear
- In three voices a minim leap of a third can sometimes save two fifths, and Fux makes this a relaxation of the
  two-voice rule (8843-8845, 8878-8879). Out of scope for two voices. clear

### Cadence, penultimate, and final
- The first and last notes are perfect consonances, because only a perfect consonance can give a sense of beginning and
  rest (3276-3277, 3292-3296). clear
- The first note is a fifth or octave, and the counterpoint should begin and end on the cantus firmus's tone
  (3366-3367, 3484-3500). unclear OCR
- Penultimate note, species 1, cantus firmus below: major sixth above the cantus firmus (3297-3298, 3386-3387). clear
- Penultimate note, species 1, cantus firmus above: minor third above the cantus firmus (3298-3299, 3519-3520). clear
- The final note is a perfect consonance (3401). clear
- A raised leading tone (diesis) before the final can make the approach sound authentic (4146-4158). unclear OCR
- Accidentals (flats or sharps) are used to avoid "mi contra fa" tritones. They are accidental, not a new genus
  (5572-5584). clear

### Cantus firmus and range
- The cantus firmus is given. The student writes above or below it (3237-3240, 3408-3412). clear
- The cantus firmus cannot be changed, so its leaps are sometimes tolerated where the student's line could not avoid
  them (4143-4145). clear
- The counterpoint must be on the same tone (mode) as the cantus firmus (3482-3485, 3498-3500). unclear OCR
- No climax rule and no range limit (for example, a tenth) were found in the species chapters (see conflicts).

---

## 2. Species 1 (note against note), Lectio I, 3218-4222

- Two or more voices with equal note values, all consonant (3231-3233). clear
- Semibreve notation is used for convenience; note values are otherwise irrelevant (3233-3236). clear
- Each note must be a consonance, and the motion must follow the cardinal rules (3249-3251). clear
- Perfect and imperfect consonances are equally usable in the middle, but imperfect ones are more numerous, because
  imperfect ones are more harmonic (3272-3277, 3287-3288). clear
- The first and last notes are perfect consonances (3276-3277, 3292-3296). clear
- Penultimate note: see section 1 (3297-3299, 3386-3387). clear
- Parallel fifths and octaves are forbidden in the two-voice case, through the cardinal rules (3527-3530). clear
- Leap of a major sixth forbidden (3954-3956). clear
- Tritone leap forbidden (3741-3754). clear
- Octave battuta: see section 1 (3960-3961, 4005-4008). unclear OCR
- Unison only at the beginning and end (3992-4005). unclear OCR
- Fux's worked example uses the cardinal rules in the order given; the student checks each interval against the
  rules (3403-3407). clear

## 3. Species 2 (two notes against one), Lectio II, 4222-5083

- Two or more minims against one semibreve (4237-4239). clear
- The thesis (downbeat, first) note is always consonant (4238-4239). clear
- The arsis (upbeat, second) note may be dissonant only when it moves by step from the preceding note into the following
  one (4240-4241). clear
- If the arsis note moves by leap, it must be consonant (4241-4242). clear
- Dissonance occurs only by diminution: the arsis note fills a third that the two notes span (4243-4245). clear
- The diminished note's own consonance or dissonance is not the test; filling the gap is (4273-4275). clear
- Motion rules as in species 1 (4277-4281). clear
- Penultimate bar, cantus firmus below: the first note is a fifth, the second a major sixth (4281-4284). clear
- Penultimate bar, cantus firmus above: the first note is a fifth, the second a minor third (4289-4293). clear
- For a cantus firmus below, the penultimate fifth may be replaced by a sixth when a mi-fa relation makes the fifth
  impossible (4749-4760). unclear OCR
- The first note may be a half rest (pausa) in the other voice (4567-4568). clear
- Species 2 with the cantus firmus above and below: parallel fifths or octaves are not saved by the middle note (4348-4354). clear

## 4. Species 3 (four notes against one), Lectio III, 5083-5599

- Four semiminims against one semibreve (5085-5087). clear
- In a run of five notes that all move by step, the first is consonant, the second may be dissonant, the third must be
  consonant, and the fourth may be dissonant if the fifth is consonant (5089-5100). clear
- Exception: if the second and fourth notes are consonant, the third may be dissonant (5104-5106). clear
- A dissonant third note is a diminution of a third leap (5136-5137, 5163-5167). clear
- Cambiata: the second note is dissonant and is left by a leap of a third to a consonance (5169-5177, 5199). clear
- The second note may be a seventh; Fux accepts this on the authority of respected composers, "for the sake of the
  cantus" (5245-5248). clear
- In triple groups of three notes: the middle note may be dissonant only if all three move by step; if one leaps, all
  three must be consonant (5074-5077). clear
- Penultimate bar, cantus firmus below or above: a fixed pattern is given (5250-5253, 5279-5280). Notation only. unclear OCR
- The student is to attend to the next bar as well as the current one (5299-5301). clear

## 5. Species 4 (syncopation, suspensions), Lectio IV, 5599-6424

- Two minims tied over one semibreve, the first on the arsis and the second on the thesis (5601-5603). clear
- Two kinds: consonant ligature and dissonant ligature (5604-5605). clear
- Consonant ligature: both notes are consonant (5607-5608). clear
- Dissonant ligature: the first (arsis) note is consonant, always; the second (thesis) note is dissonant (5646-5648). clear
- A dissonance here is substantial (in the thesis), not a diminution, so it must be resolved (5683-5688). clear
- A tied note is a delayed (retarded) note, and the dissonance is resolved by stepping down to the next consonance
  (5695-5700, 6096-6097). clear
- Resolution with cantus firmus below: second to unison, fourth to third, seventh to sixth, ninth to octave (5775-5780). clear
- Resolution with cantus firmus above: second to third, fourth to fifth, ninth to tenth (5911-5919). clear
- A tied unison to second, and a tied octave to ninth, are forbidden (5781-5783). clear
- Seventh with the cantus firmus above is omitted in practice; authors have not used it resolved to the octave (5961-5969). clear
- A seventh resolved to unison in inverted position is found in authors (6024-6033). unclear OCR
- Penultimate bar, cantus firmus below: the seventh resolves to the sixth (6098-6100). clear
- Penultimate bar, cantus firmus above: second to minor third, then to unison (6100-6109). clear
- Give a ligature in every bar where possible; if not, use minims until a ligature becomes possible (6111-6116). clear
- All dissonances resolve by descending to the nearest consonance (6096-6097). clear
- Whether an ascending suspension is allowed is deferred ("quandam tamen differentiam") (6052-6055, 6091-6095). unclear OCR
- Other ligature forms, with the same substance, are allowed as variations (6337-6340). unclear OCR

## 6. Species 5 (florid), Lectio V, 6428-6800

- The florid species is a combination of the earlier four, adding grace and variety. Nothing new is added, except
  attention to melodic beauty (6430-6446). clear
- Fusae may be mixed into the second and fourth quarter of the bar, never in the first or third (6405-6407). clear
- Oblique motion or syncopation is preferred to needless figuration (6640-6649). unclear OCR
- Two semiminims at the start of the bar with no following ligature are awkward; use a ligature or add two more
  semiminims (6790-6800). unclear OCR

---

## 7. Dissonance and dissonance treatment (species 2-5)

**Species 2: passing and diminution.**
- Dissonance is an arsis note moving stepwise from the preceding note to the next one (4240-4241).
- Its only form is the diminution of a third: the arsis note fills the gap between the two notes (4243-4245).
- The thesis note is always consonant (4238-4239).

**Species 3: passing groups, third-note diminution, cambiata, seventh.**
- A dissonant second or fourth in a stepwise run of five (5089-5100); a dissonant third as diminution (5136-5137, 5163-5167).
- Cambiata: the second note is dissonant and is left by a third leap to a consonance (5169-5177).
- Seventh as the second note is accepted by authority (5245-5248).
- Three-note groups in triple time: middle note dissonant only when all three move by step (5074-5077).
- Neighbor notes are not named in the Latin; they are covered by the stepwise rule above. Latin word for neighbor not found.

**Species 4: suspensions and resolution.**
- Dissonant ligature: consonant arsis, dissonant thesis (5646-5648).
- Dissonance is substantial and must be resolved downward by step (5683-5700).
- Resolution table: cantus firmus below 2-1, 4-3, 7-6, 9-8; cantus firmus above 2-3, 4-5, 9-10 (5775-5780, 5911-5919).
- Forbidden: unison-to-second and octave-to-ninth by ligature (5781-5783).
- Seventh above the cantus firmus is omitted (5961-5969).
- Penultimate bar patterns (6098-6109).

**Species 5: florid.**
- Fusae placement: second and fourth quarter of the bar only (6405-6407).
- Variations of ligature keep the same substance (6337-6340). unclear OCR.

---

## 8. Conflicts with the existing draft

Compared against `experiments/teaching/SPECIES-RULES.md` (draft as of 2026-12-07, 85 lines).

1. **Parallel thirds and sixths are forbidden (draft, Mizler section). Wrong.** Cardinal rule 4 allows any motion
   from imperfect to imperfect (3077-3078), and Fux uses parallel thirds as an example "by rule" (3368-3373).
   Delete the Mizler bullet on thirds and sixths, or mark it as a German-only claim that conflicts with the Latin.
2. **"Leaps of more than a fifth are wrong" (draft, common section). Too broad, and wrong for the minor sixth.** The Latin
   forbids the major sixth and the tritone (3954-3956, 3741-3754) and permits the minor sixth (4581-4582). A seventh
   leap is an open question (7555-7557). Replace with the list in section 1.
3. **Leap recovery: "after a leap, the next motion is by step in the opposite direction" (draft). Not supported.** No
   such rule was found in the Latin species chapters (keyword scan 2900-9000). Mark as not from Fux, or find the source.
4. **One climax, approached and left by step (draft). Not supported.** No climax rule in the Latin.
5. **Range: "a tenth at most" (draft). Not supported.** No range limit in the Latin species chapters.
6. **Octave battuta "not forbidden; of little consequence" (draft, Mizler). Partly wrong.** The Latin calls it
   prohibited on the downbeat (3960-3961), says Fux cannot find the reason (3962-3963), and gives free choice,
   "sometimes it matters" (4005-4008). "Of little consequence" is not in the Latin.
7. **Mizler exceptions to hidden fifths (upper falls a step while lower falls a fifth; upper rises a half step while lower
   rises a fourth) (draft). Not found in the Latin.** Fux's only stated treatment is the diminution argument (3527-3570).
   Either the exceptions come from Mizler's German (not checked) or they should be removed until checked.
8. **Hidden fifths and octaves forbidden "in the outer voices" (draft). Not the Latin's wording.** The Latin states the
   rule for the imperfect-to-perfect similar motion generally (3527-3530). For several voices, Fux says the rules are
   observed "where possible" and rigorously only against the bass (7381-7385). Rephrase to match.
9. **"Parallel fifths and octaves ... follows from experience" (draft, Mizler). Incomplete.** The Latin gives a
   reason: the hidden perfect consonance from a diminished leap (3527-3530, 3558-3570). Cite these lines.
10. **Fourth "to check" (draft, species 1). Answered by the Latin.** The fourth is a dissonance (2992). Mark it so.
11. **Unison: "only at the beginning and end; never by a leap from a third" (draft, Mizler). Partly supported.** Beginning
    and end (3992-4005) and leaps to or from unisons as bad (4128-4133) are in the Latin; the third-to-unison point is
    less clear (3980-3983). Keep "unclear OCR".
12. **Motion rules (draft, Liber I). Supported.** Lines 3068-3078 match the draft's four regulae.
13. **Species 1 consonance (draft). Supported.** 3231-3233 and 3272-3277.
14. **Species 1 and 2 penultimate (draft). Supported.** 3297-3299 (species 1), 4281-4293 (species 2).
15. **Species 2 dissonance (draft). Supported.** 4237-4245. The draft's "if the line leaps" is a slight paraphrase of
    "per saltum labatur" (4241-4242). Fine to keep.
16. **Species 3 (draft). Supported.** 5089-5106. Missing: cambiata (5169-5177), the seventh as second note (5245-5248),
    and the three-note triple-time rule (5074-5077). Add them.
17. **Species 4 (draft). Supported but incomplete.** Missing: resolution table for both cantus positions
    (5775-5780, 5911-5919), the ban on unison-to-second and octave-to-ninth ligatures (5781-5783), and the seventh-omitted
    rule above the cantus firmus (5961-5969).
18. **Species 5 (draft, "no new rules"). Mostly right.** Missing: fusae placement (6405-6407) and the advice on
    two-semiminim openings (6790-6800).
19. **Quote of the first-species principle (draft, line 16). Wording differs.** The Latin reads "principium, & finis
    Consonantia perfecta constare debet" (3276), singular. The draft has the plural. Check before quoting.

---

## 9. Out of scope for a two-voice species grader (rules stated, not used here)

- Tricinium, 6794 to about 9570: triad preferred (6851-6852); rules rigorous only against the bass (7381-7385); sixths
  in arsis more tolerable (7412-7415); a final third may replace a fifth in similar tonalities (7860-7878).
- Lectio IV on ligature in three voices, from about 9973. Quadricinium, from 11527. Minim and semiminim exercises in
  four voices, from 12804 and 13086.
- Imitation (15030), fugue in two, three and four parts (15204, 15512, 16171, 17586), double counterpoint at the octave,
  tenth and twelfth (18229, 19136, 20097), ornament and anticipation (22094), modes (22311), taste (24191), and styles
  (24345, 24390). Only headings were scanned.

## 10. Not read or unsure

- The Liber I intervals chapters (1-2960) were not read line by line. Only the consonance list and the four cardinal
  rules were checked.
- The Mizler German text was not read. Draft items marked Mizler are unverified.
- Leap recovery, climax, and range are absent from the species chapters. If the grader needs them, Fux's other books
  or Mann's English translation must be checked, and the Latin scan should be repeated over 2900-9000 with other terms.
- All "unclear OCR" tags need a second reader before a student sees a grade.
