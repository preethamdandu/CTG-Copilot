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

## Clinician study, second version

Written on 2026-12-29, before the windows were chosen and before any mark was counted in them. No clinician had
answered the first version. It asked for every fall and contraction of 20 hours, which is too much work.

### What is asked

1. The page shows the whole hour for context, but asks only about **one fixed 10-minute window** of each recording.
2. **The window rule.** The hour has six windows, 0 (−60 to −50 minutes) to 5 (−10 to 0). Recording number k of the study, counted
   from 0, gets window k mod 6. If heart rate is missing in more than 15% of that window, or the contraction signal is missing
   or flat in more than 20% of it, the next window is taken, and after 5 comes 0. Only the presence of signal is used: no
   mark, reading, alert, outcome or rating.
3. In the window, the clinician marks every fall and every contraction that **starts** in it. The end may lie after it.
   - **Fall:** from the moment the rate leaves its baseline to the moment it returns to it.
   - **Contraction:** from the moment the belt signal starts to rise from its resting level to the moment it is back.
4. For heart rate and for contractions separately, the clinician says one of: marked all that I see, there are none, cannot assess. So
   an empty list never has to be read as an answer.
5. Also for the window: baseline, variability (below 5, 5 to 25, above 25 bpm) and an overall impression (normal, suspicious,
   pathological), each with "cannot assess". Baseline and variability are not asked when the heart rate cannot be assessed.
6. A recording counts as finished only when all of this is answered. Only finished recordings are compared.
7. A type for a fall is optional. The page says nothing about it, and it is compared between readers only.
8. The page shows "Recording 3 of 20" and never the record number. It shows no marks, readings, alerts, background or outcome
   of the code. A worked example on an **invented** trace comes first. It is not in the study.

### Personal data

- Optional: a role and years of experience, in broad groups. No name, date, place or email address is asked for or saved.
- Each reader gets a random code of six characters, which is in the file and in its name.
- Answers are saved in the reader's own browser only, until "Delete my answers" is pressed. Nothing is sent. The reader gives the
  downloaded file to the person who sent the invitation.

### Expected work

The time is planned, not measured: 4 minutes for the instructions and the example, 40 seconds per recording for looking and the
questions, and 8 seconds per mark. The number of marks to expect is the number of falls and contractions that the code marks in the
windows. It is counted after the windows are fixed, and does not change them. `scripts/choose_sets.py` prints both.

### Comparison

`scripts/compare_marks.py` compares two or more files with each other and with the code.

1. Two marks belong together when the time they share is at least half of the longer one, as in the second test of
   [accuracy_rules.md](accuracy_rules.md). Agreement is twice the number of pairs divided by the number of marks of both. If neither
   marked anything, no agreement is given.
2. The code's marks count when they start in the window. A mark of the code that starts before the window can still be the partner of a
   reader's mark, so that a difference of a few seconds at the edge is not counted as a miss. Shallow falls of the code count as falls.
3. A recording in which either reader cannot assess the heart rate (or the contractions) is left out for that part, and the number is given.
4. Contractions are compared with the code only where the code gives a count for that window. The number of the reader's contraction marks
   left out for this reason is printed.
5. For the pairs: the middle difference in start and in length, first minus second, and the middle size of both.
6. Baseline: within 5 bpm. Variability and overall impression: the same answer. The impression is compared between readers only,
   because the site gives no category. The code's values are those of the 10-minute column of the table.
7. All of this is also printed for each recording, by its place in the study (1 to 20).
8. Files of the first version, format `ctg-marks-1`, are refused with a message. Two files with the same reader code are refused too.
9. The recordings are public on this site. So a clinician who looks one up first is no longer independent of the code. The page asks
   them not to.
