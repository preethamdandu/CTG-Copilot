# Practice and clinician study: the rules

Research only, not for clinical use. Written on 2026-12-29, before the recordings were chosen and before
any answer was given. There are no clinician results yet.

## Which recordings

1. A recording can be chosen when it marks the end of the first stage, is not one of the ten examples with
   a category, has a heart rate in at least 85% of its hour, and has a usable contraction signal in at least
   80% of it.
2. No alert, reading, outcome, model answer or expert rating is used.
3. The recordings that remain are put in order of their number. The study takes 20 at even distances: number
   floor((k + 0.5) x n / 20) for k = 0 to 19, counted from 0.
4. The practice set takes 10 in the same way from those that are left.

`scripts/choose_sets.py` does this and writes `web/sets.js`. The sets are then fixed.

## Practice: agreement, not a score

The code can be wrong, so the page never says who is right.

- **Baseline:** the visitor's number is within 5 bpm of the range that the code gives for the hour.
- **Variability:** both choose the same of below 5, 5 to 25, and above 25 bpm.
- **Decelerations:** both see at least one, or both see none.
- **Prolonged deceleration:** both see one, or both see none.
- The type of a fall is not asked or compared, because the site does not name it
  ([why](accuracy_rules.md)).
- "Cannot assess" and missing answers, on either side, are left out of the count.

## Clinician study

- The page shows only the signal: no marks, baseline, alerts, readings, background or outcome.
- The clinician marks the start and the end of each fall and contraction, and says when a recording is
  finished. Only finished recordings are compared.
- The clinician may also choose a type for a fall. The page says nothing about it, and the choice is never
  compared with the code. The script compares it between readers only.
- The file holds the format, record numbers, marks in seconds of the hour, and any chosen types. It has no name, date, place
  or other personal detail. Nothing is sent.
- `scripts/compare_marks.py` compares two or more files with each other and with the code. Two marks belong
  together by the rule of [accuracy_rules.md](accuracy_rules.md), "Scoring", 1. Agreement is twice the number
  of pairs divided by the number of marks of both readers. If neither reader marked anything, no agreement
  is given.
- Contractions are compared with the code only in the 10-minute columns in which the code gives a count.
- Readers are called Reader 1, Reader 2 and so on, in the order of the files. File names are not printed.
- The recordings, their numbers and the code's marks are public on this site. So a clinician who looks a
  recording up first is no longer independent of the code. The page asks them not to.
