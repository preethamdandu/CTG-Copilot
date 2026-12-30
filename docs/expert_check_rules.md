# The site's readings against human experts

Written on 2026-12-29. Research only, not for clinical use.

## Part 1. How the check is scored

**Data.** The FHRMA dataset of Boudet and others, https://github.com/utsb-fmm/FHRMA at commit `407a279` (GPL-3.0), with baseline, accelerations and
decelerations marked by an expert consensus. Only the 66 files in `FHRMAdataset/traindata` have expert marks. They were released for building
methods, by a research team in Lille, France. The recordings' exact origin was not checked. The files in `testdata` are for a later blind test: `scripts/expert_check.py` refuses to read them. The dataset
stays in `data/external/`, which git ignores. None of its recordings, marks or code is in this repository, only totals.

1. **File.** 4 bytes, then 6 bytes for each sample at 4 per second: two heart rates (16 bit, divided by 4; the larger is used), one contraction value (8 bit,
   divided by 2) and one unused byte. This agrees with FHRMA's own `fhropen.m` and `preprocess.m`.
2. **Missing.** The heart rate is missing below 50, above 220, and in the parts that the experts call unreliable.
3. **The site** is `read_hour` in `viewer/hour.py`, unchanged, on windows of an hour counted back from the end. The first window of a recording can be shorter.
4. **Events left out**, for the site, the experts and the published methods alike: more than 1/3 of it is missing signal; more than half of it is in a part "not to analyse";
   or the edge between two windows cuts or touches it. The start and the end of the recording are not such edges.
5. **Matching.** One to one, the longest shared time first, with more than 5 seconds shared. F1 is twice the pairs, divided by all marks of both sides, over all recordings
   together. "Strict" is the matching of accuracy_rules.md: the shared time is at least half of the longer event.
6. **Falls over 3 minutes** are counted after rule 4. For the site, the length is the one it shows.
7. **Baseline: MADI**, the discordance index of reference 5 below, as computed by `evaluateaam.m`, `preprocess.m` and `statscompare.m`: signal pieces under 5 seconds, and
   pieces under 30 seconds that lie more than 25 bpm off on both sides, are removed first. Parts not to analyse and the last minute are left out. The value is the median over the
   66 recordings, 0% being the same baseline. `scripts/expert_madi.py` is our own program of it, and gives the known values for four published methods.

**Cite** when this check is used: Houzé de l'Aulnoit A and others, Biomed Signal Process Control 2019;49:113-123, doi:10.1016/j.bspc.2018.10.002 [1]; Boudet S and others, dataset,
doi:10.20944/preprints201907.0039.v1 [3]; toolbox, SoftwareX 2020;11:100428, doi:10.1016/j.softx.2020.100428 [4]; WMFB method, Comput Biol Med 2019;114:103468,
doi:10.1016/j.compbiomed.2019.103468 [5]. The numbers are those of FHRMA's README.

## Part 2. The rule for improving the readings

Written on 2026-12-29, after the result of part 1. **Made stricter on 2026-12-29: no new version had been tried yet**, and no other version had been made or scored. The first text
asked only for a lower MADI and an F1 for falls that is not lower. Part 1 stays as it is for every version.

1. **Main measure:** MADI of the baseline (rule 7), the median over the 66 recordings.
2. **Other measures:** F1 for falls and for accelerations with the matching of rule 5, and the falls over 3 minutes: how many match a long fall of the experts, and how many do not.
   The strict F1 is given as well, but does not decide.
3. **Cross-validation by recording,** with 5 fixed folds from seed 20261230 (`folds` in `scripts/expert_check.py`). Everything that a version chooses with
   the help of expert marks (a number, a limit, one rule in place of another) is chosen on four folds and scored on the fifth, five times. Only the held-out results
   count: the median MADI, and the events added up, over the 66 recordings, each scored once while it was held out.
