# How the display measurements are tested

Research only, not for clinical use.

Written on 2026-12-29, before the test was run. The invented traces are made by `scripts/invented_traces.py`,
which does not use the measuring code. They are scored by `scripts/measure_accuracy.py`. No rule of
[display_rules.md](display_rules.md) was changed to fit the result. If anything here changes after the
first run, it is listed at the end.

Invented traces are easier than real ones: their falls have tidy shapes, the baseline is known and the
noise is simple. So the result is a best case. It says nothing about clinical use.

## The traces

Four sets of 50 one-hour traces, 4 points per second. The random numbers start from fixed seeds.

| Set | Noise | Contraction signal | Missing heart rate |
| --- | --- | --- | --- |
| Clean | variability only | smooth | none |
| Noisy | more beat noise, short spikes | noisy, drifting resting tone | none |
| Gaps | as noisy | as noisy | 5 to 20% in gaps of 5 to 120 seconds |
| Hard | as gaps, with baseline steps and small dips | weak contractions, some merged | 10 to 30%, and 10% of the contraction signal |

- **Baseline:** 115 to 155 bpm with a slow drift of up to 5 bpm. In the hard set, half of the traces
  step by 15 to 25 bpm once, between minutes 20 and 40.
- **Variability:** three slow waves and beat noise, 6 to 18 bpm wide in total.
- **Contractions:** every 2 to 5 minutes, 50 to 110 seconds long, bell-shaped.
- **Falls:** with about 40% of the contractions, 20 to 60 bpm deep. A third each: variable (reaches its
  lowest point in under 30 seconds), early (slow, lowest at the peak of the contraction) and late (slow,
  lowest 25 to 50 seconds after the peak). One trace in four has one more fall of 200 to 420 seconds.
- **Accelerations:** 0 to 8, 18 to 35 bpm high, 20 to 60 seconds long, away from falls.
- **Small dips and rises,** 6 to 11 bpm, are added in the noisy sets. They are not events.

## What counts as true

The true curve is the trace without variability, noise and gaps. A true fall or acceleration is a part
where that curve is 15 bpm or more from the true baseline for 15 seconds or longer. A true contraction is
the part of a bell above 30% of its own height. An event is left out of the count when half or more of it
lies in missing signal: nobody could see it.

## Scoring

1. **Found:** a marked event and a true event of the same sort are a pair when the time they share is at
   least half of the shorter one. Each event can be in one pair only. The pairs with the most shared time
   are taken first.
2. **Missed:** a true event without a pair. **Invented:** a marked event without a pair. Two falls that the
   code joins are therefore one found and one missed. Marks that lie half or more in missing signal are
   counted as invented like any other.
3. Contractions are scored only in 10-minute columns in which the code gives a count. The number of columns
   where it says "cannot separate contractions" is given beside the result.
4. **Length:** for the pairs, the middle value of the size of the difference in length, in seconds.
5. **Type of fall:** the site no longer names it. The old rule is kept in `scripts/measure_accuracy.py`
   only to show why. For the pairs, how often variable, early, late and prolonged agree. "Type not clear" is
   not counted as right.
6. **Baseline:** every 10 seconds where the line is drawn, the difference from the true baseline: the middle
   value of its size, and the share within 5 bpm.
7. Variability is not scored. The site gives an estimate of its own kind, so there is no single true value.
8. All sets are reported, the weakest too.

## Added when the type of a fall was removed (2026-12-29)

Written before these were run.

- **Timing:** for pairs whose true fall is early or late, the difference between the site's time from the
  contraction's peak to the lowest point and the true one: the middle value of its size, the share within 15
  seconds, and how many say "timing not clear". The true lowest point is the lowest of the invented curve
  and the true peak is the nearest middle of a contraction. Variable and prolonged falls have a flat bottom
  in these traces, so they have no single lowest point and are left out.
- **Near missing signal:** how many found and how many invented falls carry the mark. This rule was chosen
  after seeing that all invented falls in these sets touch a gap, so it is not an independent test.

# The second test (2026-12-29)

Everything above describes the first test. Its results are kept in [accuracy_first.json](accuracy_first.json). This part was
written before the second test was run, and after all display rules were frozen (commit `1f4ef37`).

## Why the test changed

- **What counted as a true fall came from the code's own rule** (15 bpm below the baseline), so quick deep falls that
  the code missed were not counted as missed. Now an event is true from where it was built to start to where it was built to end.
- **The match was easy:** half of the shorter event. A mark ten times too short still counted as found. Now the shared time
  must be at least half of the longer one.
- **Short deep falls, shallow falls and low variability were not in the traces.** Now they are.
- The mark "near missing signal" was chosen after seeing the first traces. Now it is scored on new ones.

## The traces

As in the first test, with these changes:

- **New random seeds**, never used before this test. The first test used other ones.
- **Five sets of 50.** The four sets, and a set "low": variability 1.5 to 4.5 bpm wide for the whole hour in half of the traces, and
  for the first 35 to 50 minutes in the others, with 8 to 18 bpm after that. No accelerations. No gaps. A drifting, noisy contraction signal.
- **Falls** come with about half of the contractions, a quarter each: quick (as "variable" above), slow at the peak, slow after the
  peak, and **short and deep**: 30 to 60 bpm deep, 4 to 9 seconds down, 0 to 6 at the bottom and 6 to 14 back.
- In the low set, while variability is low, half of the falls are **shallow**: 11 to 14 bpm deep, 40 to 80 seconds long.
- Falls may be 30 seconds apart. Before, it was a minute.
- The width of the variability is the full height of its slow waves. The site's estimate reads lower, because it takes the 10th to 90th percentile.

## What counts as true

- **Fall:** every fall that was built 15 seconds or longer in total, from its first to its last moment away from the baseline. All are built 20 bpm or
  deeper, except the shallow ones. Small dips of 6 to 11 bpm in the noisy sets are not events.
- **Acceleration and contraction:** also from the first to the last moment as built. The code measures both only above a line, so
  its lengths must come out shorter. That is part of what is tested.
- An event is left out when half or more of it lies in missing signal, as before.
- **Low variability:** the minutes with a built width below 5 bpm.

## Scoring

1. **Found:** the shared time is at least half of the **longer** event. Each event is in one pair only, the most shared time first.
2. **Missed and invented** as before. A fall and a shallow fall count alike here. The number found is also given for each kind of fall.
3. **Length:** for the pairs, the middle size of the error, and the middle error with its sign: below zero means too short.
4. **Timing** (slow falls), **baseline** and **near missing signal** as before, the last one as the share of found and of invented falls with the mark.
5. **Low variability:** in how many traces of the low set the site gives any alert for low variability over the hour, in how many of
   these the FIGO or NICE label fits the built length (over 50 minutes, or 30 to 50), and in how many traces of the other sets it gives
   such an alert although the built variability is never below 6 bpm.
6. **Once.** The rules were frozen first, the test is run once on these seeds, and no display rule changes after it. The results file holds the
   checksums of the measuring code, and a test compares them.

## Note after the results (2026-12-29)

The results above did not change. In the clean set, 13 of 50 traces got an alert for low variability although their built variability was 6 bpm or more. These
false alerts come mainly from the estimate itself on traces built near the 5 bpm limit: it takes the 10th to 90th percentile, so it reads lower than the full
height that was built. On the site's 149 recordings, the estimate of a minute is 0.59 of the full height (the middle value of 5,490 minutes; the middle half is
0.50 to 0.67), by `scripts/variability_share.py`. The rule stays as it is until clinicians' variability answers from the study can be compared with it. The pages now
say that the estimate reads low.
