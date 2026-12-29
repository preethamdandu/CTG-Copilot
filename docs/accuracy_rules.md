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
