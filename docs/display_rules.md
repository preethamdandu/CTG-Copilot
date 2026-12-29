# Rules for the measurements on the website

Research only, not for clinical use.

Written on 2026-12-29, before any of these rules was run on a recording. The limits come from FIGO
2015 where it gives one, and otherwise from `ctg/` or from a choice that is named here. They were
checked on invented traces, not fitted to recordings. The code is in `viewer/measure.py`. The model v7
does not use these rules: it used the older measurements in `ctg/`, which did not change.

If a rule is changed after the count, the change and its reason are added at the end.

## 1. Baseline

FIGO: the mean level of the most horizontal and least oscillating parts, estimated over 10 minutes.
It may differ from one 10-minute part to the next.

1. The hour is read once per second, with gaps under 15 seconds bridged as before.
2. A second is *horizontal* when the 15-second mean moves by 15 bpm or less in the minute around it.
   Horizontal seconds count fully, the others a quarter.
3. The hour is divided into one or more levels. A point costs its distance from the level, up to
   15 bpm. The division with the lowest cost is taken. Each extra level costs as much as 5 minutes
   that are 15 bpm away, so small wobbles make no new level.
4. A new level must hold for 10 minutes: at least 600 counted seconds within 15 bpm of it, and at
   least half of its own part. So a fall shorter than 10 minutes cannot become the baseline. A level
   that holds longer is a change of baseline, as in FIGO (tachycardia, bradycardia).
5. The baseline at a moment is the mean of the nearest 10 minutes of signal in the same part that lies
   within 15 bpm of its level. It is worked out every 10 seconds and joined by straight lines.
6. This line is drawn, and every other measurement uses it. A 10-minute column shows its median. The
   full hour shows the lowest and highest column.
7. A column gives a baseline only if at least 2 minutes of it lie within 15 bpm of the line (the 2
   minutes are from ACOG 2025). Otherwise it says "not visible".

## 2. Accelerations and falls (decelerations)

1. A fall is 15 bpm or more below the baseline for 15 seconds or longer. There is no upper limit.
2. Two neighbouring falls are one when the part between them is shorter than 60 seconds and the rate
   does not truly return in it. A true return is a 15-second mean within 5 bpm of the baseline, or
   above it. Missing signal is not a return. The 5 bpm and the 60 seconds are choices of this site.
3. The length of a joined fall is from its first to its last moment below the line.
4. Longer than 3 minutes: prolonged.
5. The type of a fall (early, late or variable) is not named. On the invented traces of
   [accuracy_rules.md](accuracy_rules.md) the old rule was right for only 94 of 749 early and late falls.
6. For each fall the site gives its length, its lowest rate, its depth (baseline minus lowest rate, at the
   lowest point) and its timing: the seconds from the peak of a contraction to the lowest point of the
   fall. The contraction is the one whose peak is nearest to that point, among those that overlap the
   fall or ended at most 30 seconds before it. If there is none, if contractions cannot be separated
   there, or if that contraction is longer than 2 minutes and may be several: "timing not clear".
7. A fall that touches missing signal, inside it or directly beside it, is marked "near missing signal,
   check trace". It is still shown and counted. Gaps under 15 seconds are bridged first and do not count.
   In a replay, the end of the signal seen so far is not a gap.
8. An acceleration is 15 bpm or more above the baseline for 15 seconds or longer, and under 10 minutes.

## 3. Contractions

FIGO: bell-shaped, 45 to 120 seconds in total.

1. The signal is read once per second and smoothed over 15 seconds. Missing signal, and signal that
   stays flat for 5 minutes, is left out as in `ctg/`.
2. The resting tone follows the signal: at each moment it is the highest level that holds for 4 minutes
   around it (a morphological opening). So a rise of 4 minutes or longer is a change of tone.
3. The line for a contraction lies above that tone by 30% of the 95th percentile of the height above
   the tone, and by at least 5 units.
4. A stretch above the line is split at its deepest valley if the signal there is at most half as high
   as the lower of the two peaks beside it, and if both parts last 30 seconds or longer.
5. A contraction is a stretch of 30 seconds or longer above the line. Its feet are below the line, so
   its real length is greater. That is why 30 seconds is used here and not 45.
6. Longer than 2 minutes: it is drawn with the word "check".
7. Contractions can be separated in a 10-minute column when at least half of the time above the line
   belongs to stretches of 30 seconds to 2 minutes, or when nothing is above the line. Otherwise the
   column says "cannot separate contractions": no count and no marks, and the timing of falls there is "not clear".
8. The full hour has a count only if every column with enough signal has one.

