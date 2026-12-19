import math

import pytest

from beats_random.engine import Costs, Replay, Tape
from beats_random.jupiter import NO_ROUTE, OK
from beats_random.strategy import Coin, StrategyError
from helpers import E, FREE, SIZE, T0, X, always, replay, tape


def test_buy_and_sell_fill_at_the_next_price_not_the_signal_price():
    # Signal at round 0 (price 1). Fill at round 1 (price 2). Sell signal round 1, fill round 2 (price 4).
    t = tape({"a": [1, 2, 4] + [8] * 10})
    trade = replay(t, sell=always(True)).outcome("a", 0)
    assert trade.opened == T0 + 60 and trade.closed == T0 + 120
    assert 0.8 * SIZE < trade.pnl <= SIZE      # doubled, with the low-side estimate for a grown position


def test_flat_price_loses_exactly_the_costs():
    c = Costs(network=5, priority=10, rent=100)
    t = tape({"a": [10] * 12})
    assert replay(t, costs=c, sell=always(True)).outcome("a", 0).pnl == -30
    keep = Costs(network=5, priority=10, rent=100, get_rent_back=False)
    assert replay(t, costs=keep, sell=always(True)).outcome("a", 0).pnl == -130


def test_coin_that_cannot_be_sold_is_a_total_loss_including_rent():
    c = Costs(network=5, priority=10, rent=100)
    trade = replay(tape({"a": [10, 10] + [X] * 12}), costs=c, sell=always(True)).outcome("a", 0)
    assert trade.lost_all and trade.pnl == -(SIZE + 15 + 100)


def test_request_errors_until_the_deadline_also_count_as_a_loss():
    assert replay(tape({"a": [10, 10] + [E] * 12}), sell=always(True)).outcome("a", 0).lost_all


def test_sale_waits_for_a_route_to_come_back():
    trade = replay(tape({"a": [10, 10, X, X, 5] + [5] * 8}), sell=always(True)).outcome("a", 0)
    assert not trade.lost_all and trade.closed == T0 + 240 and trade.pnl == -SIZE // 2


def test_forced_sale_at_max_hold():
    trade = replay(tape({"a": [10] * 15}, max_hold=3)).outcome("a", 0)
    assert (trade.closed - trade.opened) / 60 == 4     # signal at 3 minutes, fill one round later


def test_buy_that_stops_being_possible_does_not_fill():
    t = tape({"a": [10] * 12}, buys={"a": [OK, NO_ROUTE] + [OK] * 10})
    assert replay(t).outcome("a", 0) is None


def test_no_new_trades_when_the_recording_ends_too_soon():
    r = replay(tape({"a": [10] * 12}, max_hold=3))
    # Fill at i+1, hold 3 minutes, fill the sale, then the slack rounds. All of it must be recorded.
    assert [bool(p) for p in r.pools] == [True] * 3 + [False] * 9


def test_nobody_trades_across_a_hole():
    times = [T0 + i * 60 for i in range(12)] + [T0 + 9000 + i * 60 for i in range(12)]
    r = replay(tape({"a": [10] * 24}, times=times))
    assert [i for i, p in enumerate(r.pools) if p] == [0, 1, 2, 12, 13, 14]
    coin = Coin(r.tape, r.tape.coins["a"], 12)
    assert math.isnan(coin.change(1))                  # the past before a hole is not used either


def test_coin_is_only_buyable_inside_its_window():
    r = replay(tape({"a": [10] * 30}, buy_until=5))
    assert [i for i, p in enumerate(r.pools) if p] == [0, 1, 2, 3, 4, 5]


def test_strategy_cannot_see_the_future():
    full, cut = [10, 11, 12, 13, 99, 1, 50] + [7] * 10, [10, 11, 12, 13] + [10] * 13
    seen = []
    for row in (full, cut):
        t = tape({"a": row})
        seen.append([Coin(t, t.coins["a"], 3).change(m) for m in (1, 2, 3)])
    assert seen[0] == seen[1] == pytest.approx([13 / 12 - 1, 13 / 11 - 1, 13 / 10 - 1], abs=1e-4)


