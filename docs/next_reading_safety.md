# Safety check of version 3

Written on 2026-12-29. Research only, not for clinical use. Version 3 ([expert_versions.md](expert_versions.md)) is in `viewer/next_reading.py`, **switched off**. It was frozen before this check, and nothing was tuned to
the results. Numbers: `scripts/next_reading_safety.py`, [next_reading_safety.json](next_reading_safety.json).

**Result: version 3 meets the rule against the experts, but it should not be switched on.** Its baseline goes down with a long fall, so the fall is shown shorter, as several, or not at all.

- On new invented traces it finds 16 of 61 falls over 3 minutes. The present version finds 60 of 61.
- Of the 149 saved recordings, 21 would lose an alert in "Look at first", and 18 of these would have none left there. 7 would gain one. Recordings with such an alert: 39 now, 24 then.
- In 6 of the 25 lost alerts, the new baseline inside the fall is under 100 bpm. That is the fall itself, not a baseline.
- The rule did not show this. It counts how many long falls match those of the experts, and there are only 44 in the 66 recordings. A next rule should also ask that long falls are not lost on invented traces and in "Look at first".

There are no expert marks for falls in the saved recordings, so this check says what would change, not which version is right in each recording.

## Every lost alert of "Look at first"

Lost: no alert for the same finding (fall, slow rate or low variability) is left in "Look at first" at an overlapping time. The cause comes from running the present version with only the new baseline, and with only the new rules for falls and accelerations.
"Each of the two alone" means that either change is enough.

| Recording | Alert now | Lost through | What version 3 shows there | Another alert left in "Look at first" |
| --- | --- | --- | --- | --- |
| 1127 | Fall over 5 minutes, 353 s, −6 to 0 min | new baseline | 2 falls there, the longest 288 s; baseline there 146, now 144 bpm | no |
| 1211 | Fall over 5 minutes, 628 s, −20 to −10 min | each of the two alone | 4 falls there, the longest 206 s; baseline there 133, now 123 bpm | no |
| 1488 | Fall over 5 minutes, 426 s, −16 to −9 min | new baseline | no fall there; baseline there 131, now 102 bpm | no |
| 1165 | Fall over 5 minutes, 923 s, −15 to 0 min | new baseline | 6 falls there, the longest 292 s; baseline there 148, now 122 bpm | no |
| 1022 | Fall over 3 minutes, 226 s, −4 to 0 min | each of the two alone | 2 falls there, the longest 111 s; baseline there 136, now 117 bpm | no |
| 1028 | Fall over 5 minutes, 500 s, −13 to −5 min | new baseline | one fall of 138 s; baseline there 153, now 87 bpm | no |
| 1028 | Fall over 5 minutes, 334 s, −31 to −26 min | new baseline | 2 falls there, the longest 216 s; baseline there 154, now 149 bpm | no |
| 1042 | Fall over 5 minutes, 326 s, −5 to 0 min | new baseline | 2 falls there, the longest 76 s; baseline there 160, now 125 bpm | no |
| 1042 | Fall over 5 minutes, 305 s, −43 to −38 min | new rules for falls and accelerations | 2 falls there, the longest 273 s; baseline there 158, now 158 bpm | no |
| 1066 | Fall over 5 minutes, 428 s, −11 to −4 min | new baseline | no fall there; baseline there 127, now 107 bpm | no |
| 1066 | Fall over 5 minutes, 349 s, −20 to −14 min | new baseline | 2 falls there, the longest 93 s; baseline there 127, now 112 bpm | no |
| 1089 | Fall over 5 minutes, 707 s, −44 to −32 min | new baseline | 3 falls there, the longest 170 s; baseline there 138, now 94 bpm | yes |
| 1099 | Fall over 3 minutes, 244 s, −4 to 0 min | new baseline | one fall of 95 s; baseline there 138, now 124 bpm | no |
| 1181 | Fall over 5 minutes, 351 s, −18 to −12 min | each of the two alone | one fall of 67 s; baseline there 141, now 94 bpm | yes |
| 1191 | Fall over 3 minutes, 272 s, −5 to 0 min | new rules for falls and accelerations | 2 falls there, the longest 210 s; baseline there 130, now 127 bpm | no |
| 1198 | Fall over 5 minutes, 369 s, −6 to 0 min | new baseline | one fall of 112 s; baseline there 155, now 68 bpm | no |
| 1298 | Fall over 3 minutes, 286 s, −5 to 0 min | each of the two alone | one fall of 171 s; baseline there 146, now 144 bpm | no |
| 1394 | Fall over 5 minutes, 308 s, −60 to −55 min | new baseline | 2 falls there, the longest 197 s; baseline there 158, now 156 bpm | no |
| 1395 | Fall over 5 minutes, 494 s, −16 to −8 min | new baseline | 3 falls there, the longest 223 s; baseline there 129, now 122 bpm | no |
| 1420 | Fall over 5 minutes, 654 s, −21 to −10 min | new baseline | 4 falls there, the longest 227 s; baseline there 158, now 146 bpm | no |
| 1420 | Fall over 5 minutes, 350 s, −6 to 0 min | new baseline | 3 falls there, the longest 88 s; baseline there 158, now 138 bpm | no |
| 1454 | Fall over 5 minutes, 381 s, −31 to −24 min | new baseline | 2 falls there, the longest 121 s; baseline there 135, now 126 bpm | no |
| 1484 | Fall over 5 minutes, 516 s, −15 to −6 min | new baseline | 3 falls there, the longest 141 s; baseline there 141, now 120 bpm | no |
| 2030 | Fall over 5 minutes, 691 s, −58 to −47 min | new baseline | 4 falls there, the longest 105 s; baseline there 132, now 99 bpm | no |
| 2045 | Fall over 5 minutes, 486 s, −10 to −2 min | new baseline | one fall of 71 s; baseline there 122, now 74 bpm | yes |

