# When following the last winner hurts

*Post-competition note · P3 · synthetic example*

A model and a constant sizing rule get the same total score over twelve
periods. Can a controller do better by choosing the winner of the last
period? The ordering alone can change the answer.

Start with the constant rule. After each period, score **both** rules,
including the one that was idle. Assume those scores are available before
the next decision. Use the model next time only if it just won. The model
has six periods worth +160 points relative to the constant rule and six
worth −160. Fix the first period positive and the last negative.

| Order of the model's relative scores | Model used | Controller vs. constant |
|---|---:|---:|
| `++++++------` | 6 times | +640 |
| `+-+-+-+-+-+-` | 6 times | −960 |

Every positive period selects the model exactly once. If the sign changes
from positive to negative `k` times, then `k` selections lose and `6 − k`
win. The total difference is `160 × (6 − 2k)`. A path with `k` positive
runs also has `k` negative runs. Splitting each set of six into those
runs gives `C(5, k − 1)²` paths.

Across **all 252** admissible orders, 26 improve, 100 tie and 126 worsen.
Giving each order equal weight produces a mean of −160 points. The two
rows above are the extremes. These counts depend on the constructed paths
and the endpoint conditions. They are not market frequencies.

## Reproduce the count

Run this standalone Python snippet with the standard library.

```python
from collections import Counter
from itertools import combinations

totals = Counter()
for positive in combinations(range(1, 11), 5):
    scores = [160] + [160 if i in positive else -160 for i in range(1, 11)] + [-160]
    use_model = False
    gain = 0
    for score in scores:
        if use_model:
            gain += score
        use_model = score > 0
    totals[gain] += 1

print(sorted(totals.items()))
# [(-960, 1), (-640, 25), (-320, 100), (0, 100), (320, 25), (640, 1)]
print(sum(g * n for g, n in totals.items()) / sum(totals.values()))
# -160.0
```

## What the controller needs

A controller can keep scoring a rule while idle only if the necessary
feedback is observable. In a market, a skipped order may leave its fill
and subsequent economics unknown. The example isolates timing under
full feedback. The points are synthetic scores and say nothing about
executable profit. This rule was developed after the competition and
is separate from [V47's settled-trade feedback](../verification/README.md).
