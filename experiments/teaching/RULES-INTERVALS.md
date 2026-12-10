# Fux, Gradus ad Parnassum (1725): interval extraction, lines 1-2960

Source: `/nfs/guille/eecs_research/soundbendor/donnellp/claude/research/symbolic/musicai/experiments/teaching/sources/fux_latin_1725.djvu.txt`,
lines 1-2960 (front matter 1-308, Liber I chapters I-XXII, and the closing chapter "De hodierno Musicae Systemate"
up to line 2960). Every line was read. Line numbers below are file line numbers (`sed -n 'Np'` shows the line).
Ranges are inclusive. This file is new. RULES-FROM-LATIN.md was not modified.

OCR caveat: long s reads as f, ligatures break, page headers sit inside sentences, and most music examples and
ratio tables are noise. Ratios are taken from the printed tables and the prose, and cross-checked against the
arithmetic where possible. Tags:
- **clear**: the sentence is readable and agrees with the text around it.
- **unclear OCR**: a word, number, or example is garbled. The meaning is probably right but needs a second reader.

Scope note: lines 1-2960 are Liber I. Fux says the use of consonances and dissonances in composition is taught in
Liber II (2487-2489, 2633-2636). So this range contains the classification and the reasons, but none of the
species rules (motion, leaps, cadence, cantus firmus). Those start after 2960 and are out of scope here.

---

## 1. Classification of intervals

Ratios are given as the Latin prints them (higher term first). "Compound" means octave plus the simple interval.

### Perfect
- **Unison** (1:1). Not an interval by name, because its two terms are equal (2463-2465). Fux still calls it the most
  perfect consonance in practice (2466-2470). clear
- **Octave** (2:1). "Omnium intervallorum simplicium maximum", called Diapason (1447-1449). Perfect, the most perfect
  simple interval; its terms are unity and two (1485-1489). Cannot be altered or enlarged or narrowed (2666-2667). clear
- **Fifth** (3:2, Diapente). "Perfecta consonantia, minus tamen perfecta quam Octava" (1579-1583). clear
- **Compound octave** (4:1, Octava composita, table 2283). clear
- **Compound fifth = twelfth** (3:1, Duodecima, 2262). Perfect by the same logic as the fifth. unclear OCR (label
  and ratio are readable, but the table line is crowded; see 2262-2263)

### Imperfect consonances
- **Major third** (5:4, Ditonus). Consonant, imperfect (1696-1700, 1804-1817). clear
- **Minor third** (6:5, Semiditonus). Consonant, imperfect, and "more imperfect" than the major third because its terms
  sum to a larger number (1808-1810). clear
- **Major sixth** (5:3, Hexachordon majus). Imperfect consonance, grouped with thirds (1782-1784, 1811-1817). clear
- **Minor sixth** (8:5, Hexachordon minus). Same grouping (1786-1790, 1815-1817). clear
- **Compound thirds and sixths** (10:3, 12:5, 16:5). Listed in the compound table (2249-2271). Fux says compounds
  "neque natura, neque usu, paucis exceptis, a suis simplicibus discrepant" (2125-2127). clear for the principle;
  unclear OCR for the individual ratios at 2249 and 2263

### Dissonances
- **Fourth** (4:3, Quarta). Fux treats it as dissonant: "Quartam reliquis dissonantiis minus dissonare" (1671-1672).
  The older debate about whether it is a consonance is at 1614-1660 and is unclear OCR. The conclusion at 1669-1673
  is clear. See section 3 for the exception.
- **Tritone** (45:32, Quarta major or Tritonus; three tones, e.g. fa-mi, 2549). Dissonant. "Tritoni ... et Quintae
  falsae ... quae duo intervalla dissona sunt" (1910-1911). clear
- **False fifth** (64:45, Quinta falsa; two semitones and a tone, 2580-2581). Dissonant (1910-1911). clear
- **Seventh, major** (15:8; five tones and a semitone, 2650-2651). Dissonant (1886-1887). clear
- **Seventh, minor** (9:5; four tones and two semitones, 2652). Dissonant (1906-1908). clear
- **Second, major** (9:8, one tone). Labeled dissonant: "intervalla dissonantia" for the two tones 9:8 and 10:9
  (1721-1725). clear
- **Second, minor** (16:15 semitonium majus, or 25:24 semitonium minus; two semitone sizes, 1964-1983). The
  Latin says the second is a tone or a semitone (2494-2495). The dissonance label for the semitone is not stated
  in this range. Inferred from the tones. unclear OCR (about the semitone's label, not the ratios)
- **Superfluous fifth** (three tones and two semitones, 2611-2612). Described as in use among "recentioribus ...
  gravibus viris" and "haud quaquam contemnendum" if taught correctly (2597-2609). Fux does not state its class in
  this range. unclear OCR (the ratio line at 2611-2612 is garbled)
- **Superfluous sixth** (five tones, 2648). Fux says he never found a use for it: "mihi autem usus ejus nunquam
  probari potuit" (2633-2636). Reason deferred to Liber II. unclear OCR (the formula is garbled, and the sentence
  is partly broken)

