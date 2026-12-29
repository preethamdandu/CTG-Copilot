# The site's readings against human experts

Written on 2026-12-29. Research only, not for clinical use.

## Part 1. How the check is scored

**Data.** The FHRMA dataset of Boudet and others, https://github.com/utsb-fmm/FHRMA at commit `407a279` (GPL-3.0), with baseline, accelerations and
decelerations marked by an expert consensus. Only the 66 files in `FHRMAdataset/traindata` have expert marks. They were released for building
methods, and come from one hospital group. The files in `testdata` are for a later blind test: `scripts/expert_check.py` refuses to read them. The dataset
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
