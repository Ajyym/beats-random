"""Replay a recording: your strategy and the random traders, on the same prices."""

import math
import random
from bisect import bisect_right
from dataclasses import dataclass

from .jupiter import OK
from .store import SLACK_ROUNDS
from .strategy import Coin, Position, StrategyError

LAMPORTS = 1_000_000_000

# Buying and selling straight away must not cost more than this. Nobody may buy such a coin:
# if random traders could, they would be too easy to beat.
MAX_ROUND_TRIP_LOSS = 0.20


@dataclass(frozen=True)
class Costs:
    """In lamports. Pool and Jupiter fees are not here because they are already inside every quote."""

    network: int = 5_000          # base fee, per transaction
    priority: int = 100_000       # priority fee or tip, per transaction
    rent: int = 2_039_280         # deposit for a new token account
    get_rent_back: bool = True    # you close the account after selling

    @property
    def tx(self):
        return self.network + self.priority


class Tick:
    __slots__ = ("can_buy", "bought", "can_sell", "sell_tokens", "sell_lamports", "rate", "facts")

    def __init__(self, can_buy, bought, can_sell, sell_tokens, sell_lamports, facts):
        self.can_buy, self.bought = can_buy, bought
        self.can_sell, self.sell_tokens, self.sell_lamports = can_sell, sell_tokens, sell_lamports
        self.rate = sell_lamports / sell_tokens if can_sell and sell_tokens else 0.0
        self.facts = facts


class CoinTape:
    def __init__(self, mint, symbol, created, buy_until, n):
        self.mint, self.symbol, self.created, self.buy_until = mint, symbol, created, buy_until
        self.ticks = [None] * n


class Tape:
    """The whole recording in memory."""

    def __init__(self, ts, sol_usd, coins, size, max_hold, interval):
        self.ts, self.sol_usd, self.coins = ts, sol_usd, coins
        self.size, self.max_hold, self.interval = int(size), max_hold, interval
        # A segment is a stretch with no hole in it. The computer sleeping makes a hole.
        self.seg_start, self.seg_end = [0] * len(ts), [0] * len(ts)
        start = 0
        for i in range(len(ts)):
            if i and ts[i] - ts[i - 1] > 3 * interval:
                start = i
            self.seg_start[i] = start
        end = len(ts) - 1
        for i in range(len(ts) - 1, -1, -1):
            if i < len(ts) - 1 and self.seg_start[i + 1] == i + 1:
                end = i
            self.seg_end[i] = end

    @classmethod
    def load(cls, store):
        s = store.settings()
        if not s:
            raise ValueError("This file has no recording in it yet.")
        rounds = store.db.execute("SELECT id, ts, sol_usd FROM rounds WHERE ok = 1 ORDER BY ts").fetchall()
        index = {r[0]: i for i, r in enumerate(rounds)}
        coins = {m: CoinTape(m, sym, created, buy_until, len(rounds)) for m, sym, created, buy_until in
                 store.db.execute("SELECT mint, symbol, created, buy_until FROM coins")}
        for (rid, mint, bst, btok, sst, stok, slam, *facts) in store.db.execute(
                "SELECT round, mint, buy_status, buy_tokens, sell_status, sell_tokens, sell_lamports,"
                " liquidity, mcap, holders, buys, sells, volume FROM ticks"):
            if rid in index:
                coins[mint].ticks[index[rid]] = Tick(
                    bst == OK, int(btok), sst == OK, int(stok), slam,
                    dict(zip(("liquidity", "mcap", "holders", "buys", "sells", "volume"), facts)))
        usd = [r[2] for r in rounds if r[2]]
        return cls([r[1] for r in rounds], usd[-1] if usd else None, coins, s["size"], s["max_hold"], s["interval"])

    def back(self, i, seconds):
        """The round that many seconds before round i, or None if it wasn't recorded without a hole."""
        j = bisect_right(self.ts, self.ts[i] - seconds) - 1
        return j if j >= self.seg_start[i] else None

    def deadline(self, i, max_hold):
        """Last round to fill a forced sale for a buy signalled at round i. None if the recording stops too soon."""
        f = i + 1
        if f >= len(self.ts) or f > self.seg_end[i]:
            return None
        j = bisect_right(self.ts, self.ts[f] + max_hold * 60 - 1e-6, f)
        last = j + SLACK_ROUNDS
        return last if last <= self.seg_end[i] else None


@dataclass(frozen=True)
class Trade:
    mint: str
    symbol: str
    opened: float
    closed: float
    exit_round: int
    pnl: int          # lamports, after all costs
    lost_all: bool