## 4. Alerts

1. **Slow or fast:** the baseline, or the one-minute median of the rate, is below 100 or above 160 bpm
   for more than 10 minutes without a break, with signal in more than half of that time.
2. **Fall over 3 minutes, fall over 5 minutes:** from rule 2. Each fall is listed once.
3. **Low variability:** below 5 bpm in more than 50 one-minute pieces of the hour; or for more than 3
   minutes without a break inside a fall. **High variability:** above 25 bpm in more than 30 pieces.
   A piece is measured as in `ctg/`: 10th to 90th percentile, within 20 bpm of the baseline. Inside a
   fall all points of the piece count.
4. **Too many contractions:** more than 5 in 10 minutes in two 10-minute periods in a row, or more than
   15 in 30 minutes. Only where contractions can be separated.
5. **Much missing signal:** a 10-minute column without heart rate in half or more of it.
6. If a check could not be done for part of the hour, the page says so.

## 5. Filters in the list

Fast baseline: alert "fast". Low variability: at least one 10-minute column below 5 bpm. Prolonged
fall: a fall over 3 minutes. Signal loss: alert "much missing signal". No alerts: the list is empty.

## 6. Second stage

Offered as a trace only, when the file has at least 60 seconds of heart rate after the mark.

## 7. Alerts, second round

Written on 2026-12-29, before any of these rules was run on a recording. Where no source is named, the
rule is a display choice of this site, not a FIGO rule.

1. **Repeated falls.** FIGO, Table 1: decelerations are repetitive "when they are associated with more
   than 50% of uterine contractions". A contraction has a fall when a fall overlaps it or starts at most
   30 seconds after it, as in rule 2.6. Contractions with heart rate in less than half of that time are
   left out. The alert is the longest stretch of at least 30 minutes, moved in steps of a minute, in
   which more than half of the contractions have a fall. All of the stretch must have contractions that
   can be separated. The 30 minutes are the time that FIGO gives for late or prolonged ones. So that one
   long fall is not called repeated, the stretch needs 3 contractions and 3 separate falls with them
   (display choice).
2. **Falls in 30 minutes.** For each half of the hour in which contractions cannot be separated or have
   too little signal in any 10-minute column, the page gives the number of falls that start in it. This
   is a plain fact and not an alert. It also says how many of the 30 minutes have no heart rate. No
   number is given when no column of that half has enough heart rate.
3. **Falls close together.** Two or more falls take up more than half of any 10 minutes. A joined fall
   counts with its full length. The part shown goes from the start of the first of these falls to the
   end of the last. The page gives their number, their total length and the lowest rate. A single long
   fall is not listed here, because it has its own alert.
4. **Near the limit.** A fall of 2.5 minutes up to and including 3 minutes.
5. **Not recovered.** The last fall of the hour has not recovered when no true return (rule 2.2) follows
   it and it ends less than 60 seconds before the last heart rate of the hour. The page says so in the
   alert of that fall, and in "close together" when it is the last of those falls. If it has no alert of
   its own (rules 4.2 and 7.4), it gets one. No later signal is used,
   so where the file goes on after the first stage, the words name the end of the first stage.
6. **Order.** Falls over 3 minutes, the longest first and the deepest first among equals; slow rate; fast
   rate; falls close together; falls near the limit; a shorter fall that has not recovered; repeated
   falls; variability; contractions; missing signal last. Within a kind: longest first.
7. The filter "no alerts" follows the new list. "Prolonged fall" stays a fall over 3 minutes.

## 8. How the alerts are grouped

Written on 2026-12-29, before it was counted. No rule or limit above changes. Only the display does.

1. **Heart rate and contractions:** every alert of rules 4.1 to 4.4, 7.1, 7.3 and 7.5.
2. **Just under a limit:** falls of 2.5 to 3 minutes (rule 7.4).
3. **Signal quality:** missing signal, checks that could not be done, and the plain count of falls (rule
   7.2). These are not alerts and are not counted as alerts.
4. **One line for the same minutes.** The alerts are taken in the order of rule 7.6. An alert goes under
   "Details" of an earlier line when the time they share is at least half of the shorter one. It then
   leaves its own group. Alerts about a pattern of 20 minutes or more (repeated falls, contractions, low
   or high variability of the hour) always keep their own line, so no pattern is hidden behind one fall.
5. "Site rule" marks the display choices of this site: rules 7.3, 7.4 and 7.5.
6. The filter "no alerts" now means that groups 1 and 2 are empty.

## 9. Replay

1. The hour is read again after every minute, with the signal up to that minute only. Later signal is not
   given to the code at all.