4. **A new version is better only if all of this holds,** before rounding, on the held-out recordings (`is_better`):
   - its MADI is lower, and the 95% interval of the paired difference is entirely below zero. The difference is the median MADI of the new version minus that of the present one. The interval comes from
     a bootstrap by recording: 10000 resamples, seed 20261231, the same recordings for both versions, 2.5th to 97.5th percentile;
   - its F1 for falls and its F1 for accelerations are not lower;
   - of its falls over 3 minutes, at least as many match a long fall of the experts as now (28), and fewer are unmatched than now (52).

   If one of them fails, the present version stays. The present version has nothing chosen on these recordings, so its numbers are those of part 1: MADI 11.70%, F1 0.708 for falls and 0.465 for
   accelerations.
5. **How settings are chosen.** The settings that a version may choose from are written down before it is scored. On the four training folds, the settings that meet the three conditions on F1 and
   long falls there, against the present version on the same recordings, come first. Of these, the one with the lowest median MADI is taken. If none meets them, the lowest median MADI of all.
6. **At most 8 versions** will be tried. Every version that was scored is listed with its numbers, also the ones that failed. A version is one method with its written list of settings. Folds,
   seeds, scoring and this rule do not change after a result.
7. If more than one version is better, the one with the lowest MADI is the winner.
8. **What this can prove.** The versions are designed after seeing results on these 66 recordings, by the experts' marks too. Cross-validation does not remove that. So only the later blind test is independent proof.
9. The 90 files in `testdata` stay closed: not run, plotted or looked at. They are for one blind test of one frozen version, with its own written plan.
10. A better version here is not yet shown to be better elsewhere: the recordings were released by one team, as the set for building methods.

## Part 3. Safety, added after versions 1 to 4

Written on 2026-12-29, **after seeing the results of versions 1 to 4** ([expert_versions.md](expert_versions.md)) and the safety check of version 3 ([next_reading_safety.md](next_reading_safety.md)). Version 3 met
part 2, but lost long falls. So this part is an answer to a known result, not a rule made blind. Part 2 and the results of versions 1 to 4 stay as they are. No version after version 4 had been made or scored when this was written.

1. **Safety, for every version.** Both must hold:
   - **On fresh invented traces** (`scripts/safety_traces.py`): 600 one-hour traces with one fall over 3 minutes each, in equal parts 3 to 5, 5 to 10 and 10 to 20 minutes long, and not recovered before the end; clean, noisy, with gaps, and hard.
     A long fall is found when a fall is shown there as over 3 minutes and at least half of the longer one is shared. The version finds no more than 2 percentage points fewer than the present code, overall and in each group: 3 to 5 minutes, 5 to 10 minutes, over 5 minutes,
     over 10 minutes, not recovered. Falls with signal in half of their time or less are not counted.
   - **On the 149 saved recordings:** no "Look at first" alert for a fall over 5 minutes, or for one over 3 minutes not recovered at the end, is lost. Lost: no alert for a fall is left in "Look at first" at an overlapping time.
2. **A rises-only version** keeps the baseline and the falls of the present code, to the last digit. It passes if it is safe and
   - its held-out F1 for accelerations is higher, and the 95% interval of the paired difference (bootstrap by recording, as in part 2) is entirely above zero;
   - it invents no more accelerations per hour than the present code on the invented traces: the 250 of accuracy_rules.md with new seeds, and the 800 of this part, which have no true acceleration.
3. **A new-baseline version** passes if it meets part 2 in full, is safe, and still follows a real slow change. For that: 200 invented traces whose baseline moves by 10 to 25 bpm within 5 to 20 minutes and stays there. The line is within 5 bpm of
   the true one for no more than 2 percentage points less of the time than now, for changes down and for changes up, and no more falls over 3 minutes are shown there than now. This last condition was not asked for by the owner of the project; it was added with the others.
4. **Seeds.** 20270201 while versions are made, 20270202 for the final check. The final check, with the saved recordings, is run once for each version, after its settings are frozen.
5. **Settings.** A list of settings can be shortened before the experts' marks are used, by the results on the development seeds. That is written down first. The choice among the rest is that of part 2.
6. At most three more versions (5, 6 and 7). Then no more, whatever the result.
