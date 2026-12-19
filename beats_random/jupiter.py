"""Price source: Jupiter's public API. Quotes only. Nothing here can place an order.

To use another source, write a class with the same four methods
(quote, sol_usd, info, candidates) and pass it to Recorder.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

SOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

OK, NO_ROUTE, ERROR = 0, 1, 2

# Not the kind of coin people write these strategies for.
SKIP_TAGS = {"stocks", "rwa", "lst", "stablecoin"}
SKIP_MINTS = {SOL, USDC, "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"}


class ApiError(Exception):
    """The service could not answer. This says nothing about the coin."""


class NoRoute(Exception):
    """The service answered: this coin cannot be swapped right now."""


class Jupiter:
    def __init__(self, api_key=None, base="https://api.jup.ag", clock=time.monotonic, sleep=time.sleep):
        self._key = api_key
        self._base = base
        self._clock, self._sleep = clock, sleep
        # Jupiter allows 60 requests a minute with a free key and 30 without one.
        self.gap = 1.05 if api_key else 2.1
        self._next = 0.0
        self.problem = None  # why the last failed request failed

    def _wait_turn(self):
        wait = self._next - self._clock()
        if wait > 0:
            self._sleep(wait)
        self._next = self._clock() + self.gap

    def _get(self, path, **params):
        url = self._base + path + ("?" + urllib.parse.urlencode(params) if params else "")
        headers = {"User-Agent": "beats-random/0.1", "Accept": "application/json"}
        if self._key:
            headers["x-api-key"] = self._key
        for attempt in (1, 2):
            self._wait_turn()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in (400, 404):
                    raise NoRoute(e.read(300).decode("utf-8", "replace")) from None
                if e.code == 429 and attempt == 1:
                    self._next = self._clock() + 10
                    continue
                self.problem = {401: "the API key was refused", 403: "the API key was refused",
                                429: "too many requests"}.get(e.code, f"HTTP {e.code}")
                raise ApiError(self.problem) from None
            except (OSError, ValueError) as e:
                self.problem = "no connection or a bad reply"
                raise ApiError(type(e).__name__) from None

    def quote(self, mint_in, mint_out, amount):
        """(status, amount out) for swapping `amount` raw units. Pool and Jupiter fees are already taken out."""
        try:
            d = self._get("/swap/v2/order", inputMint=mint_in, outputMint=mint_out, amount=int(amount))
            out = int(d["outAmount"])
        except NoRoute:
            return NO_ROUTE, 0
        except (ApiError, KeyError, TypeError, ValueError):
            return ERROR, 0
        return (OK, out) if out > 0 else (NO_ROUTE, 0)

    def sol_usd(self):
        status, out = self.quote(SOL, USDC, 100_000_000)
        return out / 1e5 if status == OK else None

    def info(self, mints):
        """{mint: facts} for up to 100 coins in one request."""
        if not mints:
            return {}
        try:
            return {t["id"]: facts(t) for t in self._get("/tokens/v2/search", query=",".join(mints))}
        except (ApiError, NoRoute, KeyError, TypeError, AttributeError):
            return {}

    def candidates(self):
        """Coins worth watching: trending ones and brand-new ones, taking turns."""
        lists = []
        for path in ("/tokens/v2/toptrending/1h", "/tokens/v2/recent"):
            try:
                found = self._get(path)
                lists.append([(t["id"], facts(t)) for t in found
                              if t["id"] not in SKIP_MINTS and not SKIP_TAGS & set(t.get("tags") or [])])
            except (ApiError, NoRoute, KeyError, TypeError, AttributeError):
                lists.append([])
        mixed = []
        for i in range(max(map(len, lists))):
            mixed += [coins[i] for coins in lists if i < len(coins)]
        return mixed


def facts(t):
    s = t.get("stats5m") or {}
    return {
        "symbol": str(t.get("symbol") or "?")[:20],
        "created": (t.get("firstPool") or {}).get("createdAt"),
        "liquidity": t.get("liquidity"),
        "mcap": t.get("mcap"),
        "holders": t.get("holderCount"),
        "buys": s.get("numBuys"),
        "sells": s.get("numSells"),
        "volume": (s.get("buyVolume") or 0) + (s.get("sellVolume") or 0),
    }
