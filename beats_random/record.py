"""Save real buy and sell quotes, one round at a time."""

import time
from datetime import datetime

from .jupiter import ERROR, NO_ROUTE, OK, SOL
from .store import SLACK_ROUNDS

INTERVAL = 60
REFRESH_ROUNDS = 5


def coins_for(gap, interval=INTERVAL):
    """How many coins fit in a round: 2 quotes each, plus 4 shared requests."""
    return max(1, min(25, int((interval / gap - 4) // 2)))


def parse_time(text):
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


class Recorder:
    def __init__(self, store, source, size, max_hold=60, buy_window=120, min_liquidity=5000,
                 interval=INTERVAL, limit=None, clock=time.time, sleep=time.sleep, say=print):
        store.ensure_settings(size=size, max_hold=max_hold, buy_window=buy_window, interval=interval)
        self.store, self.source, self.size = store, source, int(size)
        self.max_hold, self.buy_window = max_hold * 60, buy_window * 60
        self.min_liquidity, self.interval = min_liquidity, interval
        self.limit = limit or coins_for(source.gap, interval)
        self.clock, self.sleep, self.say = clock, sleep, say
        self.coins = store.watched(clock())
        self.seen = store.seen()
        self.tokens = {m: store.last_tokens(m) for m in self.coins}
        self.count = 0

    def refill(self, now):
        free = self.limit - len(self.coins)
        if free <= 0:
            return
        for mint, f in self.source.candidates():
            if free <= 0:
                break
            if mint in self.seen or (f["liquidity"] or 0) < self.min_liquidity:
                continue
            buy_until = now + self.buy_window
            coin = {"symbol": f["symbol"], "created": parse_time(f["created"]), "added": now, "buy_until": buy_until,
                    "keep_until": buy_until + self.max_hold + (SLACK_ROUNDS + 5) * self.interval}
            self.store.add_coin(mint, **coin)
            self.coins[mint] = coin
            self.seen.add(mint)
            self.tokens[mint] = 0
            free -= 1

    def round(self):
        now = self.clock()
        self.coins = {m: c for m, c in self.coins.items() if c["keep_until"] > now}
        if self.count % REFRESH_ROUNDS == 0 or not self.coins:
            self.refill(now)
        self.count += 1
        sol_usd = self.source.sol_usd()
        info = self.source.info(list(self.coins))
        ticks, errors = [], 0
        for mint in self.coins:
            buy_status, bought = self.source.quote(SOL, mint, self.size)
            if buy_status == OK:
                self.tokens[mint] = bought
            tokens = self.tokens[mint]
            sell_status, lamports = self.source.quote(mint, SOL, tokens) if tokens else (NO_ROUTE, 0)
            errors += (buy_status == ERROR) + (sell_status == ERROR)
            f = info.get(mint, {})
            ticks.append((mint, buy_status, str(bought), sell_status, str(tokens), lamports,
                          *(f.get(k) for k in ("liquidity", "mcap", "holders", "buys", "sells", "volume"))))
        # If most requests failed, the problem is the connection, not the coins.
        good = bool(ticks) and errors <= len(ticks)
        self.store.add_round(now, sol_usd, good, ticks)
        dead = sum(t[3] == NO_ROUTE for t in ticks)
        self.say(f"{datetime.fromtimestamp(now):%H:%M:%S}  {len(ticks)} coins saved"
                 + (f", {dead} cannot be sold" if dead else "")
                 + (f", {errors} requests failed" if errors else "")
                 + ("" if good else f"  -> round ignored ({getattr(self.source, 'problem', None) or 'no coins found'})"))
        return good

    def run(self, hours=None):
        end = self.clock() + hours * 3600 if hours else None
        while end is None or self.clock() < end:
            start = self.clock()
            self.round()
            self.sleep(max(0, start + self.interval - self.clock()))