## Recordings with each alert

| Alert | Now | Version 3 | Recordings that lose it | Recordings that gain it |
| --- | --- | --- | --- | --- |
| Fall over 5 minutes | 31 | 16 | 17 | 2 |
| Fall over 3 minutes | 50 | 39 | 18 | 7 |
| Slow rate | 0 | 3 | 0 | 3 |
| Fast rate | 17 | 25 | 0 | 8 |
| Falls close together | 71 | 61 | 14 | 4 |
| Fall just under 3 minutes | 26 | 26 | 9 | 9 |
| Last fall not recovered | 30 | 26 | 10 | 6 |
| Repeated falls | 62 | 52 | 12 | 2 |
| Low variability inside a fall | 0 | 0 | 0 | 0 |
| Variability under 5 bpm, over 50 minutes | 0 | 0 | 0 | 0 |
| Variability under 5 bpm, 30 to 50 minutes | 2 | 2 | 0 | 0 |
| Variability under 5 bpm in every part | 2 | 2 | 0 | 0 |
| High variability | 0 | 0 | 0 | 0 |
| Many contractions | 13 | 13 | 0 | 0 |
| Missing signal | 64 | 64 | 0 | 0 |

A fall can change from one kind to another, for example from over 5 minutes to over 3 minutes.

## New invented traces

250 traces with seed 20270103, used here for the first time, for both versions. Scored as in [accuracy_rules.md](accuracy_rules.md).

| Set, measure | Present | Version 3 |
| --- | --- | --- |
| Clean, falls found | 345 of 369 | 332 of 369 |
| Clean, falls invented | 0 | 0 |
| Clean, falls over 3 minutes found | 15 of 15 | 3 of 15 |
| Clean, accelerations found | 98 of 109 | 108 of 109 |
| Clean, accelerations invented | 9 | 2 |
| Clean, baseline within 5 bpm | 100% | 97% |
| Clean, traces with a low variability alert | 8 of 50 | 8 of 50 |
| Noisy, falls found | 376 of 399 | 364 of 399 |
| Noisy, falls invented | 5 | 0 |
| Noisy, falls over 3 minutes found | 13 of 13 | 4 of 13 |
| Noisy, accelerations found | 85 of 101 | 101 of 101 |
| Noisy, accelerations invented | 5 | 5 |
| Noisy, baseline within 5 bpm | 100% | 98% |
| Noisy, traces with a low variability alert | 0 of 50 | 0 of 50 |
| Gaps, falls found | 331 of 359 | 318 of 359 |
| Gaps, falls invented | 34 | 26 |
| Gaps, falls over 3 minutes found | 15 of 15 | 5 of 15 |
| Gaps, accelerations found | 58 of 76 | 73 of 76 |
| Gaps, accelerations invented | 11 | 10 |
| Gaps, baseline within 5 bpm | 100% | 97% |
| Gaps, traces with a low variability alert | 0 of 50 | 0 of 50 |
| Hard, falls found | 284 of 326 | 275 of 326 |
| Hard, falls invented | 53 | 37 |
| Hard, falls over 3 minutes found | 7 of 8 | 0 of 8 |
| Hard, accelerations found | 53 of 69 | 67 of 69 |
| Hard, accelerations invented | 11 | 20 |
| Hard, baseline within 5 bpm | 99% | 97% |
| Hard, traces with a low variability alert | 0 of 50 | 0 of 50 |
| Low variability, falls found | 350 of 412 | 377 of 412 |
| Low variability, falls invented | 33 | 2 |
| Low variability, falls over 3 minutes found | 10 of 10 | 4 of 10 |
| Low variability, accelerations found | 0 of 0 | 0 of 0 |
| Low variability, accelerations invented | 0 | 0 |
| Low variability, baseline within 5 bpm | 100% | 99% |
| Low variability, traces with a low variability alert | 50 of 50 | 50 of 50 |
