# Species counterpoint rules (draft, from Fux)

Source: Johann Joseph Fux, *Gradus ad Parnassum* (1725). Public-domain texts, OCR from archive.org (noisy,
long s misread): Latin `sources/fux_latin_1725.djvu.txt` (first species about line 3218; UNC scan) and German
Mizler 1742 `sources/fux_mizler_1742.djvu.txt`. Mann's English (Norton) is not used yet.
Also in `sources/` (public domain, HathiTrust, copied from intake): York, *Counterpoint Simplified* (Boston, 1907; English,
five species, clean text: `york_counterpoint_simplified_1907.txt`) and Bellermann, *Der Contrapunct* (Berlin, 1862; German).

Status: rules marked **[Latin]** were checked against the Latin text; the rest are still from general knowledge and
must be checked before a student sees a grade. Chapter references are left blank.

Patrick's decision (2026-12-07): use Fux, not the old Java grader's rules.

## Common to all species
- The cantus firmus is given; the student writes the counterpoint above or below it.
- Range: **unsupported** (no range limit found in the Latin species chapters). Remove or source.
- Begin and end on a perfect consonance (unison, fifth, octave); the final is approached by contrary or oblique motion
  where possible. **[Latin]** (first species: "principium, & finis Confonantiis perfectis conftare debent")
- No parallel perfect consonances (fifths, octaves, unisons) between successive perfect intervals.
- No similar motion into a perfect consonance (a hidden fifth or octave) in the outer voices. Mizler gives only two
  permitted cases (see below), not the general "one voice moves by step" exception in the earlier draft.
- Melodic: stepwise motion preferred. **[Latin]** major sixth and tritone leaps forbidden; minor sixth allowed (see
  RULES-FROM-LATIN.md). Leap recovery: **unsupported** in the Latin species chapters.
- Climax: **unsupported** (no climax rule found in the Latin). Remove or source.
- Cadence **[Latin]**: the penultimate note is a major sixth above the cantus firmus when the cantus firmus is the lower
  part, and a minor third when it is the upper part.

## Status
Checked against the Latin: see `RULES-FROM-LATIN.md` (section 8 lists every correction). Parts of the Latin (intervals chapters, later books) were not read; see that file, section 10.

## Species 1 (note against note)
- Consonances only **[Latin]** ("meris Confonantiis constans"). Fux treats perfect and imperfect consonances as equally usable
  in the middle, with more imperfect ones than perfect ones. Fourth: to check.
- Unisons only at the beginning and end (to check).

## Motion rules (Latin, Liber I, the four cardinal rules)
Fux's "earlier book," the end of Liber I (Latin file, about line 3079). Perfect consonances: unison, fifth, octave.
Imperfect: third, sixth. Oblique motion is allowed in all four cases.
- **[Latin] Regula 1:** perfect to perfect: contrary or oblique motion only.
- **[Latin] Regula 2:** perfect to imperfect: any of the three motions (contrary, oblique, similar).
- **[Latin] Regula 3:** imperfect to perfect: contrary or oblique motion only.
- **[Latin] Regula 4:** imperfect to imperfect: any of the three motions.

Fux says these four rules are "the law and the prophets" of the practice, so they are the core rules for all species.

## Motion and melody, from the German (Mizler 1742), first species section
Mizler's German edition is a translation with the same content. Marked **[Mizler]**.
- **[Latin]** (corrected) major sixth leap forbidden (3954-3956).
- **[Latin, unclear OCR]** unison at beginning and end (3992-4005); the leap-from-third point is less clear (3980-3983).
- **[Latin]** (corrected) the octave "Battuta" is called prohibited on the downbeat (3960-3961), with free choice later
  (4005-4008). "Of little consequence" is not in the Latin.
- **WRONG (corrected):** parallel thirds and sixths are allowed: regula 4 allows any motion between imperfect consonances (3077-3078); Fux gives parallel thirds as an example (3368-3373).
- **[Mizler, not in Latin]** Hidden (direct) fifths and octaves are forbidden in the outer voices. Exceptions (**not found in the Latin**; source from Mizler or remove):
  the upper voice falls a whole step while the lower falls a fifth, or the upper rises a half step while the lower rises a
  fourth. In the
  middle voices hidden fifths and octaves are unavoidable and allowed.
- **[Latin]** Parallel fifths and octaves are forbidden, with the reason given at 3527-3570.

## Species 2 (two notes against one)
- **[Latin]** Downbeat (thesis) note always consonant. Upbeat (arsis) note may be dissonant only if it moves by step
  (passing) to the next note; if the line leaps, it must be consonant.
- **[Latin]** A dissonance occurs only as a diminution: filling a third that the two notes span by leap.
- **[Latin]** Penultimate bar: with the cantus firmus below, the first note is a fifth and the second a major sixth; with
  it above, a fifth then a minor third.
- Motion rules as in species 1 (the Latin says so).

## Species 3 (four notes against one)
- **[Latin]** When five notes in a row move stepwise, the 1st is consonant, the 2nd may be dissonant, the 3rd is
  consonant, the 4th may be dissonant if the 5th is consonant.
- **[Latin]** Exception: if the 2nd and 4th notes are consonant, the 3rd may be dissonant (the "diminution of a third
  leap" paradigm).

## Species 4 (syncopation, suspensions)
- **[Latin]** Two half notes tied against one whole note; the first on the upbeat, the second on the downbeat.
- **[Latin]** Consonant suspension (ligatura consonantiae): both notes consonant.
- **[Latin]** Dissonant suspension (ligatura dissonantiae): the upbeat note consonant, the downbeat note dissonant.
  **[Latin]** It resolves by stepping down into the following consonance ("in proximam consonantiam gradatim
  descendendo").

## Species 5 (florid)
- **[Latin]** A combination of the four earlier species, with attention to the melody's grace and varied figures. The
  Latin adds no new rules beyond the earlier species' rules.

## Open
- Which chapter and page each rule comes from in Mann's text.
- Still unread: the full leap and approach rules in the Latin (the German covers part of them), and the Latin passage on hidden fifths.
- The Latin earlier book (Liber I) is read at the four cardinal rules only; the rest of Liber I (on intervals and voice leading) is not read yet.
- Whether to implement the "cadence formula" exactly as Fux states it.
- Gradescope test cases: one exercise per species with a known correct answer and a known mistake.