### Compound intervals (simple plus octave)
- Compound intervals are the ones that exceed the octave: nona, decima, undecima, duodecima (2119-2127). The rule
  of construction is adding an octave to a simple interval, by ratio (2141-2145). clear
- Ninth minor (32:15) and major (9:4), 2240-2246. Compound second, so it takes the second's class. clear
- Tenth minor (12:5) and major (5:2), 2248-2249. Compound third. unclear OCR (one of the two may be misread)
- Eleventh (8:3), compound fourth, 2251. clear for the construction ("Diapason & Diatessaron", 2259)
- Compound tritone (45:16), 2250. Compound of a dissonance. unclear OCR (the ratio is partly garbled)
- Compound false fifth (128:45), 2261. unclear OCR
- Twelfth (3:1), 2262. Compound fifth. unclear OCR (see perfect list)
- Compound sixths (16:5, 10:3), 2263 and 2271. unclear OCR (ratios readable, labels garbled)
- Compound sevenths (9:5, 15:4), 2275 and 2279. unclear OCR
- Bisdiapason (4:1 compound, 2285). clear

### Interval construction (how the names are derived)
- Octave divides into a fifth and fourth, harmonically (6:4:3) or arithmetically (4:3:2) (1565-1573). clear
- Third major 5:4 divides into a tone 9:8 and a tone 10:9 (1721-1723). clear
- Sixth major = third major + fourth (5:4 + 4:3 = 5:3, 1738-1750). clear
- Seventh major = fifth + third major (3:2 + 5:4 = 15:8, 1876-1886). Seventh minor = fifth + third minor (3:2 + 6:5
  = 9:5, 1888-1906). clear
- Tritone = two tones (9:8 + 9:8) + tone 10:9 (1910-1921). unclear OCR (the ratio arithmetic is garbled, but the
  three-tone structure is clear from 2549)
- Quinta falsa = semitone + fourth (1941-1948). clear for the construction; ratio unclear OCR

---

## 2. Consonance and dissonance: the reasons Fux gives

### The sum-of-terms test (the core argument, Liber I)
- Fux tests perfection by the sum of the two terms. Intervals whose terms, added together, do not exceed six
  (senarius) are the most perfect. He names the octave 1+2 (sum 3), fifth 2+3 (sum 5), duodecima 3+1, decimaquinta
  4+1 (1582-1598, 1584-1586). clear
- The limit is six, "non tam quia pro primo numero perfecto habetur, quam quod natura ... inclinet" (1588-1592). The
  choice of six is partly a convention and partly natural. clear
- Thirds and sixths are imperfect because their terms exceed six (1696-1700, 1808-1810). clear
- Tones (9:8 and 10:9) are dissonant. Fux's stated reason: their terms, added and doubled, exceed the senarius
  doubled (12), "fortasse" (1721-1726). The reason is hedged in the Latin. clear for the statement, hedged reason

### Why the octave sounds consonant
- Ratio 2:1 means the string is halved and gives an octave. He checks this on a monochord and a two-string instrument
  (1516-1549). clear

### Why thirds and sixths are not ranked by terms alone
- Fux says the genus matters as well as the terms: thirds and sixths belong to the superparticular and superpartient
  genera, and the superparticular genus is "praestantius" (1812-1815). So sixths are treated the same as thirds, not
  ranked by their own sums (1811-1815). clear
- The ear is "affatim contenta" with thirds and "not satisfied" with sixths, which the Latin ties to the sixth
  needing a further fifth or octave (1816-1831). unclear OCR (the lines about sixths are broken)

### Dissonance and fourth
- Fourth is dissonant but "less dissonant" than the others, so it is "auribus tolerabilem magis" (1671-1673). clear
- Fourth is used only "per syncopen, vel ligaturam" when the rhythm requires it (1669-1670). clear. This is the
  only exception to dissonance stated in this range.

### Superfluous intervals
- The superfluous fifth is accepted as a useful interval, if taught properly (2597-2609). unclear OCR
- The superfluous sixth is rejected (2632-2636). unclear OCR

---

## 3. Tuning and proportion basis (context for the rules)

- The modern system assumes equal tones and equal semitones. Fux says this is "supposita tonorum, & semitoniorum
  aequalitate" (2458-2459) before listing intervals. clear
- Ancient genera (diatonic, chromatic, enharmonic) were reduced to two in modern practice (2362-2368). clear
- Modern composers use a mixed genus, which Fux tolerates "quia tempori omnino serviendum est" (2437-2442). clear
- Unison is not an interval, but Fux still gives it the highest rank (2463-2470). clear (see section 1)