2. A 10-minute column gets its values when its 10 minutes are over. Until then it says "not yet". The same
   holds for missing signal, for the count of falls in 30 minutes, and for contractions in the alerts.
3. "Not recovered" then means: not recovered yet at this minute.
4. A gap that is still open at that minute stays empty, even if it is bridged later.
5. After the last minute, the result is the same as without replay.
6. An early reading can change later, as it would in labour. For example, a new baseline level needs 10
   minutes, so its first minutes can be marked as a fall or a rise.

## Changes after the first count

- **Rule 3.7, 2026-12-29.** The first version weighed the stretches by time. On an invented trace with a
  contraction every 4 minutes, a single one of 2.4 minutes then made its whole column "cannot separate",
  against rule 3.6, which draws it with "check". The rule now counts stretches: contractions can be
  separated in a column when it has more stretches of 30 seconds to 2 minutes than longer ones, and
  those cover at least as much time as the stretches under 30 seconds; or when nothing is above the line.
- **Rules 2.1 and 2.7, 2026-12-29.** Where the baseline steps to a new level, the slope between the two
  levels was marked as a fall or an acceleration. A mark that touches such a step must now be 15 bpm
  outside both levels.
- **Rule 1.6, 2026-12-29.** The line is not drawn where there is no signal within 30 seconds. This
  changes the drawing. A column shows the median of the line at the moments that have signal, so that the
  table never shows a baseline that no signal supports.

## 10. The length of a fall

Written on 2026-12-29, before it was run on a recording. It replaces rules 2.1 and 2.3 for falls. Rises
(accelerations) keep rule 2.8. Reason: a clinical review found that short, deep falls were missed, because
only the time 15 bpm or more below the baseline counted. FIGO 2015 asks for a fall of more than 15 bpm that
lasts more than 15 seconds. It does not spell out from where to where that time runs, so this is our reading.

1. **Signal jumps.** A stretch shorter than 15 seconds that begins and ends with a jump of more than 25 bpm
   between two neighbouring samples, in opposite directions, is bridged like a short gap. Then the moving
   median over 3 seconds is taken, so that single samples and spikes of up to a second do not count. The
   drawn trace does not change.
2. **Fall.** This curve must reach 15 bpm or more below the baseline.
3. **Start and end.** The fall starts at the last moment before that at which the curve was within 5 bpm of the
   baseline, and ends at the first moment after it at which the curve is within 5 bpm again. The 5 bpm are those
   of rule 2.2.
4. The search goes 60 seconds each way from the 15 bpm line. If the curve does not come within 5 bpm in that
   time, the point nearest to the baseline in those 60 seconds is taken. Missing signal, and the end of
   the signal seen, stop the search: the fall then goes up to there.
5. **Joined falls:** as in rule 2.2, with the time between them measured at the 15 bpm line. Falls whose lengths
   overlap are also one.
6. From its start to its end, joined falls included, a fall must last 15 seconds or more.
7. The lowest rate is taken after a moving median over 1 second, so that a single wrong sample does not set it.
8. **Not recovered** (rule 7.5): the last fall has not recovered when it ends less than 60 seconds before the last
   heart rate of the hour and the rate after its end is on average more than 5 bpm below the baseline, or there is
   none after it.
9. This one length is used everywhere: marks, table, alerts, report, replay and opened files.

## 11. Low variability and shallow falls

Written on 2026-12-29, before it was run on a recording. It replaces the part of rule 4.3 on low variability
over the hour. Reason: falls hid low variability. Their slopes widened the spread of a minute, and minutes inside a
fall left too few to count more than 50. The rules for more than 3 minutes inside a fall and for high variability do
not change.

1. **Baseline segments.** Low variability, and the variability in the table, are judged without the seconds inside a
   marked fall or acceleration and the 10 seconds on each side, because its shoulders are not baseline. A minute is judged when at least 40% of it is left (as in rule 4.3). A column has a
   variability when at least 60 seconds are left.
2. **A low stretch** begins and ends with a judged minute below 5 bpm. At least 5 in 6 of its judged minutes are below
   5 bpm (the old rule, more than 50 of 60, allowed as much), and at least half of its minutes can be judged. Its length
   is the number of its minutes that have heart rate in at least 40%, with falls inside it. So missing signal adds nothing. The longest one is used.
3. **Longer than 50 minutes:** the FIGO alert.
4. **30 to 50 minutes:** an alert with the words "NICE NG229 amber limit".
5. **All columns low:** when the FIGO alert is not given, at least 30 minutes have been seen, and every column that has a
   variability is below 5 bpm. The alert says how many of the columns that is. Display choice of this site.
