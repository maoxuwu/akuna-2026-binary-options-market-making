"""Six offline checks of the public V47 strategy extract, on synthetic inputs."""

import __future__
import hashlib
import math
import unittest
from collections import defaultdict
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple


SOURCE = Path(__file__).resolve().parents[1] / "code" / "line_b_market_maker.py"
SHA256 = "2fa52200bdf4478c0dcf9136818a45bab6990e7964f6ff7177d4d75127188660"
RATE, AJ, THR = 1, 2, 3
X, Y = 101, 102  # Synthetic counterparty IDs.


class OrderType(Enum):
    BUY = 1
    SELL = 2


def load_strategy():
    """Check the archived source before executing it. Only annotations are deferred."""
    source = SOURCE.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(source).hexdigest() != SHA256:
        raise RuntimeError("Unexpected V47 source. Check the archive revision in README.md.")
    scope = {
        "__name__": "v47_extract",
        "math": math,
        "defaultdict": defaultdict,
        "OrderType": OrderType,
        "FED_FUNDS_RATE_UNDERLYING_ID": RATE,
        "AJARAI_UNDERLYING_ID": AJ,
        "THERIODIC_UNDERLYING_ID": THR,
        "RATE_STRIKE_GRID": 0.25,
    }
    # The published annotations name types from the absent competition framework.
    code = compile(
        source, str(SOURCE), "exec", __future__.annotations.compiler_flag, dont_inherit=True
    )
    exec(code, scope)
    return scope["MarketMaker"]


MarketMaker = load_strategy()


class Leg(NamedTuple):
    underlying_id: int
    weight: int


class Option(NamedTuple):
    option_id: int
    strike: float
    steps_until_expiry: int = 1
    legs: tuple = (Leg(AJ, 1),)

    def expiry_valuation(self, values):
        total = sum(leg.weight * values[leg.underlying_id] for leg in self.legs)
        return float(total >= self.strike)


class Position:
    def __init__(self):
        self.option_quantity_by_option_id = defaultdict(int)

    def add_option_quantity(self, option_id, quantity):
        self.option_quantity_by_option_id[option_id] += quantity


def spot(aj=100.0):
    return [SimpleNamespace(underlying_id=i, value=v)
            for i, v in ((RATE, 1.0), (AJ, aj), (THR, 100.0))]


def maker(*options, observations=None):
    state, active, cash = spot(), list(options), 100.0
    bot = MarketMaker(state, active, cash)
    # Explicit stand-ins for base state omitted from the published constructor.
    bot.underlying_state = state
    bot.active_option_state = active
    bot.cash_balance = cash
    bot.position = Position()
    if observations is not None:
        history = {s.underlying_id: (s.value,) * (observations + 1) for s in state}
        bot.warm_up(SimpleNamespace(values_by_underlying_id=history))
    return bot


def parameters(aj_drift):
    """Synthetic transition inputs. Both companies have zero rate exposure."""
    return SimpleNamespace(
        sector_std_dev=0.03,
        ajarai_sector_beta=1.0, theriodic_sector_beta=1.0,
        ajarai_idio_std_dev=0.012, theriodic_idio_std_dev=0.016,
        ajarai_drift=aj_drift, theriodic_drift=0.0,
        ajarai_rate_beta=0.0, theriodic_rate_beta=0.0,
        tilted_rate_probabilities=lambda rate: (0.4, 0.0) if rate <= 1 else (0.2, 0.3),
        next_rate_value=lambda rate, direction: max(0.0, rate + direction),
    )


def offer(option, price, who=X):
    # SELL is the counterparty's side. The maker would buy one contract.
    return SimpleNamespace(option_id=option.option_id, order_type=OrderType.SELL,
                           price=price, quantity=1, counterparty_id=who)


