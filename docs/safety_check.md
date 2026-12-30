# Versions 5 to 7 under the safety rules

Written on 2026-12-29. Research only, not for clinical use. The rules are [part 3 of expert_check_rules.md](expert_check_rules.md), added after versions 1 to 4. The versions are described in [expert_versions.md](expert_versions.md).
Each version was frozen, then checked once, with seed 20270202 and on the 149 saved recordings (`scripts/safety_check.py`, [safety_check.json](safety_check.json)). Nothing was tuned to these results.

**Result: only version 5, rises only, passes.** It is in `viewer/rises.py`, **switched off**. Versions 6 and 7 fail, and no more versions are tried.

| Condition | Version 5, rises only | Version 6, protected baseline | Version 7, hold ends half of the way back |
| --- | --- | --- | --- |
| MADI lower, interval below zero | not asked | FAIL: 12.27%, +0.57 (−1.49 to +5.73) | FAIL: 9.86%, −1.84 (−2.96 to +0.88) |
| F1 for falls not lower | not asked | FAIL: 0.640, now 0.708 | FAIL: 0.701, now 0.708 |
| F1 for accelerations not lower | not asked | pass: 0.509, now 0.465 | pass: 0.552, now 0.465 |
| At least 28 long falls matched | not asked | pass: 31 | pass: 36 |
| Fewer than 52 long falls unmatched | not asked | FAIL: 84 | FAIL: 76 |
| F1 for accelerations higher, interval above zero | pass: 0.616, +0.151 (+0.097 to +0.212) | not asked | not asked |
| Baseline and falls the same in every recording | pass: 149 of 149 | not asked | not asked |
| Accelerations invented per hour not more | pass | not asked | not asked |
| Long falls found, all | pass | pass | pass |
| Long falls found, 3 to 5 minutes | pass | pass | pass |
| Long falls found, 5 to 10 minutes | pass | pass | FAIL |
| Long falls found, over 5 minutes | pass | pass | pass |
| Long falls found, over 10 minutes | pass | pass | pass |
| Long falls found, not recovered | pass | pass | pass |
| A slow change is followed | not asked | pass | pass |
| No long fall lost in "Look at first" | pass | FAIL: 2 recordings lose one | FAIL: 20 recordings lose one |
| **All together** | **pass** | **FAIL** | **FAIL** |

- **Version 6 is close to safe, but further from the experts.** It finds 434 of 593 invented long falls (now 392). But on the 66 real recordings it marks 84 long falls that the experts do not have, now 52. The experts' own baseline goes down with many long low stretches.
- **Version 7 is closer to the experts than version 6, and less safe:** 20 recordings lose a "Look at first" alert.
- So a baseline that suits these experts and one that keeps every long fall in view pull in opposite directions. None of versions 1 to 7 does both.

## What version 5 would change on the screen

In the 149 recordings ([rises_change.json](rises_change.json)), the baseline, every fall and every alert stay the same.

- Accelerations marked: 438 now, 806 then. Recordings with none: 49 now, 21 then. There are no expert marks here, so this does not say which count is right. More accelerations can make a trace look more reassuring.
- **Shallow falls** of 10 to 15 bpm: 11 now, 11 then, the same ones. See the safety change below.
- The variability of the hour changes in 99 recordings, by 3.8 bpm at most, because accelerations are left out of it. No variability alert changes.

**A safety change made after seeing the results, 2026-12-30.** Shallow falls are marked only when the hour has no acceleration. With its own accelerations, version 5 showed 7 of the 11 shallow falls: those in 1021, 1077, 1395 and 1437 were gone. They give no alert of their own, and the rules
count only falls of 15 bpm or more, so the check above did not see it. Now version 5 decides these marks with the present accelerations, as the present code does. All 11 stay, in 149 of 149 recordings the same. Its accelerations are those that were scored in all 149, and the baseline, the
falls of 15 bpm or more and all alerts are the present ones. No setting changed. The scores and the invented traces above do not count shallow falls, so they stay as they are. In the code this is two changed lines of a copy of `viewer/hour.py` (`SHALLOW_AS_NOW` in `viewer/rises.py`).

Version 5 was designed after seeing results on the 66 recordings, so only the later blind test is independent proof.

## Invented traces, final seeds