6. **Shallow falls.** FIGO, 4.1.4: in a tracing with no accelerations and reduced variability, late decelerations also
   include those of 10 to 15 bpm. The site does not say which falls are late. So it marks a fall as "shallow fall" when it
   is found by section 10 with 10 bpm in place of 15, reaches less than 15 bpm, does not overlap another fall, no
   acceleration is marked in the hour, and the variability of the column in which it starts is below 5 bpm once such
   falls are left out too. Where shallow falls are marked, they are left out of the baseline segments.
7. Shallow falls have their own row and are not in the count of decelerations, nor in the alerts about falls. The alert
   for low variability gives their number.
8. **Not checked:** the page names the columns that have no variability, in place of the number of minutes.
9. **Changed after the first count, 2026-12-29.** Rule 5 first gave its alert only when the NICE alert was not given either.
   The task asked for it as well as the NICE alert, so it now has its own line beside that one.

## 12. When nothing is found

Written on 2026-12-29. When groups 1 and 2 of section 8 are empty, the box says "None of these checks was met" only if every
part could be checked. Otherwise it says "None met in the parts that could be checked" and names in the same box:
columns without enough heart rate, a baseline that is not visible, columns without a variability, columns in which
contractions cannot be judged (so that repeated falls and too many contractions are not checked there), and the minutes
without heart rate in all, when that is a minute or more. Both boxes add that this does not mean the trace is normal.

## 13. A fall that is going on

Written on 2026-12-29, before it was run on a recording.

1. During a replay, the last fall is *going on* when it goes up to the last heart rate seen, by rules 10.3 and 10.4, and that is
   less than 15 seconds ago.
2. It comes first, above every group, with the heading "Happening now": the rate now (the median of the last second), how
   long it has been low, and its lowest rate so far. It never becomes a detail of another line, and no other line becomes
   a detail of it.
3. A fall of 2.5 to 3 minutes that has not recovered at the end of the signal seen is not "just under a limit",
   because it can still pass that limit. It is in the group "Heart rate and contractions". This also holds at the end of
   the hour, where rule 7.5 says that it has not recovered.
4. At minute 60 the replay shows the same as the page without replay (rule 9.5), so "Happening now" ends there.

## 14. Which part the report shows

Written on 2026-12-29. The report has 18 minutes at the standard scale. It opens on the part that shows most of the first alert in the list
(rule 7.6 and section 8), the earlier part if two show as much. Without an alert it opens on the part in view. The visitor can choose another part.

## 15. Returns inside a long fall

Written on 2026-12-29, before it was counted. This is a description only. No fall, length, count or alert changes by it.

1. It is counted for a fall over 3 minutes (rules 4.1 and 10). The first and last 10 seconds of the fall are left out.
2. A *return* is a stretch of at least 5 seconds in a row in which the rate is above the baseline or at most 5 bpm below it. Missing signal
   ends a stretch. Each such stretch counts as one.
3. The rate is the one after the bridging of signal jumps (rule 10.1), so a noise spike up to the baseline is not a return.
4. With one or more returns, the alert says for example "Low for 3 min 1 s in all, with 2 short returns to the baseline", and does not
   call it one fall. With none, it says "Fall of" as before. The same words are used in the list, the replay and the report.
5. Such a stretch is shorter or less steady than the true return of rule 2.2, which is why the falls beside it are still joined.

## 16. Look at first

Written on 2026-12-29, before it was counted. It orders alerts that exist already. It is a choice of this site, not a guideline rule.

1. The group **Look at first** stands above "Heart rate and contractions". It holds: a fall over 5 minutes, with or without returns; a slow
   baseline or rate (rule 4.2); a fall over 3 minutes that has not recovered at the end of the hour (or of the signal seen, in a replay); and low variability by
   the FIGO or the NICE limit (rules 11.3 and 11.4). A last fall after which the signal stops early is not "at the end": its alert says so and stays below.
2. Each of these alerts has its own line there, and is never a detail of another line.
3. Every other alert stays in its group of section 8. If it was a detail of a line that moved up, it gets a line of its own, or stays with another
   such detail about the same minutes (rule 8.4).
4. "Happening now" (section 13) stays above it. An alert that is happening now is not repeated below.
5. The filter "look at first" lists the recordings with something in this group. "No alerts" means that this group and groups 1 and 2 of section 8 are empty.
   The report and opened files use the same group, and "first alert" in section 14 counts from it.
6. Under the heading the page says that the order is a choice of this site, is not a diagnosis, and that a recording without it is not shown to be normal.
