"""The two mistakes a tester can make: calling luck a skill, and missing a real skill."""

import hashlib

import pytest

from beats_random import demo
from beats_random.engine import Costs, Replay, Tape
from beats_random.report import judge
from beats_random.store import Store
from beats_random.strategy import Strategy


def lucky(salt):
    """Buys by coin-toss. It can't know anything."""
    def buy(coin):
        key = f"{salt}{coin.mint}{coin._i}".encode()
        return hashlib.blake2b(key, digest_size=2).digest()[0] < 10
    return Strategy("coin toss", buy, lambda c, t: t.profit > 0.1 or t.profit < -0.1 or t.minutes > 10)


def record(seed, **kw):
    s = Store(":memory:")
    demo.make(s, seed=seed, hours=kw.pop("hours", 4), max_hold=15, buy_window=60, **kw)
    return Tape.load(s)


@pytest.mark.parametrize("block", range(4))
def test_luck_passes_about_as_often_as_it_should(block):
    beats, n = [], 60
    for k in range(n):
        tape = record(seed=1000 + block * 10 + k // 6)
        r = Replay(tape, lucky(f"{block}-{k}"))
        trades, orders = r.run()
        beats.append(judge(trades, r.random_totals(orders, 200, seed=k)).beat)
    # Should be about 5%. 11 or more of 60 would happen by chance less than 1 time in 1,000.
    assert sum(b > 0.95 for b in beats) < 11
    assert 0.35 < sum(beats) / n < 0.65


def test_a_real_edge_is_found():
    # Every fifth coin is pushed up a little each minute, and this strategy knows which ones.
    tape = record(seed=5, hours=10, push=lambda n, r: 0.02 if n % 5 == 0 else 0.0)
    knows = Strategy("insider", lambda c: int(c.mint[4:]) % 5 == 0, lambda c, t: t.minutes > 10)
    r = Replay(tape, knows)
    trades, orders = r.run()
    result = judge(trades, r.random_totals(orders, 500))
    assert result.beat > 0.99 and result.total > 0


def test_same_recording_gives_the_same_answer():
    answers = []
    for _ in range(2):
        r = Replay(record(seed=3), lucky("same"), Costs())
        trades, orders = r.run()
        answers.append((sum(t.pnl for t in trades), r.random_totals(orders, 100)))
    assert answers[0] == answers[1]