| Measure | Present | Version 5 | Version 6 | Version 7 |
| --- | --- | --- | --- | --- |
| Long falls found, all | 392 of 593 (66.1%) | 392 of 593 (66.1%) | 434 of 593 (73.2%) | 433 of 593 (73.0%) |
| Long falls found, 3 to 5 minutes | 143 of 162 (88.3%) | 143 of 162 (88.3%) | 140 of 162 (86.4%) | 140 of 162 (86.4%) |
| Long falls found, 5 to 10 minutes | 167 of 188 (88.8%) | 167 of 188 (88.8%) | 164 of 188 (87.2%) | 162 of 188 (86.2%) |
| Long falls found, over 5 minutes | 249 of 431 (57.8%) | 249 of 431 (57.8%) | 294 of 431 (68.2%) | 293 of 431 (68.0%) |
| Long falls found, over 10 minutes | 82 of 243 (33.7%) | 82 of 243 (33.7%) | 130 of 243 (53.5%) | 131 of 243 (53.9%) |
| Long falls found, not recovered | 67 of 150 (44.7%) | 67 of 150 (44.7%) | 99 of 150 (66.0%) | 98 of 150 (65.3%) |
| Baseline within 5 bpm, change down | 96.8% | 96.8% | 99.9% | 100.0% |
| Baseline within 5 bpm, change up | 96.8% | 96.8% | 100.0% | 100.0% |
| False long falls when the baseline changes | 0 | 0 | 0 | 0 |
| Accelerations found | 301 of 372 | 366 of 372 | 363 of 372 | 366 of 372 |
| Accelerations invented | 127 | 77 | 45 | 38 |
| Accelerations invented per hour | 0.122 | 0.074 | 0.043 | 0.036 |

The present code itself finds only 82 of 243 falls over 10 minutes and 67 of 150 not recovered ones, because it takes a rate that stays low long enough as a new baseline. The rule compares with the present code, so it does not ask for more.

## Recordings with each alert

In brackets: recordings that lose it, and that gain it. Recordings with an alert in "Look at first": 39 now; version 5: 39; version 6: 54; version 7: 30. Recordings that gain a "Look at first" alert: version 5: 0; version 6: 21; version 7: 13.

| Alert | Now | Version 5 | Version 6 | Version 7 |
| --- | --- | --- | --- | --- |
| Fall over 5 minutes | 31 | 31 (−0, +0) | 47 (−1, +17) | 26 (−15, +10) |
| Fall over 3 minutes | 50 | 50 (−0, +0) | 59 (−6, +15) | 46 (−16, +12) |
| Slow rate | 0 | 0 (−0, +0) | 0 (−0, +0) | 1 (−0, +1) |
| Fast rate | 17 | 17 (−0, +0) | 29 (−0, +12) | 28 (−0, +11) |
| Falls close together | 71 | 71 (−0, +0) | 80 (−5, +14) | 75 (−7, +11) |
| Fall just under 3 minutes | 26 | 26 (−0, +0) | 31 (−8, +13) | 36 (−7, +17) |
| Last fall not recovered | 30 | 30 (−0, +0) | 32 (−8, +10) | 24 (−10, +4) |
| Repeated falls | 62 | 62 (−0, +0) | 58 (−9, +5) | 56 (−8, +2) |
| Low variability inside a fall | 0 | 0 (−0, +0) | 2 (−0, +2) | 0 (−0, +0) |
| Variability under 5 bpm, over 50 minutes | 0 | 0 (−0, +0) | 0 (−0, +0) | 0 (−0, +0) |
| Variability under 5 bpm, 30 to 50 minutes | 2 | 2 (−0, +0) | 2 (−0, +0) | 2 (−0, +0) |
| Variability under 5 bpm in every part | 2 | 2 (−0, +0) | 2 (−0, +0) | 2 (−0, +0) |
| High variability | 0 | 0 (−0, +0) | 0 (−0, +0) | 0 (−0, +0) |
| Many contractions | 13 | 13 (−0, +0) | 13 (−0, +0) | 13 (−0, +0) |
| Missing signal | 64 | 64 (−0, +0) | 64 (−0, +0) | 64 (−0, +0) |

## Every "Look at first" alert that would be lost

