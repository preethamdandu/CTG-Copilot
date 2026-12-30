# Plan of the blind test

Written on 2026-12-30, **before any of the 90 recordings was opened by this project's code**. Research only, not for clinical use.

**Status: run, waiting for scores.** Run once on 2026-12-30, without a crash and without a change to any frozen file. The plan and the checksums were public before it (commit `01d59c0`). The 90 recordings were fetched after that, and equal the git tree of part 6.
All 90 are in both files, and names, lengths, numbers, and starts before ends are valid. Baselines and falls are identical in both files. Nothing else was looked at. The files are not in this repository. Their checksums (SHA-256) are:

```
273a397be2aa0c071d585f320d9435e8538156deeeafcfce7549a9a5ed35eedc  CTGCopilot_present.mat
18db95f29880de1556578ace379a6d6ca11c945d06c399bd66bf18a64a2c2727  CTGCopilot_version5.mat
```

**Decision of the owner of the project, 2026-12-30, before the run.** The check of the export (part 5) gave 0.619 for the accelerations of version 5, not the known 0.616, so the run was stopped before any of the 90 was fetched. The owner accepts the explanation in part 5:

- **0.616 was the wrong target for this check.** It is the cross-validated score, partly made with another setting. The export runs the one frozen version 5, and 0.619 is its score.
- **0.616 stays the published number,** because it is the fair one.
- Using the dataset's public parts of unreliable signal for the 90 (part 4, point 2) is approved.
- No frozen code, setting or checksum changed after the check.

## 1. What is tested

