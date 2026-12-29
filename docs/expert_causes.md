# Why the site and the experts differ

Written on 2026-12-29, before any new version was written. Research only, not for clinical use. The numbers come from `scripts/expert_causes.py` ([expert_causes.json](expert_causes.json)),
on the 66 recordings of [expert_check_rules.md](expert_check_rules.md). Nothing was changed on the site.

**How a cause was found.** The same rules for falls and accelerations were run again on the experts' own baseline. An error that goes away then comes from the baseline. The rest is
sorted by the heart rate and by the experts' marks at that place. Each event is counted once, under the first cause that fits, in the order used in the code.

## The 52 long falls that match no long fall of the experts

| Cause | Falls |
| --- | --- |
| baseline too high | 41 |
| falls joined | 6 |
| matched or left out elsewhere | 3 |
| one shorter fall of the experts | 2 |

"Matched or left out elsewhere": the experts have a long fall there, but it is already paired or was left out by the rules of the check. Inside the 52, the experts marked two or more falls in 27, one in 13 and none in 12.
So most of these are several falls that look like one, because the rate between them stays under a baseline that is too high. Missing signal lies inside only 6 of the 52, and is the first cause of none.

## The 342 missed accelerations

| Cause | Accelerations |
| --- | --- |
| 15 bpm for under 15 seconds | 233 |
| baseline too high | 91 |
| under 15 bpm | 14 |
| other | 3 |
| baseline too low | 1 |

The largest group is the length rule. The site counts only the time at 15 bpm or more above the baseline, on the raw signal, so one short dip ends the acceleration. Of the 233, 137 do reach 15 bpm on the 3-second
curve and stay over 5 bpm for 15 seconds, 44 are over 15 bpm for 15 seconds in all but with interruptions, and 52 are smaller than that. For falls, the site already measures from leaving the baseline to the return. Missing signal is the cause of none.

## The baseline

- It is not too high in general: it is above the experts' line for 49.3% of the time. It is over 5 bpm above for 14.0% and over 5 bpm below for 13.2%.
- It is **too flat**. Its middle standard deviation within a recording is 3.1 bpm, that of the experts 7.4 bpm. So where the rate goes down for some minutes, the experts' line follows and ours stays high.
- With the experts' baseline, the present rules would give F1 0.816 for falls (now 0.708) and 0.603 for accelerations (now 0.465), and 33 long falls matched with 13 unmatched (now 28 and 52). This is no version, because it uses the answers. It shows what
  a better baseline alone could give at most, about.