| Version | Recording | Alert now | What the version shows there |
| --- | --- | --- | --- |
| 6 | 1211 | Fall over 5 minutes, 628 s, −20 to −10 min | 4 falls there, the longest 206 s; baseline there 133, now 118 bpm |
| 6 | 1022 | Fall over 3 minutes, 226 s, −4 to 0 min | 2 falls there, the longest 141 s; baseline there 136, now 123 bpm |
| 7 | 1165 | Fall over 5 minutes, 923 s, −15 to 0 min | 5 falls there, the longest 192 s; baseline there 148, now 119 bpm |
| 7 | 1014 | Fall over 5 minutes, 435 s, −37 to −29 min | 2 falls there, the longest 236 s; baseline there 148, now 137 bpm |
| 7 | 1022 | Fall over 3 minutes, 226 s, −4 to 0 min | 2 falls there, the longest 111 s; baseline there 136, now 121 bpm |
| 7 | 1036 | Fall over 5 minutes, 557 s, −11 to −2 min | 3 falls there, the longest 294 s; baseline there 169, now 144 bpm |
| 7 | 1042 | Fall over 5 minutes, 326 s, −5 to 0 min | 2 falls there, the longest 76 s; baseline there 160, now 124 bpm |
| 7 | 1042 | Fall over 5 minutes, 305 s, −43 to −38 min | 3 falls there, the longest 137 s; baseline there 158, now 152 bpm |
| 7 | 1066 | Fall over 5 minutes, 428 s, −11 to −4 min | 2 falls there, the longest 53 s; baseline there 127, now 112 bpm |
| 7 | 1066 | Fall over 5 minutes, 349 s, −20 to −14 min | 2 falls there, the longest 175 s; baseline there 127, now 118 bpm |
| 7 | 1089 | Fall over 5 minutes, 707 s, −44 to −32 min | 4 falls there, the longest 192 s; baseline there 138, now 127 bpm |
| 7 | 1099 | Fall over 3 minutes, 244 s, −4 to 0 min | one fall of 96 s; baseline there 138, now 124 bpm |
| 7 | 1181 | Fall over 5 minutes, 351 s, −18 to −12 min | no fall there; baseline there 141, now 92 bpm |
| 7 | 1191 | Fall over 3 minutes, 272 s, −5 to 0 min | 2 falls there, the longest 202 s; baseline there 130, now 126 bpm |
| 7 | 1193 | Fall over 3 minutes, 196 s, −3 to 0 min | one fall of 179 s; baseline there 142, now 140 bpm |
| 7 | 1298 | Fall over 3 minutes, 286 s, −5 to 0 min | one fall of 171 s; baseline there 146, now 137 bpm |
| 7 | 1345 | Fall over 5 minutes, 402 s, −30 to −23 min | 3 falls there, the longest 113 s; baseline there 163, now 153 bpm |
| 7 | 1361 | Fall over 5 minutes, 321 s, −17 to −12 min | 2 falls there, the longest 225 s; baseline there 133, now 130 bpm |
| 7 | 1394 | Fall over 5 minutes, 308 s, −60 to −55 min | one fall of 150 s; baseline there 158, now 132 bpm |
| 7 | 1395 | Fall over 5 minutes, 494 s, −16 to −8 min | 3 falls there, the longest 156 s; baseline there 129, now 105 bpm |
| 7 | 1420 | Fall over 5 minutes, 654 s, −21 to −10 min | 4 falls there, the longest 200 s; baseline there 158, now 145 bpm |
| 7 | 1420 | Fall over 5 minutes, 350 s, −6 to 0 min | 3 falls there, the longest 73 s; baseline there 158, now 138 bpm |
| 7 | 1454 | Fall over 5 minutes, 381 s, −31 to −24 min | 2 falls there, the longest 121 s; baseline there 135, now 124 bpm |
| 7 | 1457 | Fall over 5 minutes, 350 s, −17 to −11 min | 3 falls there, the longest 172 s; baseline there 140, now 136 bpm |
| 7 | 2007 | Fall over 5 minutes, 948 s, −38 to −22 min | 6 falls there, the longest 129 s; baseline there 165, now 138 bpm |

## The 21 recordings where version 3 lost an alert

**This is one reading by the AI assistant that wrote the code, not by a clinician, and not proof.** It looked at the trace of the last hour with both lines, knew which line was which, and no expert marks of falls exist for these recordings. Nothing was tuned to it; versions 5 to 7 were already frozen and checked.

More believable at the place of the lost alert: **the present baseline in 11, version 3 in 2, unclear in 8.**

| Recording | More believable | Why |
| --- | --- | --- |
| 1022 | present | The rate still comes back to 135 to 150 until the last minutes |
| 1028 | present | Version 3 lies at 87 bpm, inside the fall |
| 1042 | present | Version 3 sinks into the fall at the end. At −43 min the two lines are the same |
| 1066 | unclear | The rate stays near 105 for minutes, but it was and is again near 130 |
| 1089 | present | Version 3 lies at 94 bpm, inside the falls. In the first 10 minutes, version 3 fits better |
| 1099 | unclear | Little steady signal in the last 10 minutes, then about 125 |
| 1127 | present | Version 3 goes down to about 97 bpm, inside the fall |
| 1165 | unclear | 15 minutes that never settle, with peaks near 145 |
| 1181 | unclear | Too much signal is missing |
| 1191 | unclear | The two lines are almost the same. The rules for falls make the difference |
| 1198 | present | Version 3 lies at 68 bpm, inside the fall |
| 1211 | present | The rate comes back to 130 to 140 after it |
| 1298 | present | A clear fall that comes back to about 140 |
| 1394 | unclear | The two lines are almost the same in this part |
| 1395 | present | A slow recovery to 125 to 130 |
| 1420 | version 3 | Between the falls the rate settles near 145 to 150, under the present line |
| 1454 | version 3 | A steady level near 120 to 125 for several minutes |
| 1484 | unclear | A level near 120 for 9 minutes, then back to 142 |
| 1488 | present | A sudden drop to 102 bpm, with later peaks at 130 to 150 |
| 2030 | unclear | The start of the fall is not in the hour |
| 2045 | present | Version 3 lies at 74 bpm, inside the fall |