The FHRMA dataset of Boudet and others (https://github.com/utsb-fmm/FHRMA, commit `407a279`) has 90 recordings in `FHRMAdataset/testdata`. The experts' baseline and events for them are not published. The team in Lille, France, scores what others send.

**Two entries, sent together, once:**

| Entry | File | What it is |
| --- | --- | --- |
| Present code | `CTGCopilot_present.mat` | The readings that the site shows now |
| Version 5 | `CTGCopilot_version5.mat` | The same baseline and the same falls, other rules for accelerations: `back` 5 bpm, `high` 5 s, `join` 0 s (`RISES` in `viewer/rises.py`) |

They differ only in the accelerations. So their baseline scores and fall scores must be the same.
[expert_check_rules.md](expert_check_rules.md), part 2, spoke of one frozen version. Two entries are sent because the present code is what version 5 is compared with. No third entry will be sent.

## 2. What is decided with the scores

1. **Version 5 is switched on only if the Lille team's accelerations score is higher for it than for the present code.** Equal is not higher. If they give several scores for accelerations, the F-measure counts.
2. **If they do not score accelerations,** the blind test did not decide it. That is then said on the site, and version 5 stays off until the owner of the project decides.
3. **The scores are published whatever they are,** for both entries, on the Results page and in the README.
4. **Nothing is tuned to them.** No rule or setting of either entry changes because of these scores.
5. A higher score would not show that version 5 is safe or useful in care. It marks more accelerations (806 instead of 438 on 149 other recordings), which can make a trace look more reassuring than it is.

## 3. What was seen before

- **An early download may have fetched some of the 90 files.** On 2026-12-29, the first download command was stopped and its folder deleted. No file of `testdata` was opened, run or plotted.
- **The number of events that published methods marked in `test01` was once seen** in the dataset's analysis files. Those were not expert marks.
- The baseline and the falls are the present code, made without any FHRMA recording. Version 5 was designed after seeing results on the 66 training recordings, and its setting was chosen on them.
- To learn the format and how to send, the text of the dataset's wiki was read before the run. The score tables there were hidden.

## 4. How the 90 are read

1. The same steps as for the 66 (part 1 of [expert_check_rules.md](expert_check_rules.md)): the larger of two heart rates, missing below 50 and above 220, and one-hour windows counted back from the end.
2. **Unreliable signal.** `expertAnalyses.mat` gives, for the 90 as for the 66, the parts where the signal is not reliable. The dataset describes them as public, and its own script gives them to every published method. They are used here in the same way. Of the entries for the 90, only the file name and these parts are used. No baseline and no event is read from that file.
3. **Joining the windows.** An event that ends at the edge between two windows and one of the same kind that begins there become one. Nothing else is joined.
4. **Baseline for every sample.** The site draws none in long gaps. The export has a straight line there between the neighbours.
5. **Format** of `FHRMAdataset/analyses/*_std.mat`: a struct `data` with `baseline` (4 per second, the full recording), `accelerations`, `decelerations` and `filename`. The events are in minutes, **one row for each, with start and end in two columns**. The wiki says "2 x n", but the published files have the rows.
6. **Checked after the run, and nothing else:** the 90 file names, the lengths, valid numbers, and starts before ends. No recording is plotted, no single result is looked at, no number of events is printed, and nothing is compared with published methods.
7. **Once.** `scripts/blind_export.py blind` refuses to run if a frozen file differs from the checksums below, if the plan or a frozen file is not on GitHub, or if an export exists.
8. **If it crashes,** only the crash is fixed. The crash, the change and the new checksums are written down here.
9. The two files stay out of this repository. Their checksums are added to it.

## 5. Check of the export on the 66 training recordings

Export, read back, score. Totals are in [blind_export_check.json](blind_export_check.json).

| Entry | MADI | F1 falls | F1 accelerations | Known results | Same? |
| --- | --- | --- | --- | --- | --- |
| Present code | 11.70% | 0.708 | 0.465 | 11.70%, 0.708, 0.465 | yes |
| Version 5 | 11.70% | 0.708 | 0.619 | 11.70%, 0.708, 0.616 | **no, accelerations** |

**Why 0.619 and not 0.616:**

- **0.616 is not the score of one setting.** It is the held-out score of the cross-validation: each fifth of the recordings was scored with the setting chosen on the other four. Four of the five times this was the frozen setting, once another one (`high` 0 s).
- **The frozen setting on all 66** has 0.620 in the earlier program: 387 pairs, 678 marks, 571 of the experts. This is slightly too kind, because the setting was chosen on the same recordings. 0.616 stays the fair number.
- **The export has 679 marks, one more,** so 0.619. The first window of a recording can begin a part of a second before the first sample. The earlier program lost events that begin there, by an error in how it cuts the signal: 1 acceleration of version 5, and 4 falls of both entries. In the export they begin at 0. The falls are 671 pairs of 1018 marks, before 670 of 1014. F1 is 0.708 both times. The published numbers were not changed.

**Joining the windows causes no difference here.** 6 falls in each entry, and 1 acceleration in version 5, were joined. The check leaves out every event at an edge between two windows, before and after joining. The Lille team will count them. With them, F1 on the 66 is 0.715 for falls, and 0.465 and 0.618 for accelerations.

## 6. Checksums (SHA-256)

All code of this repository that the export runs. The settings are in these files. The same list is in [blind_test_sha256.txt](blind_test_sha256.txt), and a test compares it with the files.

```
1da6b3f491ff1dfedc968d52988faa4c4c36e5e18beac5b418835052edbbbb9b  ctg/__init__.py
34d80b8975758e9a981f4ca16904dcd0350ff5aaa2a5d5df5de07780ea97adcf  ctg/config.py
74e64d81a047633b07c90eaffb9aad9608217ae569cbac63abf0958f65950783  ctg/features.py
c7fd8322a3d17ec1b02575984c2ad187de19f050796cd88824335534c454e506  ctg/figo.py
bf00df2e7988911e7c001607ea5ce803a7ef8e1da5d7afbca6e890bd582ee265  ctg/preprocess.py
c834e25d432dc62edb0850003d545bc78406b49e8d5c9f3c7ce3498bb071da3f  ctg/sealed.py
289a0a7ba5b05425ee91ac24325c5f1a513588c84089892561de67dc1bc0ad1b  ctg/window.py
7a6932d135840b9ec5cd6954623025f495650ea6ba010f98969ddd8a34a25f3a  scripts/blind_export.py
efc79fce87df6d2d140e699fc0c367be6099eea1d9eef0fe543e42efb0517b8d  scripts/expert_check.py
0cfd0eba05444c70d874826d52c0471a63bf9dd3c1ba9afc82e6ea0195d6c5ef  scripts/expert_madi.py
f45a5565edf02418e746469dda9177931553ee209090caea34ce6caccc4636c7  scripts/matching.py
ad0b132bfb558d466f1cc3c7e0e8cc8151976eae976ef171678401d581e8688c  viewer/__init__.py
f7d6c8fc29d799c0cfffed73c91f39f4f210f15c7eb2f868f1996158bab520d3  viewer/display.py
d52fe493233844ad7db3010358ffd13a3f3f1e1336b00923f071bd9579d70ce0  viewer/hour.py
34b76fadbb218cec9b25f7ccb52017e243ad8b6c4a1fc9ae939b4295abeabc26  viewer/measure.py
49882442d8bdc292b0cd89ad69f5c96fa648f1f737931168e87a0d5f8e4b9065  viewer/rises.py
```

- The parts of unreliable signal, from the dataset: `expertAnalyses.mat`, `9f8230e3bc581527569da6812060b3d15c640ad75d028bb3ba90c4af75786fa2`.
- The 90 recordings: git tree `37837d385ed1f93cd1cc507d62025e2d35af8a4f` at commit `407a279` of the dataset.
- Python 3.12.16, numpy 2.5.5, scipy 1.18.1.
