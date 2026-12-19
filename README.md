# beats-random

**Does your Solana trading strategy beat random buying after all costs?**

Most strategies look good until you compare them with luck. This tool saves real buy and sell quotes to your computer. Then it plays your strategy and 1,000 random traders over the same quotes and tells you who did better.

Paper only. There is no wallet, no private key and no way to place an order.

## Try it in a minute

You need [Python](https://www.python.org/downloads/) 3.12 or newer. On a Mac or Linux, open a terminal and run:

```bash
python3 -m venv beats
source beats/bin/activate
pip install https://github.com/Ajyym/beats-random/releases/download/v0.1.0/beats_random-0.1.0-py3-none-any.whl
beats-random demo
```

On Windows, use `py -m venv beats` and `beats\Scripts\activate` for the first two lines. Next time, run only the activate line before you use it.

The demo uses made-up prices that are pure luck, so no strategy should pass. It also makes `my_strategy.py` for you to change.

```text
Strategy: Momentum
Recording: 12.0 hours, 72 coins, 0.1 SOL per trade, held up to 30 minutes

  Your strategy:            -1.0569 SOL (-$63.41)   183 trades in 68 coins
  Typical random trader:    -1.1222 SOL (-$67.33)
  You beat:                 63% of 1,000 random traders
  Without your best coin:   -1.1235 SOL (-$67.41)   best was DEMO29
  Coins you couldn't sell:  5, counted as a total loss

  [x] At least 100 trades
  [ ] Beats 95% of random traders
  [ ] Makes a profit after costs
  [ ] Still makes a profit without its best coin

Verdict: NOT better than random

Notes:
  - Under 3 days of prices. One good or bad day can decide the whole result.
  - If a coin went up a lot, its sale price is an estimate on the low side.
```

## Test on real prices

```bash
beats-random record
```

Leave it running for a few days if you can, then press Ctrl+C and run:

```bash
beats-random test my_strategy.py
```

It works without an account and watches 12 coins. For 25 coins, get a free key from [developers.jup.ag](https://developers.jup.ag) and set it as `JUPITER_API_KEY`.

## Write a strategy

A strategy is two small functions:

```python
NAME = "Momentum"


def buy(coin):
    return coin.change(5) > 0.08 and coin.liquidity > 10_000


def sell(coin, trade):
    return trade.profit > 0.30 or trade.profit < -0.15 or trade.minutes > 20
```

| You can use | Meaning |
|---|---|
| `coin.change(5)` | Price change over 5 minutes. `0.08` is up 8% |
| `coin.liquidity`, `coin.mcap`, `coin.volume` | In dollars. Volume is for the last 5 minutes |
| `coin.holders`, `coin.buys`, `coin.sells` | Counts. Buys and sells are for the last 5 minutes |
| `coin.age` | Minutes since the coin's first pool |
| `coin.symbol`, `coin.mint` | Its name and address |
| `trade.profit` | What you'd get by selling now, after costs. `0.30` is up 30% |
| `trade.best` | The highest `trade.profit` so far |
| `trade.minutes` | How long you've held it |

Missing facts never pass a rule, so you can't buy by accident on missing data. Use only what you're given here: the same answer must come out every time for the same coin and moment.

Your strategy file is normal Python and can do anything on your computer, so only run files you trust.

## How it stays honest

- **Real quotes.** Every buy and sell uses a Jupiter quote for your trade size, not a chart price.
- **All costs.** Pool and Jupiter fees are inside the quotes. Network fees and priority fees are added to each transaction, and the account deposit is counted too.
- **Delay.** A trade fills at the next saved price, about a minute after the signal.
- **Fair random traders.** They buy at the same moments, with the same size and your selling rules. Only the coin is random.
- **No easy opponents.** Nobody can buy a coin that would lose over 20% if sold straight away. Otherwise random traders would be too easy to beat.
- **Losers stay in.** A coin stays on the list until every trade in it could have closed. If it can't be sold, it's a total loss.
- **No peeking.** Your strategy only sees the past. Nobody trades across holes in the recording.
- **A hard pass.** You need 100 trades, to beat 95% of random traders, a profit after costs, and still a profit without your best coin.

[The guide](docs/GUIDE.md) explains how tests fool people, and what to do about it.

## Limits

- One price a minute is too slow to test fast sniping.
- Quotes are for one trade size. When a position has grown, its sale price is an estimate on the low side.
- A quote is not a filled order. Real trades can fail or fill worse, especially when a coin is moving fast.
- It only watches coins from Jupiter's trending and new lists.
- Passing means "better than luck on this recording". It doesn't mean you'll make money, and this isn't financial advice.

## Help out

Problems and ideas are welcome. To run the tests:

```bash
uv run pytest
```

Prices come from Jupiter. **Powered by Jupiter.** This project isn't made or endorsed by Jupiter. Their [API terms](https://developers.jup.ag/docs/legal/sdk-api-license-agreement) apply to you when you record, so don't publish your recordings.

MIT license.