class V47Checks(unittest.TestCase):
    def check_price(self, option, model, expected):
        bot = maker(option)
        # The public entry point catches errors and returns 0.5. Exercise both paths.
        self.assertAlmostEqual(
            bot._price_option_from_parameters_unchecked(model, option), expected, places=12
        )
        quoted = bot.price_option_from_parameters(model, option)
        self.assertAlmostEqual(quoted, expected, places=12)

    def test_01_rate_tree(self):
        """Start at 1. Probability of ending at or above 2 after two steps = 0.52."""
        rate_option = Option(1, 2, 2, (Leg(RATE, 1),))
        self.check_price(rate_option, parameters(0.0), 0.52)

    def test_02_common_factor(self):
        """The common shock cancels in the log ratio. Price = Phi(-1)."""
        self.check_price(Option(2, 100), parameters(0.0), 0.5)
        spread = Option(2, 0, 4, legs=(Leg(AJ, 1), Leg(THR, -1)))
        self.check_price(spread, parameters(-0.01), 0.15865525393145707)

    def check_cash(self, quantity, after_trade, final_cash):
        # Both paths cross the strike, so settling on the old spot will fail.
        for strike, terminal, expected in ((105, 110, final_cash[0]), (95, 90, final_cash[1])):
            with self.subTest(quantity=quantity, strike=strike):
                option = Option(3, strike)
                bot = maker(option)
                bot.on_trade(option, 0.30, quantity, X)
                positions = bot.position.option_quantity_by_option_id
                self.assertEqual(positions[3], quantity)
                self.assertAlmostEqual(bot.cash_balance, after_trade)
                self.assertAlmostEqual(bot._deployable_cash(), after_trade - 2)
                self.assertEqual(bot._settled_volume_by_counterparty[X], 0)
                bot.on_step_advance(spot(terminal), [])
                self.assertAlmostEqual(bot.cash_balance, expected)
                self.assertEqual(positions[3], 0)
                self.assertEqual(bot._settled_volume_by_counterparty[X], 10)
                self.assertAlmostEqual(bot._settled_pnl_by_counterparty[X], expected - 100)
                bot.on_step_advance(spot(), [])
                self.assertAlmostEqual(bot.cash_balance, expected)
                self.assertEqual(bot._settled_volume_by_counterparty[X], 10)

    def test_03_buy(self):
        """Buy 10 at 0.30. Lock 3. Finish at 107 or 97."""
        self.check_cash(10, 97, (107, 97))

    def test_04_sell(self):
        """Sell 10 at 0.30. Lock 7. Finish at 93 or 103."""
        self.check_cash(-10, 93, (93, 103))

    def test_05_sample_boundary(self):
        """One cent of edge. Reject at 22 returns and accept at 23."""
        option = Option(4, 100)
        for n, expected in ((22, False), (23, True)):
            with self.subTest(returns=n):
                bot = maker(option, observations=n)
                self.assertEqual(bot._history_observations, n)
                self.assertAlmostEqual(bot.price_option(option), 0.50)
                self.assertIs(bot.respond_to_fok(option, offer(option, 0.49)), expected)

    def test_06_settled_feedback(self):
        """Two cents of edge. A second loss can bring the maker back."""
        # Second lot: price, strike, final cumulative P&L, final margin, accept?
        for price, strike, pnl, width, accept in (
            (0.76, 90, 0.00, 0.014, True),
            (0.02, 110, -1.30, 0.03257142857142857, True),
            (0.04, 110, -1.40, 0.034, False),
        ):
            with self.subTest(second_price=price):
                first = Option(5, 110, 1)
                second = Option(6, strike, 3)
                probe = Option(7, 100, 4)
                bot = maker(first, second, probe, observations=36)
                # Seed past fills directly. No claim that V47 would have taken them.
                bot.on_trade(first, 0.24, 5, X)
                bot.on_trade(second, price, 5, X)
                # Probe the same terms without ever booking a fill on option 7.
                for day, (volume, net, margin, decision) in enumerate((
                    (0, 0.0, 0.014, True),
                    (5, -1.2, 0.034, False),
                    (5, -1.2, 0.034, False),  # One day passes without settlement.
                    (10, pnl, width, accept),
                )):
                    if day:
                        probe = probe._replace(steps_until_expiry=4 - day)
                        active = [probe]
                        if day < 3:
                            active.append(second._replace(steps_until_expiry=3 - day))
                        bot.on_step_advance(spot(), active)
                    with self.subTest(day=day):
                        self.assertEqual(bot._settled_volume_by_counterparty[X], volume)
                        self.assertAlmostEqual(bot._settled_pnl_by_counterparty[X], net)
                        self.assertAlmostEqual(bot._trading_margin(X), margin, places=12)
                        self.assertAlmostEqual(bot.price_option(probe), 0.50)
                        shrunk = bot._price_option_with_estimated_drift(
                            probe, bot._shrunk_drift_by_id
                        )
                        self.assertAlmostEqual(shrunk, 0.50)
                        cash = bot.cash_balance
                        self.assertIs(bot.respond_to_fok(probe, offer(probe, 0.48, X)), decision)
                        self.assertIs(bot.respond_to_fok(probe, offer(probe, 0.48, Y)), True)
                        self.assertEqual(bot.cash_balance, cash)
                        self.assertEqual(bot.position.option_quantity_by_option_id[7], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
