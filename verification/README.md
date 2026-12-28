# Why would V47 accept again after another loss?

A seller offers one binary contract for **48¢**. Both valuations put it at
50¢. The maker accepts, then declines the same terms after a loss settles.
A second loss can make it accept again. The reason is in the denominator
of the counterparty adjustment.

These six checks call the [public V47 extract](../code/line_b_market_maker.py)
with synthetic inputs. Run them from the repository root with Python 3.9+
and no third-party packages.

```sh
python3 -IB verification/test_v47.py
```

Expect `Ran 6 tests` and `OK`. The [test file](test_v47.py) is the entire
harness. It reads the extract locally, checks its SHA-256 against the
[archived version](https://github.com/maoxuwu/akuna-2026-binary-options-market-making/blob/d6f06102ad4cb0c2a8f1bae4ca14e08a6a648a2b/code/line_b_market_maker.py)
after normalizing line endings, and defers type annotations for the missing
framework types. It makes no network requests.

## Check 6 · A loss that restores acceptance

Use the ordinary fill-or-kill (FOK) path. The seller is X. Keep the maker
flat in the quoted contract, with ample cash, 36 return observations and
both special environment flags off. The contract has one AJARAI leg, so the
THERIODIC fallback cannot apply. Spot and strike stay at 100. Both fitted
log drifts are zero, so the value stays at 50¢ as expiry approaches.

The [feedback check](test_v47.py#L173-L216) supplies two past fills from X on *other* contracts, five units of each.
The harness calls `on_trade` directly. It makes no claim that V47 would
have initiated these positions. The first lot costs 24¢ per unit and
expires worthless on day 1. The second settles on day 3. The 48¢ offer
is a decision probe only. No fill is booked on that contract.

Rows 3a–3c come from **three separate runs**. The second position differs
from day 0, leaving 95.00, 98.70 or 98.60 in cash, respectively. Cash
never binds. The settled record for X is identical through day 2.

| What has settled against X? | Units | Cumulative P&L | Minimum edge | Decision at 2¢ |
|---|---:|---:|---:|---|
| Day 0 · Neither lot | 0 | 0.00 | 0.8400¢ | Accept |
| Day 1 · First lot loses 1.20 | 5 | −1.20 | 2.0400¢ | Decline |
| Day 2 · No new settlement | 5 | −1.20 | 2.0400¢ | Decline |
| Day 3a · Bought at 76¢, pays 1 | 10 | 0.00 | 0.8400¢ | Accept |
| Day 3b · Bought at 2¢, pays 0 | 10 | −1.30 | 1.9543¢ | **Accept** |
| Day 3c · Bought at 4¢, pays 0 | 10 | −1.40 | 2.0400¢ | Decline |

The base margin is `0.004 + 0.06 / √36 = 0.014` in dollars per unit.
With cumulative settled P&L `P` in dollars and settled quantity `V`, the
minimum edge in these rows is

```text
0.60 × (0.014 − 0.5 × P / (V + 25))
```

The bounds in the full code are inactive here. On day 1 the loss term uses
`1.20 / 30 = 0.0400`. On day 3b it uses `1.30 / 35 ≈ 0.03714`.
The penalty falls even as the total loss grows. The same offer from Y,
who has no settled trades, passes throughout.

**What changed?** Previously executed trades supplied new information.
Waiting a day with no settlement left the decision unchanged. Accepting
again gives no evidence that market conditions improved or that the rule improved returns.

Follow the [settlement update](../code/line_b_market_maker.py#L555-L577),
[margin](../code/line_b_market_maker.py#L977-L987) and
[acceptance decision](../code/line_b_market_maker.py#L359-L403).
The harness checks the margin and the decision independently. By hand,
substituting 30 for the shrinkage constant 25 would reduce the day 1
hurdle to about 1.87¢ and admit the offer. Editing the archived file
itself would trip the source check before any test runs.

## Checks 1–5 · Rebuild the other results by hand

| Check | Inputs and expected output |
|---|---|
| 1 · Rate tree | Start at 1. At 1, move up with probability 0.4 or stay. At 2, move down with probability 0.3. The probability of ending **at or above** 2 after two steps is `0.6 × 0.4 + 0.4 × 0.7 = 0.52`. |
| 2 · Common shock | Two companies start at 100. Their per-step log drifts are −0.01 and 0. Both have loading 1 on the same sector shock and zero rate exposure. In the log ratio the common shock cancels. Over four steps the mean log ratio is −0.04 and its standard deviation is `√(4 × (0.012² + 0.016²)) = 0.04`. The probability of the first finishing at least as high is `Φ(−1) ≈ 0.158655`. A separate zero-drift, single-leg check gives 0.5. |
| 3 · Buy | Start with 100. Buying 10 at 0.30 locks 3 and leaves 97. A payoff of 1 or 0 leaves 107 or 97. |
| 4 · Sell | Start again with 100. Selling 10 at 0.30 locks 7 and leaves 93. A payoff of 1 or 0 leaves 93 or 103. |
| 5 · Sample length | With no prior trades, compare a 49¢ offer to a 50¢ value. The hurdle is `0.60 × (0.004 + 0.06 / √n)` dollars. At 22 returns it is 1.0075¢, so decline. At 23 it is 0.9907¢, so accept. |

The [pricing checks](test_v47.py#L114-L132) also call
the [unchecked calculation](../code/line_b_market_maker.py#L159-L203)
because a caught exception can return 0.5.
The [cash checks](test_v47.py#L134-L161) move spot across the strike
for both settlement outcomes. They also check the [two-dollar reserve](../code/line_b_market_maker.py#L989-L994)
and advance a second time to catch duplicate credits.
The FOK checks call [`warm_up`](../code/line_b_market_maker.py#L405-L464) on three constant series of length `n + 1`.
These flat series exercise the strategy's variance floor. Both valuations
agree, so these checks leave model disagreement untested.

## What is being verified?

- **Strategy.** The original methods fit the histories, price the options,
  track collateral, settle trades and decide whether to accept each offer.
- **Test fixtures.** The harness supplies identifiers, a rate grid, a
  transition rule, option terms, the terminal payoff convention and a
  position counter. It initializes the underlying state, active contracts,
  cash and position outside the published constructor. These are explicit
  test assumptions. The [organizers' framework](../code/NOTE.md) is absent.
- **Scope.** The examples test a subset of the submitted strategy. They
  do not establish allocation, profitability, unseen performance or a
  reason for the final competition ranking. The unsubmitted prototype A
  and the [later feedback example](../docs/feedback_timing.md) are separate.
