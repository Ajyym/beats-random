"""Tiny hand-made recordings with answers you can work out on paper."""

from beats_random.engine import Costs, Replay, Tape
from beats_random.jupiter import ERROR, NO_ROUTE, OK
from beats_random.store import Store
from beats_random.strategy import Strategy

SIZE = 1_000_000
FREE = Costs(network=0, priority=0, rent=0)
T0 = 1_000_000
X, E = "no route", "error"


def tape(prices, max_hold=3, times=None, buy_until=None, buys=None, interval=60, created=None):
    """prices: {mint: [lamports per token, or X, or E, ...]}. No fees, so a flat price means zero profit."""
    n = len(next(iter(prices.values())))
    times = times or [T0 + i * 60 for i in range(n)]
    s = Store(":memory:")
    s.ensure_settings(size=SIZE, max_hold=max_hold, buy_window=60, interval=interval)
    for m in prices:
        until = T0 + 60 * (buy_until if buy_until is not None else 10_000)
        s.add_coin(m, m.upper(), created, T0, until, until + 10_000)
    last = {}
    for i in range(n):
        ticks = []
        for m, row in prices.items():
            p = row[i]
            if p is None:
                continue
            status = {X: NO_ROUTE, E: ERROR}.get(p, OK)
            if status == OK:
                last[m] = SIZE // p
            tokens = last.get(m, 1)
            can_buy = status if not (buys and m in buys) else buys[m][i]
            ticks.append((m, can_buy, str(tokens if can_buy == OK else 0), status, str(tokens),
                          tokens * p if status == OK else 0, 50_000, 1, 1, 1, 1, 1))
        s.add_round(times[i], 100.0, True, ticks)
    return Tape.load(s)


def always(value):
    return lambda *_: value


def replay(t, buy=always(True), sell=always(False), costs=FREE, max_hold=None):
    return Replay(t, Strategy("test", buy, sell), costs, max_hold)
