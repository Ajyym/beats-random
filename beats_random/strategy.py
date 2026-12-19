"""What a strategy can see, and how its file is loaded."""

import hashlib
import importlib.util
import math
from pathlib import Path

NAN = math.nan


class StrategyError(Exception):
    pass


class Coin:
    """One coin at one moment. It only knows the present and the past.

    Facts that are missing are NaN, and every comparison with NaN is False.
    So a rule like `coin.liquidity > 20_000` never buys on missing data.
    """

    __slots__ = ("_tape", "_c", "_i")

    def __init__(self, tape, c, i):
        self._tape, self._c, self._i = tape, c, i

    def _fact(self, name):
        v = self._c.ticks[self._i].facts.get(name)
        return NAN if v is None else v

    @property
    def symbol(self):
        return self._c.symbol

    @property
    def mint(self):
        return self._c.mint

    @property
    def liquidity(self):
        """Dollars in the coin's pools."""
        return self._fact("liquidity")

    @property
    def mcap(self):
        return self._fact("mcap")

    @property
    def holders(self):
        return self._fact("holders")

    @property
    def buys(self):
        """Number of buys in the last 5 minutes."""
        return self._fact("buys")

    @property
    def sells(self):
        return self._fact("sells")

    @property
    def volume(self):
        """Dollars traded in the last 5 minutes."""
        return self._fact("volume")

    @property
    def age(self):
        """Minutes since the coin's first pool."""
        return (self._tape.ts[self._i] - self._c.created) / 60 if self._c.created else NAN

    def change(self, minutes):
        """Price change over the last `minutes`: 0.10 means up 10%. NaN if that far back wasn't recorded."""
        now = self._c.ticks[self._i]
        j = self._tape.back(self._i, minutes * 60)
        then = self._c.ticks[j] if j is not None else None
        if not now.rate or then is None or not then.rate:
            return NAN
        return now.rate / then.rate - 1


class Position:
    """Your open trade. `profit` is what you'd really get by selling now: 0.10 means up 10% after costs."""

    __slots__ = ("profit", "best", "minutes")

    def __init__(self):
        self.profit, self.best, self.minutes = 0.0, -1.0, 0.0


class Strategy:
    def __init__(self, name, buy, sell, digest=""):
        self.name, self.buy, self.sell, self.digest = name, buy, sell, digest


def load(path):
    path = Path(path)
    if not path.is_file():
        raise StrategyError(f"There is no file called {path}")
    spec = importlib.util.spec_from_file_location("user_strategy", path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as e:
        raise StrategyError(f"{path.name} has an error: {type(e).__name__}: {e}") from e
    for name in ("buy", "sell"):
        if not callable(getattr(module, name, None)):
            raise StrategyError(f"{path.name} needs a function called {name}")
    return Strategy(str(getattr(module, "NAME", path.stem)), module.buy, module.sell,
                    hashlib.sha256(path.read_bytes()).hexdigest())