---

## 4. Melodic intervals (leaps, steps, forbidden leaps, diminished and augmented intervals)

- No leap rule is stated in lines 1-2960. Liber I is definitional and does not discuss melodic motion.
- Step sizes are defined, not ruled: semitone minor and major (1964-1983), tone major 9:8 and minor 10:9 (1985-1993).
  clear
- Melodic examples given as solmization syllables: fourth vera "ut fa" (2547-2548), tritone "fa mi" (2549, 2573),
  fifth vera "ut sol, re la" (2579-2580), fifth falsa "mi fa" (2580-2595). unclear OCR (the examples are noise; the
  syllable labels are readable only in part)
- Diminished and augmented: this range does not use the words "diminished" or "augmented" for the tritone or
  false fifth. It names them by structure: tritone is three tones (2549), false fifth is two semitones and a tone
  (2580-2581). The superfluous fifth and sixth are named "superflua" (2597-2648). No prohibition is stated here.
  The prohibitions, if any, are in Liber II. clear for the structure; no diminished or augmented rule in range
- Leap rules (sixth, tritone leap, minor sixth, seventh) are after 2960. Not in this range.

---

## 5. Mode, cantus firmus, first and last notes, cadence

- **Genus and mode**: Fux says that for a cappella composition, only the pure diatonic genus should be used (2450-2454).
  The mixed genus is for music with an organ (2450-2452). clear for the rule; "a Cap. absque Organo" is partly garbled
  at 2451. unclear OCR for the scope of "Cap."
- **Three ancient genera reduced to two**: diatonic and chromatic (2362-2368). The enharmonic was dropped. clear
- **Cantus firmus, first note, last note, cadence**: none stated in lines 1-2960. These are in Liber II (after 3080).
- The closing chapter explains the diatonic and chromatic scale tables (2369-2398), but the tables are noise.
  unclear OCR

---

## 6. Differences from the draft and from RULES-FROM-LATIN.md

Only where this range contradicts or adds to them. Items checked against RULES-FROM-LATIN.md (section numbers refer to
that file).

- **Section 10 of RULES-FROM-LATIN.md** says the Liber I interval chapters (1-2960) were not read. This file reads them.
  Section 1 classification is consistent with what is in this range. The claim in section 10 can now be closed for
  classification, but not for species rules.
- **Unison** (section 1 of RULES-FROM-LATIN.md lists it as a consonance). Adds a nuance: Fux says it is not an
  interval, and still ranks it as the most perfect consonance (2463-2470).
- **Fifth** (section 1 lists it as perfect). Consistent. Adds the rank: fifth is perfect but less perfect than the
  octave (1582-1583).
- **Third and sixth** (section 1 lists them as imperfect). Consistent. Adds that the minor third is more imperfect than
  the major third (1808-1810), and that sixths are grouped with thirds (1811-1815).
- **Fourth** (section 1 lists it as dissonant). Consistent. Adds the exception: "per syncopen, vel ligaturam" (1669-1670).
  Also Fux says it is less dissonant than the other dissonances (1671-1672).
- **Tritone and false fifth** (section 1 lists them as dissonant). Consistent (1910-1911). Adds the construction
  (section 1 above).
- **Seventh** (section 1 lists it as dissonant). Consistent (1886-1887, 1908).
- **Second** (section 1 lists it as dissonant). Consistent for the tones (1721-1725). Adds that the semitone's class is
  not stated in this range.
- **Compounds** (section 1 says "compound forms of the simple ones"). Consistent. Adds the rule that compounds are
  defined as octave plus simple, and that Fux calls them the same as their simple intervals except in a few cases
  (2119-2127, 2141-2145).
- **Superfluous fifth and superfluous sixth** (not in RULES-FROM-LATIN.md). Adds: the superfluous fifth is accepted with
  caution (2597-2609). The superfluous sixth is rejected (2632-2636). unclear OCR on both.
- **Sum-of-terms rule** (not in RULES-FROM-LATIN.md). Adds Fux's own test for perfection: terms sum to at most six
  (1582-1598), and the tones fail it (1721-1726). This is the reason behind the classification.
- **Tuning basis** (not in RULES-FROM-LATIN.md). Adds that Fux assumes equal tones and semitones (2458-2459).
- **Genus for a cappella** (not in RULES-FROM-LATIN.md). Adds: only pure diatonic for a cappella (2450-2454). Relevant
  if the grader checks for chromatic or mixed-genus writing.
- **No contradiction found** with section 2-8 of RULES-FROM-LATIN.md, because those sections cite lines after 2960.
  This range does not reach those rules, so they can neither be confirmed nor refuted here.