def test_missing_facts_never_pass_a_rule():
    t = tape({"a": [10] * 5})
    t.coins["a"].ticks[2].facts["liquidity"] = None
    coin = Coin(t, t.coins["a"], 2)
    assert not coin.liquidity > 0 and not coin.liquidity < 1e9 and not coin.age > 0 and not coin.change(99) > -1


def test_one_open_trade_per_coin():
    trades, _ = replay(tape({"a": [10] * 30}, max_hold=3)).run()
    assert all(b.opened > a.closed for a, b in zip(trades, trades[1:])) and len(trades) > 2


def test_grown_position_is_never_valued_above_the_plain_rate():
    r = replay(tape({"a": [10] * 12}))
    tick = r.tape.coins["a"].ticks[0]
    tick.sell_lamports = int(SIZE * 0.96)              # a 4% round trip loss
    plain = tick.sell_lamports / tick.sell_tokens
    for k in (0.5, 1, 2, 10):
        assert r.value(tick, int(tick.sell_tokens * k)) <= plain * tick.sell_tokens * k + 1
    assert r.value(tick, tick.sell_tokens) == tick.sell_lamports


def test_random_traders_copy_everything_but_the_coin():
    # Only one coin to choose from, so every random trader must match the strategy exactly.
    r = replay(tape({"a": [10, 12, 9, 14, 8, 11, 13, 9, 10, 12] * 3}), sell=always(True), costs=Costs(rent=7))
    trades, orders = r.run()
    assert len(trades) > 5
    assert set(r.random_totals(orders, 50)) == {sum(t.pnl for t in trades)}


def test_random_traders_pick_coins_evenly():
    r = replay(tape({"up": [10] + [20] * 11, "flat": [10] * 12}, max_hold=3), sell=always(True))
    up, flat = r.outcome("up", 0).pnl, r.outcome("flat", 0).pnl
    r._cache[("up", 0)] = r._cache[("up", 0)].__class__("up", "UP", 0, 0, 2, 100, False)
    totals = r.random_totals([0], 4000)
    assert flat == 0 and up == 0 and 0.45 < sum(x == 100 for x in totals) / 4000 < 0.55


def test_error_in_a_strategy_is_explained():
    with pytest.raises(StrategyError, match="buy function stopped with ZeroDivisionError"):
        replay(tape({"a": [10] * 12}), buy=lambda c: 1 / 0).run()


def test_cannot_hold_longer_than_recorded():
    with pytest.raises(ValueError, match="up to 3 minutes"):
        replay(tape({"a": [10] * 12}, max_hold=3), max_hold=10)


def test_big_winner_is_priced_lower_than_the_plain_rate():
    r = replay(tape({"a": [10] * 12}))
    tick = r.tape.coins["a"].ticks[0]
    tick.sell_lamports = int(SIZE * 0.81)              # 10% lost each way
    # Five times the quoted size, with 10% impact at that size: 5 / (0.9 + 0.5) = 3.571 times the money.
    assert r.value(tick, tick.sell_tokens * 5) == pytest.approx(SIZE * 0.81 * 5 / 1.4, rel=1e-4)


def test_random_traders_do_not_buy_a_coin_they_already_hold():
    r = replay(tape({"a": [10] * 14, "b": [10] * 14}, max_hold=3))
    for mint, pnl in (("a", 1), ("b", 10)):
        for i in (0, 1):
            old = r.outcome(mint, i)
            r._cache[(mint, i)] = old.__class__(mint, mint, old.opened, old.closed, old.exit_round, pnl, False)
    assert set(r.random_totals([0, 1], 300)) == {11}   # always one of each


def test_nobody_buys_a_coin_that_loses_over_20_percent_at_once():
    t = tape({"good": [10] * 12, "trap": [10] * 12})
    for tick in t.coins["trap"].ticks:
        tick.sell_lamports = int(SIZE * 0.79)
    for tick in t.coins["good"].ticks:
        tick.sell_lamports = int(SIZE * 0.81)
    assert replay(t).pools[0] == ["good"]
