import io
import json
import urllib.error

import pytest

from beats_random import jupiter
from beats_random.engine import Replay, Tape
from beats_random.jupiter import ERROR, NO_ROUTE, OK, SOL, Jupiter
from beats_random.record import Recorder, coins_for
from beats_random.store import SettingsMismatch, Store
from beats_random.strategy import Strategy


class Clock:
    def __init__(self):
        self.t = 1_700_000_000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Fake:
    """A price source with no internet."""

    gap = 2.1

    def __init__(self, n=40):
        self.n, self.dead, self.down, self.asked = n, set(), False, []

    def candidates(self):
        return [(f"c{i}", {"symbol": f"C{i}", "created": "2026-12-19T00:00:00Z", "liquidity": 100 if i == 0 else 9000})
                for i in range(self.n)]

    def sol_usd(self):
        return 60.0

    def info(self, mints):
        return {m: {"liquidity": 9000, "mcap": 1, "holders": 2, "buys": 3, "sells": 4, "volume": 5} for m in mints}

    def quote(self, a, b, amount):
        self.asked.append((a, b, amount))
        if self.down:
            return ERROR, 0
        if (b if a == SOL else a) in self.dead:
            return NO_ROUTE, 0
        return (OK, amount * 10) if a == SOL else (OK, amount // 10)


def recorder(store, src, clock, **kw):
    return Recorder(store, src, 1000, max_hold=kw.pop("max_hold", 5), buy_window=kw.pop("buy_window", 10),
                    clock=clock, sleep=clock.sleep, say=lambda *_: None, **kw)


def test_request_budget_fits_the_limit():
    assert coins_for(1.05) == 25 and coins_for(2.1) == 12
    for gap in (1.05, 2.1):
        assert (coins_for(gap) * 2 + 4) * gap <= 60


def test_records_and_replays():
    clock, src, store = Clock(), Fake(), Store(":memory:")
    recorder(store, src, clock).run(hours=0.5)
    tape = Tape.load(store)
    assert len(tape.ts) == 30 and "c0" not in tape.coins       # c0 has too little liquidity
    trades, _ = Replay(tape, Strategy("x", lambda c: True, lambda c, t: True)).run()
    assert trades


def test_sells_exactly_what_the_buy_quote_gave():
    clock, src = Clock(), Fake()
    recorder(Store(":memory:"), src, clock).round()
    assert src.asked[0] == (SOL, "c1", 1000) and src.asked[1] == ("c1", SOL, 10_000)


def test_dead_coin_stays_on_the_list_until_every_trade_could_have_closed():
    clock, src, store = Clock(), Fake(), Store(":memory:")
    r = recorder(store, src, clock)
    r.round()
    src.dead.add("c1")
    start = clock.t
    while "c1" in r.coins:
        clock.sleep(60)
        r.round()
    assert clock.t - start >= (10 + 5 + 5) * 60
    rows = store.db.execute("SELECT sell_status, sell_tokens FROM ticks WHERE mint='c1' ORDER BY round").fetchall()
    assert all(s == NO_ROUTE and t == "10000" for s, t in rows[1:])


def test_lost_connection_is_a_hole_not_dead_coins():
    clock, src, store = Clock(), Fake(), Store(":memory:")
    r = recorder(store, src, clock)
    r.round()
    src.down = True
    clock.sleep(60)
    assert r.round() is False
    assert len(Tape.load(store).ts) == 1


def test_restart_keeps_watching_the_same_coins():
    clock, src, store = Clock(), Fake(), Store(":memory:")
    first = recorder(store, src, clock)
    first.round()
    clock.sleep(60)
    again = recorder(store, src, clock)
    assert set(again.coins) == set(first.coins) and again.tokens == first.tokens


def test_one_file_one_trade_size():
    store = Store(":memory:")
    store.ensure_settings(size=1, interval=60)
    with pytest.raises(SettingsMismatch, match="size"):
        store.ensure_settings(size=2, interval=60)


# ---- the Jupiter client, with made-up replies ----

def client(monkeypatch, *replies, key=None):
    clock, calls, replies = Clock(), [], list(replies)

    def urlopen(req, timeout):
        calls.append((clock.t, req))
        r = replies.pop(0)
        if isinstance(r, int):
            raise urllib.error.HTTPError(req.full_url, r, "x", {}, io.BytesIO(b"{}"))
        if isinstance(r, Exception):
            raise r
        return io.BytesIO(json.dumps(r).encode())

    monkeypatch.setattr(jupiter.urllib.request, "urlopen", urlopen)
    return Jupiter(key, clock=clock, sleep=clock.sleep), calls


@pytest.mark.parametrize("reply, expected", [
    ({"outAmount": "5"}, (OK, 5)), ({"outAmount": "0"}, (NO_ROUTE, 0)), (400, (NO_ROUTE, 0)), (500, (ERROR, 0)),
    (TimeoutError(), (ERROR, 0)), ({}, (ERROR, 0)), ([], (ERROR, 0)), ({"outAmount": None}, (ERROR, 0)),
])
def test_quote_answers(monkeypatch, reply, expected):
    assert client(monkeypatch, reply)[0].quote("a", "b", 1) == expected


def test_slows_down_when_told_to(monkeypatch):
    j, calls = client(monkeypatch, 429, {"outAmount": "5"})
    assert j.quote("a", "b", 1) == (OK, 5) and calls[1][0] - calls[0][0] >= 10


def test_requests_are_spaced_out(monkeypatch):
    j, calls = client(monkeypatch, *[{"outAmount": "5"}] * 4)
    for _ in range(4):
        j.quote("a", "b", 1)
    assert all(b[0] - a[0] >= 2 for a, b in zip(calls, calls[1:]))


def test_only_asks_for_prices_and_never_sends_a_wallet(monkeypatch):
    j, calls = client(monkeypatch, {"outAmount": "5"}, key="k")
    j.quote("a", "b", 1)
    assert calls[0][1].get_method() == "GET" and "taker" not in calls[0][1].full_url
    assert "k" == calls[0][1].get_header("X-api-key") and "key" not in calls[0][1].full_url


def test_says_why_nothing_is_saved(monkeypatch):
    j, _ = client(monkeypatch, *[401] * 4, key="bad")
    clock, said = Clock(), []
    Recorder(Store(":memory:"), j, 1000, clock=clock, sleep=clock.sleep, say=said.append).round()
    assert "API key was refused" in said[0] and "bad" not in said[0]


def test_strange_replies_do_not_stop_a_recording(monkeypatch):
    j, _ = client(monkeypatch, ["x"], {"a": 1}, ["x"])
    assert j.candidates() == [] and j.info(["m"]) == {}
