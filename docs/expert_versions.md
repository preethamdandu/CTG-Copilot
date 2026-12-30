# New versions of the readings

Research only, not for clinical use. The rule for "better" is part 2 of [expert_check_rules.md](expert_check_rules.md). At most 8 versions. The causes that they answer are in
[expert_causes.md](expert_causes.md). Each version, with the settings it may choose from, is written here **before** it is scored.

**When settings give the same MADI** (written before any version was scored): the rules for events do not change the baseline. So after the lowest MADI, the settings for falls with the highest F1 for falls
are taken, then the fewest unmatched long falls, and the settings for accelerations with the highest F1 for accelerations. If settings are still equal, the first in the list.

## The versions

**Version 1: a weighted median as baseline.** From the published idea of Boudet and others (Comput Biol Med 2019;114:103468, [doi](https://doi.org/10.1016/j.compbiomed.2019.103468)): a moving median in which samples
that are probably inside a fall or an acceleration weigh less, judged by how steady the slow part of the signal is and by trimming in steps. This is our own program, written from the abstract. No code of theirs was used, so
it is not their method. A sample weighs exp(-(r/R)^2), at least 0.02, where r is how far the 15-second mean moves in the minute around it. A Gaussian window of width W (standard deviation W/4, cut at W/2) gives a first median.
Then five more, where each sample also weighs exp(-(d/T)^2), with d the distance to the last line and T going down from 30 bpm to its last value. Falls and accelerations by the present rules.
Settings: W 300, 600, 900 or 1200 seconds; R 8 or 15 bpm; last T 8, 12 or 18 bpm.

**Version 2: version 1, with accelerations measured like falls.** On the 3-second median curve: at least 15 bpm at some point, from leaving the baseline to the return, at least 15 seconds (FIGO: over 15 bpm, over 15 seconds).
Settings: return at 5 or 10 bpm above the baseline; at least 0, 5 or 10 seconds in all at 15 bpm or more; runs less than 0 or 15 seconds apart are one.

**Version 3: version 2, with other rules for falls.** Settings: runs join when less than 15, 30 or 60 seconds apart; a return that separates two falls lasts 5 or 15 seconds; at least 0, 5 or 10 seconds in all at 15 bpm or more below.

**Version 4: version 3, with a small trained model for the weights.** Logistic regression on the 15-second and slower means, spreads and slopes around each second gives the chance that a second is baseline,
learned from the experts' marks of the training recordings only. This chance, to a power, replaces the steadiness weight. It is a few dozen numbers, so it can run in the browser.
Exact form, written before it was scored: for each second, the 15-second mean minus the line of version 1 (W 900, R 15, last T 18) and minus its own means over 1, 3, 10 and 20 minutes, each in tens of bpm, as a value, its size and its square;
how far the 15-second mean moves in 1 and in 5 minutes; and its change over 30 seconds. Penalty 1 for each weight on standardised values. While settings are chosen, a training recording gets its chance from a model that was not trained on its own fold either.
Settings: W 300, 600 or 900 seconds; power 1 or 2; last T 8, 12 or 18 bpm; falls and accelerations as in version 3.

**Versions 5 to 7** were made later, under part 3 of the rules. They are described below, after the results of versions 1 to 4. Version 8 was not used.

## Results

Held out, on 66 recordings, from `scripts/expert_versions.py` ([expert_versions.json](expert_versions.json)). 95% intervals in brackets, from a bootstrap by recording.

| Version | MADI | Difference of MADI | F1, falls | F1, accelerations | Long falls matched (experts: 44) | Long falls unmatched | Better by the rule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| present | 11.70% (10.06 to 13.29) |  | 0.708 (0.65 to 0.75) | 0.465 (0.38 to 0.54) | 28 (16 to 42) | 52 (35 to 71) |  |
| 1 | 9.59% (8.02 to 10.93) | −2.11 (−3.51 to −0.33) | 0.710 (0.65 to 0.75) | 0.441 (0.36 to 0.52) | 25 (15 to 37) | 42 (26 to 60) | no |
| 2 | 9.48% (8.12 to 11.16) | −2.22 (−3.70 to −0.36) | 0.703 (0.65 to 0.75) | 0.618 (0.56 to 0.67) | 28 (16 to 42) | 47 (30 to 67) | no |
| 3 | 9.15% (8.09 to 10.30) | −2.55 (−4.13 to −1.04) | 0.715 (0.66 to 0.76) | 0.622 (0.56 to 0.68) | 31 (17 to 47) | 33 (20 to 48) | yes |
| 4 | 8.21% (7.01 to 9.91) | −3.50 (−5.16 to −1.88) | 0.731 (0.68 to 0.78) | 0.624 (0.56 to 0.68) | 27 (15 to 41) | 35 (23 to 49) | no |

- **Version 1 fails:** F1 for accelerations is lower, and it matches 25 long falls, not 28.
- **Version 2 fails:** F1 for falls is 0.703, under 0.708.
- **Version 4 fails, by one long fall:** 27 matched, not 28. It has the lowest MADI and the highest F1 for falls. The rule was written before, so it stays.
- **Version 3 is the winner.** Its F1 for falls is hardly higher than now (0.715 and 0.708), and the intervals overlap. The clear gains are the baseline, the accelerations and fewer unmatched long falls. 33 of its 64 long falls still match none of the experts.

No fifth version was tried at that time. Version 3 meets the rule, and a version made to win back one long fall for version 4 would fit these 66 recordings, not heart rates in general. The settings W 900, R 15 and last T 18 of version 3
include the highest R and the highest T of the lists, so other values might do better. That was not tried.

**It should not be switched on as it is.** The safety check, run after this table, found that it loses long falls: 16 of 61 on invented traces, against 60 of 61 now. See [next_reading_safety.md](next_reading_safety.md).

**Version 3, frozen:** the same choice on all 66 recordings gives W 900 seconds, R 15 bpm, last T 18 bpm; falls join under 30 seconds, a return lasts 15 seconds, at least 10 seconds at 15 bpm or more; accelerations return at 5 bpm, at least 5 seconds
at 15 bpm or more, none joined.

## Versions 5 to 7, under the safety rules

These were made after seeing the results above, under [part 3 of the rules](expert_check_rules.md). Each one is written here before it is scored against the experts' marks.

**Version 5: rises only.** The baseline and the falls of the present code, with the rules for accelerations of version 2 and the same list of settings. On the development seeds, all 12 settings invent fewer accelerations per hour than the present code
(0.046 to 0.076, now 0.082), so none was left out.

**Version 6: a protected baseline.** Version 3, but the baseline is held through a sudden long fall. Why this way:

- The median of version 3 looks at 15 minutes. A fall of 5 minutes or more fills enough of them that the median sinks into it. Trimming does not help, because the fall then looks like the steady part.
- What separates a long fall from a new baseline is how it starts and how long it lasts. A fall starts within about a minute. A real change of the baseline is mostly slow, or it lasts.
- So the rate is read from left to right, every 10 seconds (15-second mean), beside the **earlier baseline**: the median of the last 10 minutes that counted as baseline. A stretch is held when the rate is 15 bpm or more below the
  earlier baseline, was near it at most 60 or 120 seconds before, and stays low for a minute. It ends when the rate is back within 5 or 10 bpm for 30 seconds.
- **A lower baseline is accepted** when the stretch lasts 15 minutes and is steady (the middle half of its values within 10 bpm). FIGO estimates a baseline over 10 minutes; the present code also needs 10 minutes for a new level.
- A slow change never starts a stretch, because the earlier baseline moves along with it.
- The same is done from right to left, for a fall that is already there when the hour starts. The held signal is then left out of the median, and the line goes straight from before the fall to after it, or stays where it was if the fall does not end.

This is our own rule, not taken from a paper. Settings: the hold above (60 seconds and 5 bpm, 60 and 10, or 120 and 5); W 600 or 900 seconds, R 15 bpm, last T 8, 12 or 18 bpm; falls join when less than 60 seconds apart, a return lasts 5 or 15 seconds, at least 0, 5 or 10 seconds
at 15 bpm or more below; accelerations as in version 2.

**Left out before scoring, on the development seeds:** accepting a lower baseline after 10 minutes (27 to 36 of 235 falls over 10 minutes found, present code 91) or after 20 minutes (slow changes shown as 2 to 9 false long falls, present code 0); 120 seconds with 10 bpm
(2 false long falls); joining falls only under 30 seconds (177 of 200 falls of 5 to 10 minutes, present code 184, because a gap in the signal splits them), and so also under 15 seconds, which was not run. With the settings that are left, the settings run on the development seeds met every condition on invented traces: 437 to 446 of 588 long falls found, present code 408.

**Version 6 fails** part 2: MADI 12.27% (now 11.70%), F1 for falls 0.640 (now 0.708), 84 unmatched long falls (now 52). `scripts/held_causes.py` ([held_causes.json](held_causes.json)) looks at what the experts marked inside the unmatched long falls,
with the settings chosen on all 66: several falls in 40 (present code 26), one fall in 24 (14), no fall in 31 (12). **The reason, in one sentence: a hold ends only when the rate is back at the old baseline,** so it runs on over a series of separate falls
with part returns between them, and over a new lower level.

**Version 7: version 6, but a hold also ends when the rate has come back half of the way** (the last version) from the lowest point so far to the earlier baseline, for 30 seconds. After that, the signal counts as baseline again, at whatever level it is. Everything else, and the list
of settings, is that of version 6. On the development seeds, half of the way met every condition on invented traces with all three holds (438 to 446 of 588 long falls). Two thirds gave 1 or 2 false long falls with two of the three, and four fifths is almost version 6 again, so both were left out.

**Version 7 fails** part 2 too: the interval of its MADI difference reaches above zero, its F1 for falls is 0.701 (now 0.708), and 76 long falls are unmatched (now 52). As the rules say, no further version is tried.

### Results of versions 5 to 7

Held out, on the same 66 recordings. "Better" is part 2 of the rules. Version 5 is not judged by it, because it keeps the present baseline.

| Version | MADI | Difference of MADI | F1, falls | F1, accelerations | Long falls matched (experts: 44) | Long falls unmatched | Better by part 2 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 11.70% (10.06 to 13.29) | 0.00 (0.00 to 0.00) | 0.708 (0.65 to 0.75) | 0.616 (0.54 to 0.68) | 28 (16 to 42) | 52 (35 to 71) | no |
| 6 | 12.27% (9.14 to 17.85) | 0.57 (−1.49 to 5.73) | 0.640 (0.57 to 0.70) | 0.509 (0.44 to 0.57) | 31 (18 to 45) | 84 (61 to 111) | no |
| 7 | 9.86% (8.58 to 13.08) | −1.84 (−2.96 to 0.88) | 0.701 (0.64 to 0.76) | 0.552 (0.48 to 0.61) | 36 (22 to 52) | 76 (57 to 96) | no |

**Version 5 passes the rule for a rises-only version:** F1 for accelerations 0.616 (now 0.465), a paired difference of 0.151 (0.097 to 0.212). It is in `viewer/rises.py`, switched off. Frozen settings: return at 5 bpm, at least 5 seconds at 15 bpm or more, none joined.
Every condition, the invented traces and the alerts are in [safety_check.md](safety_check.md).