class Replay:
    def __init__(self, tape, strategy, costs=Costs(), max_hold=None):
        self.tape, self.strategy, self.costs = tape, strategy, costs
        self.max_hold = tape.max_hold if max_hold is None else max_hold
        if self.max_hold > tape.max_hold:
            raise ValueError(f"This recording only supports holding for up to {tape.max_hold:g} minutes.")
        self._cache = {}
        self.pools = [self._pool(i) for i in range(len(tape.ts))]

    def _pool(self, i):
        """Coins anyone could buy at round i: two-way quotes now, and recorded long enough to finish the trade."""
        last = self.tape.deadline(i, self.max_hold)
        if last is None:
            return []
        now = self.tape.ts[i]
        return [m for m, c in self.tape.coins.items()
                if now <= c.buy_until and (t := c.ticks[i]) and t.can_buy and t.can_sell
                and t.sell_lamports >= self.tape.size * (1 - MAX_ROUND_TRIP_LOSS) and c.ticks[last] is not None]

    def value(self, tick, tokens):
        """Lamports for selling `tokens`, from a quote for a slightly different amount.

        Bigger than the quote: assume the whole one-way trading loss is price impact, which grows with size.
        That makes big winners look a little worse than they are, never better. Smaller: use the same rate.
        """
        if not tick.sell_tokens:
            return 0
        k = tokens / tick.sell_tokens
        if k <= 1:
            return int(tick.sell_lamports * k)
        p = 1 - math.sqrt(min(1.0, tick.sell_lamports / self.tape.size)) if tick.bought == tick.sell_tokens else 0.1
        p = min(max(p, 0.0), 0.9)
        return int(tick.sell_lamports * k / (1 - p + k * p))

    def _call(self, name, *args):
        try:
            return bool(getattr(self.strategy, name)(*args))
        except Exception as e:
            raise StrategyError(f"Your {name} function stopped with {type(e).__name__}: {e}") from e

    def outcome(self, mint, i):
        """What happens if anyone signals a buy of this coin at round i. None means the buy didn't go through."""
        key = (mint, i)
        if key not in self._cache:
            self._cache[key] = self._play(mint, i)
        return self._cache[key]

    def _play(self, mint, i):
        tape, costs, c = self.tape, self.costs, self.tape.coins[mint]
        f = i + 1                                    # the price after the signal, never the one that caused it
        if not (c.ticks[f] and c.ticks[f].can_buy):
            return None
        tokens, last = c.ticks[f].bought, tape.deadline(i, self.max_hold)
        paid = tape.size + costs.tx + costs.rent
        refund = costs.rent if costs.get_rent_back else 0
        position, signalled = Position(), False
        for j in range(f, last + 1):
            t = c.ticks[j]
            sellable = t is not None and t.can_sell
            if sellable and signalled:
                got = self.value(t, tokens) - costs.tx + refund
                return Trade(mint, c.symbol, tape.ts[f], tape.ts[j], j, got - paid, False)
            position.minutes = (tape.ts[j] - tape.ts[f]) / 60
            if sellable and not signalled:
                # Rent is left out here so `profit` means the trade itself.
                position.profit = (self.value(t, tokens) - costs.tx) / (tape.size + costs.tx) - 1
                position.best = max(position.best, position.profit)
                signalled = self._call("sell", Coin(tape, c, j), position)
            if position.minutes >= self.max_hold - 1e-9:
                signalled = True
        return Trade(mint, c.symbol, tape.ts[f], tape.ts[last], last, -paid, True)

    def run(self):
        """Your strategy's trades, and the round of every buy it tried."""
        trades, orders, held = [], [], {}
        for i, pool in enumerate(self.pools):
            for mint in pool:
                if held.get(mint, -1) > i or not self._call("buy", Coin(self.tape, self.tape.coins[mint], i)):
                    continue
                orders.append(i)
                trade = self.outcome(mint, i)
                if trade:
                    held[mint] = trade.exit_round
                    trades.append(trade)
        return trades, orders

    def random_totals(self, orders, traders=1000, seed=1):
        """Total profit of each random trader: same moments, same size, same selling rules, random coin."""
        rng, totals = random.Random(seed), []
        for _ in range(traders):
            held, total = {}, 0
            for i in orders:
                pool = self.pools[i]
                mint = pool[int(rng.random() * len(pool))]
                if held.get(mint, -1) > i:
                    free = [m for m in pool if held.get(m, -1) <= i]
                    mint = rng.choice(free or pool)
                trade = self.outcome(mint, i)
                if trade:
                    held[mint] = trade.exit_round
                    total += trade.pnl
            totals.append(total)
        return totals
