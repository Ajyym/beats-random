"""Made-up prices, so you can try the tool without waiting for a recording.

Prices here are pure luck: no rule can truly work on them.
"""

import math
import random

from .jupiter import NO_ROUTE, OK
from .store import SLACK_ROUNDS

SIZE = 100_000_000
INTERVAL = 60


def make(store, hours=12, coins=12, seed=7, max_hold=30, buy_window=90, fee=0.01, swing=0.04, rug=0.0015, push=None):
    """`push(coin_number, round)` adds a real edge to a coin's next move. Tests use it."""
    rng = random.Random(seed)
    store.ensure_settings(size=SIZE, max_hold=max_hold, buy_window=buy_window, interval=INTERVAL)
    t0, live, number = 1_700_000_000, [], 0
    for r in range(int(hours * 60)):
        now = t0 + r * INTERVAL
        live = [c for c in live if c["keep"] > now]
        while len(live) < coins:
            number += 1
            buy_until = now + buy_window * 60
            c = {"mint": f"demo{number}", "n": number, "price": rng.uniform(0.5, 2) * 1e-3, "dead": False,
                 "keep": buy_until + max_hold * 60 + (SLACK_ROUNDS + 5) * INTERVAL}
            store.add_coin(c["mint"], f"DEMO{number}", now - 3600, now, buy_until, c["keep"])
            live.append(c)
        ticks = []
        for c in live:
            extra = push(c["n"], r) if push else 0.0
            # The -swing^2/2 keeps the average price flat: luck only, no hidden drift.
            c["price"] *= math.exp(rng.gauss(extra - swing * swing / 2, swing))
            c["dead"] = c["dead"] or rng.random() < rug
            tokens = int(SIZE * (1 - fee) / c["price"])
            back = int(tokens * c["price"] * (1 - fee))
            ok = NO_ROUTE if c["dead"] else OK
            ticks.append((c["mint"], ok, str(0 if c["dead"] else tokens), ok, str(tokens), 0 if c["dead"] else back,
                          50_000.0, 200_000.0, 500.0, 20.0, 18.0, 4_000.0))
        store.add_round(now, 60.0, True, ticks)
