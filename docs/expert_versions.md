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

Versions 5 to 8 are written here if they are needed, before they are scored.
